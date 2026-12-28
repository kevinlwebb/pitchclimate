"""Built-in and extensible soccer stadium geospatial catalog."""

from __future__ import annotations

import json
import re
import unicodedata
from dataclasses import asdict, dataclass
from importlib import resources
from typing import Any, Iterable, Iterator, Mapping

_PUNCT_RE = re.compile(r"[^a-z0-9\s]+")
_SPACE_RE = re.compile(r"\s+")


def _normalize_key(value: str) -> str:
    """Normalize team/stadium identifiers for case-, punctuation-, and accent-insensitive lookup."""
    decomposed = unicodedata.normalize("NFKD", value)
    ascii_only = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    lowered = ascii_only.lower().strip()
    cleaned = _PUNCT_RE.sub(" ", lowered)
    return _SPACE_RE.sub(" ", cleaned).strip()


@dataclass(frozen=True)
class Stadium:
    """Geospatial and venue metadata for a soccer stadium."""

    team: str
    team_abbr: str
    stadium: str
    city: str
    state_or_province: str
    country: str
    latitude: float
    longitude: float
    elevation_m: float
    surface: str
    roof: str
    timezone: str
    capacity: int
    league: str = "MLS"
    aliases: tuple[str, ...] = ()

    @classmethod
    def from_dict(cls, raw: Mapping[str, Any]) -> Stadium:
        """Construct a Stadium from a mapping/dict."""
        aliases_raw = raw.get("aliases", ())
        if isinstance(aliases_raw, str):
            aliases = (aliases_raw,)
        else:
            aliases = tuple(str(a) for a in aliases_raw)

        return cls(
            team=str(raw["team"]),
            team_abbr=str(raw["team_abbr"]),
            stadium=str(raw["stadium"]),
            city=str(raw["city"]),
            state_or_province=str(raw["state_or_province"]),
            country=str(raw["country"]),
            latitude=float(raw["latitude"]),
            longitude=float(raw["longitude"]),
            elevation_m=float(raw["elevation_m"]),
            surface=str(raw["surface"]).lower(),
            roof=str(raw["roof"]).lower(),
            timezone=str(raw["timezone"]),
            capacity=int(raw["capacity"]),
            league=str(raw.get("league", "MLS")),
            aliases=aliases,
        )

    def to_dict(self) -> dict[str, Any]:
        """Convert to a plain JSON-serializable dictionary."""
        data = asdict(self)
        data["aliases"] = list(self.aliases)
        return data


class StadiumCatalog:
    """Searchable registry of soccer stadiums with alias and custom-league support."""

    def __init__(self, load_builtin: bool = True) -> None:
        self._stadiums: list[Stadium] = []
        self._index: dict[str, Stadium] = {}
        if load_builtin:
            self.load_builtin_mls()

    def load_builtin_mls(self) -> None:
        """Load the bundled 30-club MLS stadium dataset."""
        data_file = resources.files("pitchcontext.data").joinpath("mls_stadiums.json")
        raw_items = json.loads(data_file.read_text(encoding="utf-8"))
        self.register_many(raw_items)

    def register(self, stadium: Stadium | Mapping[str, Any]) -> Stadium:
        """Register a custom Stadium (or dict) into the catalog."""
        entry = stadium if isinstance(stadium, Stadium) else Stadium.from_dict(stadium)

        # Replace existing entry if same normalized team name is re-registered
        norm_team = _normalize_key(entry.team)
        self._stadiums = [s for s in self._stadiums if _normalize_key(s.team) != norm_team]
        self._stadiums.append(entry)

        keys = [
            entry.team,
            entry.team_abbr,
            entry.stadium,
            *entry.aliases,
        ]
        for key in keys:
            norm = _normalize_key(key)
            if norm:
                self._index[norm] = entry
        return entry

    def register_many(self, stadiums: Iterable[Stadium | Mapping[str, Any]]) -> list[Stadium]:
        """Register multiple stadiums at once."""
        return [self.register(item) for item in stadiums]

    def get(self, query: str | None) -> Stadium | None:
        """Look up a stadium by team name, abbreviation, stadium name, or alias.

        Returns None if no match is found.
        """
        if not query or not isinstance(query, str):
            return None
        norm = _normalize_key(query)
        if not norm:
            return None
        direct = self._index.get(norm)
        if direct is not None:
            return direct

        # Fallback: substring match if unique
        matches = [
            s
            for s in self._stadiums
            if norm in _normalize_key(s.team) or norm in _normalize_key(s.stadium)
        ]
        if len(matches) == 1:
            return matches[0]
        return None

    def lookup(self, query: str) -> Stadium:
        """Look up a stadium or raise KeyError if not found."""
        result = self.get(query)
        if result is None:
            raise KeyError(f"Stadium not found for query: {query!r}")
        return result

    def list_stadiums(self, league: str | None = None) -> list[Stadium]:
        """Return all registered stadiums, optionally filtered by league."""
        if league is None:
            return list(self._stadiums)
        target = league.strip().lower()
        return [s for s in self._stadiums if s.league.lower() == target]

    def __len__(self) -> int:
        return len(self._stadiums)

    def __iter__(self) -> Iterator[Stadium]:
        return iter(self._stadiums)

    def __contains__(self, query: object) -> bool:
        return isinstance(query, str) and self.get(query) is not None


_DEFAULT_CATALOG: StadiumCatalog | None = None


def get_default_catalog() -> StadiumCatalog:
    """Return the process-wide default StadiumCatalog (lazily initialized)."""
    global _DEFAULT_CATALOG
    if _DEFAULT_CATALOG is None:
        _DEFAULT_CATALOG = StadiumCatalog(load_builtin=True)
    return _DEFAULT_CATALOG


def get_stadium(query: str | None) -> Stadium | None:
    """Look up a stadium from the default catalog (returns None if not found)."""
    return get_default_catalog().get(query)


def lookup_stadium(query: str) -> Stadium:
    """Look up a stadium from the default catalog (raises KeyError if not found)."""
    return get_default_catalog().lookup(query)


def list_stadiums(league: str | None = None) -> list[Stadium]:
    """List stadiums from the default catalog, optionally filtered by league."""
    return get_default_catalog().list_stadiums(league=league)


def register_stadium(stadium: Stadium | Mapping[str, Any]) -> Stadium:
    """Register a custom stadium in the default catalog."""
    return get_default_catalog().register(stadium)

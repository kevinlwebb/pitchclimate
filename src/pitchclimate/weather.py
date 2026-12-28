"""Free Open-Meteo historical archive & forecast weather client with local caching."""

from __future__ import annotations

import json
import math
from dataclasses import asdict, dataclass
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from .travel import parse_match_datetime

ARCHIVE_ENDPOINT = "https://archive-api.open-meteo.com/v1/archive"
FORECAST_ENDPOINT = "https://api.open-meteo.com/v1/forecast"
HOURLY_VARIABLES = (
    "temperature_2m",
    "relative_humidity_2m",
    "wind_speed_10m",
    "precipitation",
)


class WeatherFetchError(RuntimeError):
    """Raised when kickoff weather cannot be retrieved or parsed from Open-Meteo."""


def c_to_f(temp_c: float) -> float:
    """Convert Celsius to Fahrenheit."""
    return (temp_c * 9.0 / 5.0) + 32.0


def f_to_c(temp_f: float) -> float:
    """Convert Fahrenheit to Celsius."""
    return (temp_f - 32.0) * 5.0 / 9.0


def compute_heat_index_c(temp_c: float, relative_humidity_pct: float) -> float:
    """Compute NWS Heat Index in Celsius using the Steadman / Rothfusz regression."""
    rh = max(0.0, min(100.0, float(relative_humidity_pct)))
    t_f = c_to_f(temp_c)

    # Steadman's simple formula first
    hi_f = 0.5 * (t_f + 61.0 + ((t_f - 68.0) * 1.2) + (rh * 0.094))
    if (hi_f + t_f) / 2.0 >= 80.0:
        hi_f = (
            -42.379
            + 2.04901523 * t_f
            + 10.14333127 * rh
            - 0.22475541 * t_f * rh
            - 0.00683783 * t_f * t_f
            - 0.05481717 * rh * rh
            + 0.00122874 * t_f * t_f * rh
            + 0.00085282 * t_f * rh * rh
            - 0.00000199 * t_f * t_f * rh * rh
        )
        if rh < 13.0 and 80.0 <= t_f <= 112.0:
            hi_f -= ((13.0 - rh) / 4.0) * math.sqrt((17.0 - abs(t_f - 95.0)) / 17.0)
        elif rh > 85.0 and 80.0 <= t_f <= 87.0:
            hi_f += ((rh - 85.0) / 10.0) * ((87.0 - t_f) / 5.0)

    return round(f_to_c(hi_f), 2)


def compute_wbgt_approx_c(temp_c: float, relative_humidity_pct: float) -> float:
    """Compute Australian Bureau of Meteorology Wet-Bulb Globe Temperature approximation (°C).

    Formula: WBGT ≈ 0.567 * T + 0.393 * e + 3.94
    where water vapor pressure e = (RH / 100) * 6.105 * exp(17.27 * T / (237.7 + T)).
    """
    rh = max(0.0, min(100.0, float(relative_humidity_pct)))
    vapor_pressure = (rh / 100.0) * 6.105 * math.exp((17.27 * temp_c) / (237.7 + temp_c))
    wbgt = 0.567 * temp_c + 0.393 * vapor_pressure + 3.94
    return round(wbgt, 2)


@dataclass(frozen=True)
class KickoffWeather:
    """Weather conditions at match kickoff."""

    temperature_c: float
    temperature_f: float
    relative_humidity_pct: float
    wind_speed_kmh: float
    precipitation_mm: float
    heat_index_c: float
    heat_index_f: float
    wbgt_approx_c: float
    source: str
    kickoff_utc: str

    def to_dict(self) -> dict[str, Any]:
        """Convert to a plain dictionary."""
        return asdict(self)


def _default_urllib_get(url: str, timeout: float) -> dict[str, Any]:
    req = Request(url, headers={"User-Agent": "pitchclimate/0.1.0"})
    try:
        with urlopen(req, timeout=timeout) as resp:
            payload = resp.read().decode("utf-8")
            return json.loads(payload)
    except (HTTPError, URLError, TimeoutError, json.JSONDecodeError) as exc:
        raise WeatherFetchError(f"Open-Meteo request failed for {url}: {exc}") from exc


def _requests_get(url: str, timeout: float) -> dict[str, Any]:
    import requests  # type: ignore[import-not-found]

    try:
        resp = requests.get(
            url,
            headers={"User-Agent": "pitchclimate/0.1.0"},
            timeout=timeout,
        )
        resp.raise_for_status()
        return resp.json()
    except Exception as exc:  # noqa: BLE001
        raise WeatherFetchError(f"Open-Meteo request failed for {url}: {exc}") from exc


class OpenMeteoClient:
    """Client for Open-Meteo Historical Archive and Forecast APIs (no API key required)."""

    def __init__(
        self,
        *,
        cache_dir: str | Path | None = None,
        timeout: float = 15.0,
        use_requests: bool = False,
        http_get: Callable[[str, float], dict[str, Any]] | None = None,
    ) -> None:
        self.cache_dir = Path(cache_dir) if cache_dir is not None else None
        if self.cache_dir is not None:
            self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.timeout = timeout
        self._memory_cache: dict[str, dict[str, Any]] = {}

        if http_get is not None:
            self._http_get = http_get
        elif use_requests:
            try:
                import requests  # noqa: F401
            except ImportError:
                self._http_get = _default_urllib_get
            else:
                self._http_get = _requests_get
        else:
            self._http_get = _default_urllib_get

    def _select_source(self, target_date: date, now_utc: datetime | None = None) -> tuple[str, str]:
        ref = (now_utc or datetime.now(timezone.utc)).date()
        # Open-Meteo historical archive has a ~5 day delay; recent/future dates use forecast API
        if target_date <= (ref - timedelta(days=5)):
            return "archive", ARCHIVE_ENDPOINT
        return "forecast", FORECAST_ENDPOINT

    def _cache_key(self, source: str, lat: float, lon: float, target_date: date) -> str:
        return f"{source}_{lat:.4f}_{lon:.4f}_{target_date.isoformat()}"

    def _read_cache(self, key: str) -> dict[str, Any] | None:
        if key in self._memory_cache:
            return self._memory_cache[key]
        if self.cache_dir is not None:
            path = self.cache_dir / f"{key}.json"
            if path.exists():
                try:
                    data = json.loads(path.read_text(encoding="utf-8"))
                    self._memory_cache[key] = data
                    return data
                except (OSError, json.JSONDecodeError):
                    return None
        return None

    def _write_cache(self, key: str, data: dict[str, Any]) -> None:
        self._memory_cache[key] = data
        if self.cache_dir is not None:
            path = self.cache_dir / f"{key}.json"
            path.write_text(json.dumps(data), encoding="utf-8")

    def fetch_hourly_day(
        self,
        latitude: float,
        longitude: float,
        target_date: date,
        *,
        now_utc: datetime | None = None,
    ) -> tuple[str, dict[str, Any]]:
        """Fetch (or load from cache) hourly weather for a single UTC date."""
        source, endpoint = self._select_source(target_date, now_utc=now_utc)
        key = self._cache_key(source, latitude, longitude, target_date)
        cached = self._read_cache(key)
        if cached is not None:
            return source, cached

        params = urlencode(
            {
                "latitude": f"{latitude:.4f}",
                "longitude": f"{longitude:.4f}",
                "start_date": target_date.isoformat(),
                "end_date": target_date.isoformat(),
                "hourly": ",".join(HOURLY_VARIABLES),
                "timezone": "UTC",
            }
        )
        url = f"{endpoint}?{params}"
        payload = self._http_get(url, self.timeout)
        if not isinstance(payload, dict) or "hourly" not in payload:
            raise WeatherFetchError(f"Unexpected Open-Meteo response structure for {url}")
        self._write_cache(key, payload)
        return source, payload

    def get_kickoff_weather(
        self,
        latitude: float,
        longitude: float,
        kickoff: datetime | date | str,
        *,
        now_utc: datetime | None = None,
        raise_on_error: bool = True,
    ) -> KickoffWeather | None:
        """Retrieve kickoff weather at the hour closest to `kickoff` (UTC)."""
        try:
            kickoff_dt = parse_match_datetime(kickoff)
            source, payload = self.fetch_hourly_day(
                latitude, longitude, kickoff_dt.date(), now_utc=now_utc
            )
            hourly = payload["hourly"]
            times = hourly.get("time", [])
            if not times:
                raise WeatherFetchError("Open-Meteo response contained no hourly timestamps.")

            best_idx = 0
            best_delta = float("inf")
            for idx, ts in enumerate(times):
                ts_dt = parse_match_datetime(ts)
                delta = abs((ts_dt - kickoff_dt).total_seconds())
                if delta < best_delta:
                    best_delta = delta
                    best_idx = idx

            temp_c = float(hourly["temperature_2m"][best_idx])
            rh = float(hourly["relative_humidity_2m"][best_idx])
            wind_kmh = float(hourly["wind_speed_10m"][best_idx])
            precip_mm = float(hourly["precipitation"][best_idx])

            heat_index_c = compute_heat_index_c(temp_c, rh)
            wbgt_c = compute_wbgt_approx_c(temp_c, rh)

            return KickoffWeather(
                temperature_c=round(temp_c, 2),
                temperature_f=round(c_to_f(temp_c), 2),
                relative_humidity_pct=round(rh, 1),
                wind_speed_kmh=round(wind_kmh, 2),
                precipitation_mm=round(precip_mm, 2),
                heat_index_c=heat_index_c,
                heat_index_f=round(c_to_f(heat_index_c), 2),
                wbgt_approx_c=wbgt_c,
                source=source,
                kickoff_utc=kickoff_dt.isoformat(),
            )
        except Exception as exc:  # noqa: BLE001
            if raise_on_error:
                if isinstance(exc, WeatherFetchError):
                    raise
                raise WeatherFetchError(str(exc)) from exc
            return None

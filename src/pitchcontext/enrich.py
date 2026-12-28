"""High-level match schedule enrichment API for dicts and pandas DataFrames."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Mapping, Sequence

from .stadiums import Stadium, StadiumCatalog, get_default_catalog
from .travel import compute_team_travel_and_congestion
from .weather import OpenMeteoClient

HIGH_ALTITUDE_THRESHOLD_M = 1000.0

_DATE_CANDIDATES = ("date_time_utc", "kickoff_utc", "datetime", "match_date", "date")
_HOME_CANDIDATES = ("home_team_name", "home_team", "home", "home_club")
_AWAY_CANDIDATES = ("away_team_name", "away_team", "away", "away_club")
_VENUE_CANDIDATES = ("venue", "stadium", "stadium_name")


def _is_dataframe(obj: Any) -> bool:
    """Detect a pandas DataFrame without requiring pandas to be installed."""
    cls = type(obj)
    return (
        cls.__name__ == "DataFrame"
        and cls.__module__.startswith("pandas")
        and hasattr(obj, "to_dict")
        and hasattr(obj, "columns")
    )


def _resolve_column(
    columns: Sequence[str], explicit: str | None, candidates: tuple[str, ...], role: str
) -> str:
    if explicit is not None:
        if explicit not in columns:
            raise KeyError(f"Specified {role} column {explicit!r} not found in {list(columns)}")
        return explicit
    for cand in candidates:
        if cand in columns:
            return cand
    raise KeyError(
        f"Could not auto-detect {role} column from {list(columns)}; "
        f"expected one of {candidates} or pass `{role}_col=...`."
    )


def _resolve_optional_column(
    columns: Sequence[str], explicit: str | None, candidates: tuple[str, ...]
) -> str | None:
    if explicit is not None:
        return explicit if explicit in columns else None
    for cand in candidates:
        if cand in columns:
            return cand
    return None


def _venue_metadata(venue: Stadium | None, away_stadium: Stadium | None) -> dict[str, Any]:
    if venue is None:
        return {
            "venue_stadium": None,
            "venue_city": None,
            "venue_state_or_province": None,
            "venue_country": None,
            "venue_latitude": None,
            "venue_longitude": None,
            "venue_elevation_m": None,
            "venue_surface": None,
            "venue_roof": None,
            "venue_timezone": None,
            "venue_capacity": None,
            "is_turf": None,
            "is_high_altitude": None,
            "elevation_diff_m": None,
        }

    elev_diff = (
        round(venue.elevation_m - away_stadium.elevation_m, 1)
        if away_stadium is not None
        else None
    )
    return {
        "venue_stadium": venue.stadium,
        "venue_city": venue.city,
        "venue_state_or_province": venue.state_or_province,
        "venue_country": venue.country,
        "venue_latitude": venue.latitude,
        "venue_longitude": venue.longitude,
        "venue_elevation_m": venue.elevation_m,
        "venue_surface": venue.surface,
        "venue_roof": venue.roof,
        "venue_timezone": venue.timezone,
        "venue_capacity": venue.capacity,
        "is_turf": venue.surface == "turf",
        "is_high_altitude": venue.elevation_m >= HIGH_ALTITUDE_THRESHOLD_M,
        "elevation_diff_m": elev_diff,
    }


def _empty_weather_fields() -> dict[str, Any]:
    return {
        "weather_temp_c": None,
        "weather_temp_f": None,
        "weather_humidity_pct": None,
        "weather_wind_kmh": None,
        "weather_precip_mm": None,
        "weather_heat_index_c": None,
        "weather_heat_index_f": None,
        "weather_wbgt_approx_c": None,
        "weather_source": None,
    }


def enrich_matches(
    matches: Any,
    *,
    include_weather: bool = True,
    catalog: StadiumCatalog | None = None,
    weather_client: OpenMeteoClient | None = None,
    date_col: str | None = None,
    home_col: str | None = None,
    away_col: str | None = None,
    venue_col: str | None = None,
    short_rest_days: float = 3.0,
    cache_dir: str | Path | None = None,
    weather_raise_on_error: bool = False,
) -> Any:
    """Enrich a list of match dicts or a pandas DataFrame with stadium, travel, congestion, and weather context.

    Supports both generic column names (`date`, `home_team`, `away_team`) and
    `itscalledsoccer` column names (`date_time_utc`, `home_team_name`, `away_team_name`).
    Returns the same container type as the input (pandas DataFrame or list of dicts).
    """
    is_df = _is_dataframe(matches)
    if is_df:
        rows: list[dict[str, Any]] = matches.to_dict(orient="records")
        columns = list(matches.columns)
    else:
        rows = [dict(r) for r in matches]
        if not rows:
            return []
        columns = list(rows[0].keys())

    if not rows:
        return matches.copy() if is_df else []

    resolved_date = _resolve_column(columns, date_col, _DATE_CANDIDATES, "date")
    resolved_home = _resolve_column(columns, home_col, _HOME_CANDIDATES, "home")
    resolved_away = _resolve_column(columns, away_col, _AWAY_CANDIDATES, "away")
    resolved_venue = _resolve_optional_column(columns, venue_col, _VENUE_CANDIDATES)

    cat = catalog or get_default_catalog()
    client = (
        weather_client
        if weather_client is not None
        else (OpenMeteoClient(cache_dir=cache_dir) if include_weather else None)
    )

    travel_metrics = compute_team_travel_and_congestion(
        rows,
        catalog=cat,
        date_col=resolved_date,
        home_col=resolved_home,
        away_col=resolved_away,
        venue_col=resolved_venue,
        short_rest_days=short_rest_days,
    )

    enriched_rows: list[dict[str, Any]] = []
    for row, t_metrics in zip(rows, travel_metrics):
        out = dict(row)
        home_stadium = cat.get(str(row[resolved_home]))
        away_stadium = cat.get(str(row[resolved_away]))
        venue_stadium = (
            cat.get(str(row[resolved_venue]))
            if (resolved_venue and row.get(resolved_venue))
            else None
        ) or home_stadium

        out.update(_venue_metadata(venue_stadium, away_stadium))
        out.update(t_metrics)

        if include_weather and client is not None:
            if venue_stadium is not None:
                wx = client.get_kickoff_weather(
                    venue_stadium.latitude,
                    venue_stadium.longitude,
                    row[resolved_date],
                    raise_on_error=weather_raise_on_error,
                )
            else:
                wx = None

            if wx is not None:
                out.update(
                    {
                        "weather_temp_c": wx.temperature_c,
                        "weather_temp_f": wx.temperature_f,
                        "weather_humidity_pct": wx.relative_humidity_pct,
                        "weather_wind_kmh": wx.wind_speed_kmh,
                        "weather_precip_mm": wx.precipitation_mm,
                        "weather_heat_index_c": wx.heat_index_c,
                        "weather_heat_index_f": wx.heat_index_f,
                        "weather_wbgt_approx_c": wx.wbgt_approx_c,
                        "weather_source": wx.source,
                    }
                )
            else:
                out.update(_empty_weather_fields())

        enriched_rows.append(out)

    if is_df:
        import pandas as pd  # type: ignore[import-not-found]

        return pd.DataFrame(enriched_rows, index=matches.index)
    return enriched_rows

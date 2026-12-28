"""Travel distance, timezone shift, rest days, and fixture congestion calculations."""

from __future__ import annotations

import math
from datetime import date, datetime, timezone
from typing import Any, Mapping, Sequence
from zoneinfo import ZoneInfo

from .stadiums import Stadium, StadiumCatalog, get_default_catalog

EARTH_RADIUS_KM = 6371.0088
KM_TO_MILES = 0.621371192237334


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Compute great-circle distance in kilometers between two WGS84 coordinates."""
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)

    a = (
        math.sin(dphi / 2.0) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2.0) ** 2
    )
    c = 2.0 * math.atan2(math.sqrt(a), math.sqrt(max(0.0, 1.0 - a)))
    return EARTH_RADIUS_KM * c


def haversine_miles(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Compute great-circle distance in statute miles between two WGS84 coordinates."""
    return haversine_km(lat1, lon1, lat2, lon2) * KM_TO_MILES


def stadium_distance_km(origin: Stadium, dest: Stadium) -> float:
    """Compute great-circle distance in km between two stadiums."""
    return haversine_km(origin.latitude, origin.longitude, dest.latitude, dest.longitude)


def stadium_distance_miles(origin: Stadium, dest: Stadium) -> float:
    """Compute great-circle distance in miles between two stadiums."""
    return haversine_miles(origin.latitude, origin.longitude, dest.latitude, dest.longitude)


def parse_match_datetime(value: Any) -> datetime:
    """Parse a date, datetime, or ISO-8601 string into a timezone-aware UTC datetime."""
    if isinstance(value, datetime):
        if value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc)
    if isinstance(value, date):
        return datetime(value.year, value.month, value.day, 19, 0, tzinfo=timezone.utc)
    if isinstance(value, str):
        text = value.strip()
        if text.endswith("Z"):
            text = text[:-1] + "+00:00"
        # Handle "YYYY-MM-DD HH:MM:SS UTC" format (e.g. itscalledsoccer)
        if text.endswith(" UTC"):
            text = text[:-4] + "+00:00"
        if len(text) == 10 and text[4] == "-" and text[7] == "-":
            parsed_date = date.fromisoformat(text)
            return datetime(
                parsed_date.year, parsed_date.month, parsed_date.day, 19, 0, tzinfo=timezone.utc
            )
        parsed = datetime.fromisoformat(text)
        if parsed.tzinfo is None:
            return parsed.replace(tzinfo=timezone.utc)
        return parsed.astimezone(timezone.utc)
    # Handle pandas.Timestamp via isoformat duck-typing
    if hasattr(value, "to_pydatetime"):
        return parse_match_datetime(value.to_pydatetime())
    raise ValueError(f"Unsupported match date/datetime value: {value!r}")


def timezone_diff_hours(
    origin_tz: str,
    dest_tz: str,
    dt: datetime | date | str | None = None,
) -> float:
    """Compute timezone offset difference (dest - origin) in hours.

    Positive values indicate eastward travel (losing hours on the clock,
    e.g., America/Los_Angeles -> America/New_York = +3.0).
    Negative values indicate westward travel (e.g., -3.0).
    """
    ref_dt = parse_match_datetime(dt) if dt is not None else datetime.now(timezone.utc)
    origin_offset = ref_dt.astimezone(ZoneInfo(origin_tz)).utcoffset()
    dest_offset = ref_dt.astimezone(ZoneInfo(dest_tz)).utcoffset()
    if origin_offset is None or dest_offset is None:
        return 0.0
    return (dest_offset - origin_offset).total_seconds() / 3600.0


def jet_lag_direction(tz_diff_hours: float) -> str:
    """Classify timezone shift direction as 'eastward', 'westward', or 'none'."""
    if tz_diff_hours > 0:
        return "eastward"
    if tz_diff_hours < 0:
        return "westward"
    return "none"


def fixture_congestion_score(
    rest_days: float | None,
    matches_last_7d: int,
    matches_last_14d: int,
    rolling_travel_14d_km: float,
    tz_diff_hours: float = 0.0,
) -> float:
    """Compute a 0-100 fixture congestion & travel fatigue index.

    Components (capped at 100):
    - Rest component (0-40): <=2 days = 40, 3 days = 30, 4 days = 18, 5 days = 8, >=6 days = 0
    - Match density component (0-30): based on matches played in the last 7d and 14d
    - Travel load component (0-20): scaled against 8,000 km over 14 days
    - Timezone fatigue component (0-10): eastward shifts weighted slightly higher than westward
    """
    # 1. Rest days component (0-40)
    if rest_days is None:
        rest_score = 0.0
    elif rest_days <= 2.0:
        rest_score = 40.0
    elif rest_days <= 3.0:
        rest_score = 30.0
    elif rest_days <= 4.0:
        rest_score = 18.0
    elif rest_days <= 5.0:
        rest_score = 8.0
    else:
        rest_score = 0.0

    # 2. Match density component (0-30)
    # 1 prior match in 7d is normal; 2+ prior matches in 7d is heavy
    density_7d = max(0, matches_last_7d - 1) * 12.0
    density_14d = max(0, matches_last_14d - 2) * 6.0
    density_score = min(30.0, density_7d + density_14d)

    # 3. Rolling 14-day travel component (0-20)
    travel_score = min(20.0, (max(0.0, rolling_travel_14d_km) / 8000.0) * 20.0)

    # 4. Timezone fatigue component (0-10)
    abs_tz = abs(tz_diff_hours)
    tz_multiplier = 3.33 if tz_diff_hours > 0 else 2.5
    tz_score = min(10.0, abs_tz * tz_multiplier)

    return round(min(100.0, rest_score + density_score + travel_score + tz_score), 1)


def compute_team_travel_and_congestion(
    matches: Sequence[Mapping[str, Any]],
    *,
    catalog: StadiumCatalog | None = None,
    date_col: str = "date",
    home_col: str = "home_team",
    away_col: str = "away_team",
    venue_col: str | None = None,
    short_rest_days: float = 3.0,
) -> list[dict[str, Any]]:
    """Compute per-match travel, timezone shift, rest, and congestion metrics.

    Processes matches in chronological order and returns a list of metric dicts
    aligned to the original input order.
    """
    cat = catalog or get_default_catalog()

    indexed_rows: list[tuple[int, datetime, Mapping[str, Any]]] = []
    for idx, row in enumerate(matches):
        dt = parse_match_datetime(row[date_col])
        indexed_rows.append((idx, dt, row))

    indexed_rows.sort(key=lambda item: (item[1], item[0]))

    # Track per-team chronological history: list of (dt, venue_stadium, leg_distance_km)
    team_history: dict[str, list[tuple[datetime, Stadium | None, float]]] = {}
    results: list[dict[str, Any]] = [{} for _ in range(len(matches))]

    for orig_idx, dt, row in indexed_rows:
        home_raw = str(row[home_col])
        away_raw = str(row[away_col])
        home_stadium = cat.get(home_raw)
        away_stadium = cat.get(away_raw)

        venue_stadium: Stadium | None = None
        if venue_col and row.get(venue_col):
            venue_stadium = cat.get(str(row[venue_col]))
        if venue_stadium is None:
            venue_stadium = home_stadium

        home_key = home_stadium.team if home_stadium else home_raw.strip().lower()
        away_key = away_stadium.team if away_stadium else away_raw.strip().lower()

        # Direct home-to-venue distance & timezone shift for away team
        if away_stadium and venue_stadium:
            away_dist_km = round(stadium_distance_km(away_stadium, venue_stadium), 2)
            away_dist_mi = round(away_dist_km * KM_TO_MILES, 2)
            away_tz_diff = round(
                timezone_diff_hours(away_stadium.timezone, venue_stadium.timezone, dt), 2
            )
            away_jl_dir = jet_lag_direction(away_tz_diff)
        else:
            away_dist_km = None
            away_dist_mi = None
            away_tz_diff = None
            away_jl_dir = None

        side_metrics: dict[str, Any] = {
            "away_travel_distance_km": away_dist_km,
            "away_travel_distance_miles": away_dist_mi,
            "away_tz_diff_hours": away_tz_diff,
            "away_jet_lag_direction": away_jl_dir,
        }

        for prefix, team_key, team_home_stadium, is_away in (
            ("home", home_key, home_stadium, False),
            ("away", away_key, away_stadium, True),
        ):
            history = team_history.setdefault(team_key, [])

            if history:
                prev_dt, prev_venue, _ = history[-1]
                rest_days: float | None = round((dt - prev_dt).total_seconds() / 86400.0, 2)
                origin_venue = prev_venue or team_home_stadium
            else:
                rest_days = None
                origin_venue = team_home_stadium

            if origin_venue and venue_stadium:
                leg_km = round(stadium_distance_km(origin_venue, venue_stadium), 2)
                leg_tz_diff = round(
                    timezone_diff_hours(origin_venue.timezone, venue_stadium.timezone, dt), 2
                )
            else:
                leg_km = 0.0
                leg_tz_diff = 0.0

            # Rolling windows (prior matches within N days + current match leg)
            prior_7d = [h for h in history if 0.0 <= (dt - h[0]).total_seconds() / 86400.0 <= 7.0]
            prior_14d = [h for h in history if 0.0 <= (dt - h[0]).total_seconds() / 86400.0 <= 14.0]
            prior_30d = [h for h in history if 0.0 <= (dt - h[0]).total_seconds() / 86400.0 <= 30.0]

            rolling_7d_km = round(sum(h[2] for h in prior_7d) + leg_km, 2)
            rolling_14d_km = round(sum(h[2] for h in prior_14d) + leg_km, 2)
            rolling_30d_km = round(sum(h[2] for h in prior_30d) + leg_km, 2)

            matches_7d = len(prior_7d)
            matches_14d = len(prior_14d)
            short_rest = bool(rest_days is not None and rest_days <= short_rest_days)

            tz_for_score = (
                away_tz_diff
                if (is_away and away_tz_diff is not None)
                else leg_tz_diff
            )
            congestion = fixture_congestion_score(
                rest_days=rest_days,
                matches_last_7d=matches_7d,
                matches_last_14d=matches_14d,
                rolling_travel_14d_km=rolling_14d_km,
                tz_diff_hours=tz_for_score,
            )

            side_metrics[f"{prefix}_leg_distance_km"] = leg_km
            side_metrics[f"{prefix}_rolling_travel_7d_km"] = rolling_7d_km
            side_metrics[f"{prefix}_rolling_travel_14d_km"] = rolling_14d_km
            side_metrics[f"{prefix}_rolling_travel_30d_km"] = rolling_30d_km
            side_metrics[f"{prefix}_rest_days"] = rest_days
            side_metrics[f"{prefix}_short_rest"] = short_rest
            side_metrics[f"{prefix}_matches_last_7d"] = matches_7d
            side_metrics[f"{prefix}_matches_last_14d"] = matches_14d
            side_metrics[f"{prefix}_congestion_score"] = congestion

            history.append((dt, venue_stadium, leg_km))

        home_rest = side_metrics["home_rest_days"]
        away_rest = side_metrics["away_rest_days"]
        if home_rest is not None and away_rest is not None:
            side_metrics["rest_days_diff"] = round(home_rest - away_rest, 2)
        else:
            side_metrics["rest_days_diff"] = None

        results[orig_idx] = side_metrics

    return results

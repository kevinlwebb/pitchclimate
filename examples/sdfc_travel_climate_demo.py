"""Offline-capable demo analyzing San Diego FC's travel, altitude, and turf exposure.

Run directly without installing:
    PYTHONPATH=src python3 examples/sdfc_travel_climate_demo.py

Optionally fetch live kickoff weather from Open-Meteo:
    PYTHONPATH=src python3 examples/sdfc_travel_climate_demo.py --live-weather
"""

from __future__ import annotations

import argparse
from pathlib import Path
import sys

# Allow running directly from the repo root without editable install
REPO_SRC = Path(__file__).resolve().parents[1] / "src"
if str(REPO_SRC) not in sys.path:
    sys.path.insert(0, str(REPO_SRC))

from pitchclimate import enrich_matches  # noqa: E402

SAMPLE_SDFC_SCHEDULE = [
    {"date": "2025-02-23T23:00:00Z", "home_team": "LA Galaxy", "away_team": "San Diego FC"},
    {"date": "2025-03-02T03:30:00Z", "home_team": "San Diego FC", "away_team": "St. Louis City SC"},
    {"date": "2025-03-09T02:30:00Z", "home_team": "Real Salt Lake", "away_team": "San Diego FC"},
    {"date": "2025-03-16T02:30:00Z", "home_team": "San Diego FC", "away_team": "Columbus Crew"},
    {"date": "2025-03-23T00:30:00Z", "home_team": "Austin FC", "away_team": "San Diego FC"},
    {"date": "2025-03-30T02:30:00Z", "home_team": "San Diego FC", "away_team": "LAFC"},
    {"date": "2025-04-06T02:30:00Z", "home_team": "Seattle Sounders FC", "away_team": "San Diego FC"},
    {"date": "2025-04-13T01:30:00Z", "home_team": "Colorado Rapids", "away_team": "San Diego FC"},
    {"date": "2025-04-16T23:30:00Z", "home_team": "New York City FC", "away_team": "San Diego FC"},
    {"date": "2025-04-20T02:30:00Z", "home_team": "Portland Timbers", "away_team": "San Diego FC"},
]


def main() -> None:
    parser = argparse.ArgumentParser(description="San Diego FC travel & venue exposure demo")
    parser.add_argument(
        "--live-weather",
        action="store_true",
        help="Fetch historical/forecast kickoff weather from Open-Meteo (requires network).",
    )
    args = parser.parse_args()

    enriched = enrich_matches(
        SAMPLE_SDFC_SCHEDULE,
        include_weather=args.live_weather,
        cache_dir=".pitchclimate_cache" if args.live_weather else None,
    )

    print("\n=== San Diego FC — Travel, Altitude, Turf & Congestion Report ===\n")
    header = (
        f"{'Date':<12} {'Matchup':<32} {'Venue':<26} {'Surf':<6} "
        f"{'Elev(m)':>7} {'Leg(mi)':>8} {'TZ':>5} {'Rest':>5} {'Cong':>5}"
    )
    if args.live_weather:
        header += f" {'Temp(F)':>8}"
    print(header)
    print("-" * len(header))

    total_km = 0.0
    turf_matches = 0
    high_alt_matches = 0
    short_rest_matches = 0

    for row in enriched:
        sdfc_is_away = row["away_team"] == "San Diego FC"
        prefix = "away" if sdfc_is_away else "home"
        leg_km = row[f"{prefix}_leg_distance_km"] or 0.0
        leg_mi = leg_km * 0.6213711922
        rest = row[f"{prefix}_rest_days"]
        cong = row[f"{prefix}_congestion_score"]
        tz = row["away_tz_diff_hours"] if sdfc_is_away else 0.0

        total_km += leg_km
        if row["is_turf"]:
            turf_matches += 1
        if row["is_high_altitude"]:
            high_alt_matches += 1
        if row[f"{prefix}_short_rest"]:
            short_rest_matches += 1

        matchup = f"{row['away_team']} @ {row['home_team']}"
        rest_str = f"{rest:.1f}d" if rest is not None else "  -"
        tz_str = f"{tz:+.0f}h" if tz else " 0h"
        line = (
            f"{row['date'][:10]:<12} {matchup[:31]:<32} {row['venue_stadium'][:25]:<26} "
            f"{row['venue_surface']:<6} {row['venue_elevation_m']:>7.0f} "
            f"{leg_mi:>8.0f} {tz_str:>5} {rest_str:>5} {cong:>5.1f}"
        )
        if args.live_weather:
            temp_f = row.get("weather_temp_f")
            line += f" {temp_f:>8.1f}" if temp_f is not None else f" {'N/A':>8}"
        print(line)

    total_mi = total_km * 0.6213711922
    print("\nSummary:")
    print(f"  Matches analyzed : {len(enriched)}")
    print(f"  Total leg travel : {total_mi:,.0f} mi ({total_km:,.0f} km)")
    print(f"  Turf matches     : {turf_matches}")
    print(f"  High-altitude    : {high_alt_matches} (>= 1,000m: RSL 1360m, Colorado 1609m)")
    print(f"  Short-rest (<=3d): {short_rest_matches}")


if __name__ == "__main__":
    main()

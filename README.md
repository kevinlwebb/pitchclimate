# pitchclimate

[![PyPI version](https://img.shields.io/pypi/v/pitchclimate.svg)](https://pypi.org/project/pitchclimate/)
[![Python versions](https://img.shields.io/pypi/pyversions/pitchclimate.svg)](https://pypi.org/project/pitchclimate/)
[![CI](https://github.com/kevinlwebb/pitchclimate/actions/workflows/ci.yml/badge.svg)](https://github.com/kevinlwebb/pitchclimate/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Open In Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/kevinlwebb/pitchclimate/blob/main/notebooks/quickstart.ipynb)

**pitchclimate** is a lightweight, zero-required-dependency Python library for enriching soccer match schedules and DataFrames with stadium geospatial metadata, travel distance, timezone fatigue, fixture congestion, and kickoff weather.

![San Diego FC 2026 Performance by Match Environment](https://raw.githubusercontent.com/kevinlwebb/pitchclimate/main/assets/sdfc_2026_travel_climate.svg)

Built for soccer analysts, data scientists, and MLS researchers — works out of the box with both plain Python lists of dicts and `pandas` DataFrames (including [`itscalledsoccer`](https://github.com/American-Soccer-Analysis/itscalledsoccer) game tables).

## Features

- **Curated 30-Club MLS Stadium Catalog**: Accurate coordinates, elevation (including Colorado Rapids at 1,609m and Real Salt Lake at 1,360m), surface (`grass` / `turf`), roof type (`open` / `retractable` / `dome`), IANA timezone, capacity, and fuzzy/alias lookup — including **San Diego FC (Snapdragon Stadium)**.
- **Extensible Registry**: Register custom stadiums or entire leagues via `register_stadium(...)` or `StadiumCatalog`.
- **Travel & Timezone Fatigue**: Pure-Python haversine distances (km & miles), DST-aware timezone offset shifts (`zoneinfo.ZoneInfo`) with eastward vs. westward jet lag direction, and leg-by-leg chronological travel tracking.
- **Fixture Congestion Engine**: Rolling 7-day, 14-day, and 30-day travel distances, days of rest since previous match, short-rest flags (`<= 3` days), and a transparent 0–100 `fixture_congestion_score`.
- **Free Kickoff Weather (No API Key)**: Built-in [Open-Meteo](https://open-meteo.com/) Historical Archive & Forecast client using stdlib `urllib` (with local JSON caching), returning temperature (°C/°F), humidity, wind speed, precipitation, NWS Heat Index, and WBGT approximation.

## Installation

```bash
pip install pitchclimate
```

With optional `pandas` or `requests` extras:

```bash
pip install "pitchclimate[pandas]"
pip install "pitchclimate[all]"
```

For local development:

```bash
git clone https://github.com/kevinlwebb/pitchclimate.git
cd pitchclimate
pip install -e .
```

## Quickstart

### 1. Enriching a Match List (Zero Dependencies)

```python
from pitchclimate import enrich_matches

matches = [
    {"date": "2025-03-02T03:30:00Z", "home_team": "San Diego FC", "away_team": "St. Louis City SC"},
    {"date": "2025-03-09T02:30:00Z", "home_team": "Real Salt Lake", "away_team": "San Diego FC"},
    {"date": "2025-03-16T02:30:00Z", "home_team": "Colorado Rapids", "away_team": "San Diego FC"},
]

# Offline mode (stadium + travel + congestion, no network calls)
enriched = enrich_matches(matches, include_weather=False)

for m in enriched:
    print(
        m["venue_stadium"],
        f"elev={m['venue_elevation_m']}m",
        f"away_dist={m['away_travel_distance_miles']}mi",
        f"tz={m['away_tz_diff_hours']:+.0f}h",
        f"away_congestion={m['away_congestion_score']}",
    )
```

### 2. With Kickoff Weather & Local Caching

```python
enriched_with_wx = enrich_matches(
    matches,
    include_weather=True,
    cache_dir=".pitchclimate_cache",
)
print(enriched_with_wx[0]["weather_temp_f"], enriched_with_wx[0]["weather_wbgt_approx_c"])
```

### 3. With `pandas` & `itscalledsoccer`

`enrich_matches` automatically detects pandas DataFrames and `itscalledsoccer` column names (`date_time_utc`, `home_team_name`, `away_team_name`):

```python
import pandas as pd
from pitchclimate import enrich_matches

df = pd.DataFrame([
    {"date_time_utc": "2025-04-06 02:30:00 UTC", "home_team_name": "Seattle Sounders FC", "away_team_name": "San Diego FC"},
])
enriched_df = enrich_matches(df, include_weather=False)
print(enriched_df[["venue_stadium", "is_turf", "away_travel_distance_miles"]])
```

### 4. Registering Custom Stadiums / Leagues

```python
from pitchclimate import Stadium, register_stadium, lookup_stadium

register_stadium(
    Stadium(
        team="Arsenal",
        team_abbr="ARS",
        stadium="Emirates Stadium",
        city="London",
        state_or_province="England",
        country="UK",
        latitude=51.5549,
        longitude=-0.1084,
        elevation_m=36,
        surface="grass",
        roof="open",
        timezone="Europe/London",
        capacity=60704,
        league="Premier League",
        aliases=("Arsenal FC",),
    )
)
print(lookup_stadium("ARS"))
```

## San Diego FC Demo

Run the included offline-capable demo analyzing San Diego FC's travel miles, altitude exposure (RSL 1,360m & Colorado 1,609m), turf matches, and short-rest congestion:

```bash
PYTHONPATH=src python3 examples/sdfc_travel_climate_demo.py
```

Pass `--live-weather` to also query Open-Meteo for kickoff temperatures.

## Running Tests

```bash
PYTHONPATH=src python3 -m unittest discover -s tests -v
```

## Data Attribution

- Historical and forecast weather data is powered by [Open-Meteo.com](https://open-meteo.com/) under the [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) license.

## License

MIT License © 2026 Kevin Webb. See [LICENSE](LICENSE).

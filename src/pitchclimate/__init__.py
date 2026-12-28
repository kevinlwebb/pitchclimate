"""pitchclimate: Geospatial, travel, congestion, and weather enrichment for soccer data."""

from .enrich import enrich_matches
from .stadiums import (
    Stadium,
    StadiumCatalog,
    get_default_catalog,
    get_stadium,
    list_stadiums,
    lookup_stadium,
    register_stadium,
)
from .travel import (
    compute_team_travel_and_congestion,
    fixture_congestion_score,
    haversine_km,
    haversine_miles,
    jet_lag_direction,
    stadium_distance_km,
    stadium_distance_miles,
    timezone_diff_hours,
)
from .weather import (
    KickoffWeather,
    OpenMeteoClient,
    WeatherFetchError,
    compute_heat_index_c,
    compute_wbgt_approx_c,
)

__version__ = "0.1.0"

__all__ = [
    "__version__",
    "Stadium",
    "StadiumCatalog",
    "get_default_catalog",
    "get_stadium",
    "lookup_stadium",
    "list_stadiums",
    "register_stadium",
    "haversine_km",
    "haversine_miles",
    "stadium_distance_km",
    "stadium_distance_miles",
    "timezone_diff_hours",
    "jet_lag_direction",
    "fixture_congestion_score",
    "compute_team_travel_and_congestion",
    "KickoffWeather",
    "OpenMeteoClient",
    "WeatherFetchError",
    "compute_heat_index_c",
    "compute_wbgt_approx_c",
    "enrich_matches",
]

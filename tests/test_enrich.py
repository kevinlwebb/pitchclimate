"""Tests for pitchclimate.enrich."""

from __future__ import annotations

import unittest

from pitchclimate.enrich import enrich_matches
from pitchclimate.weather import OpenMeteoClient


def _mock_weather_client() -> OpenMeteoClient:
    def fake_get(url: str, timeout: float) -> dict:
        # Extract start_date from query string
        date_part = url.split("start_date=")[1].split("&")[0]
        return {
            "hourly": {
                "time": [f"{date_part}T{h:02d}:00" for h in range(24)],
                "temperature_2m": [21.0] * 24,
                "relative_humidity_2m": [55.0] * 24,
                "wind_speed_10m": [10.0] * 24,
                "precipitation": [0.0] * 24,
            }
        }

    return OpenMeteoClient(http_get=fake_get)


class TestEnrichMatches(unittest.TestCase):
    def test_enrich_generic_list_without_weather(self) -> None:
        matches = [
            {"date": "2025-03-02", "home_team": "San Diego FC", "away_team": "St. Louis City SC"},
            {"date": "2025-03-09", "home_team": "Colorado Rapids", "away_team": "San Diego FC"},
            {"date": "2025-03-12", "home_team": "Seattle Sounders FC", "away_team": "San Diego FC"},
        ]
        enriched = enrich_matches(matches, include_weather=False)
        self.assertIsInstance(enriched, list)
        self.assertEqual(len(enriched), 3)

        # Match 0: Snapdragon Stadium
        self.assertEqual(enriched[0]["venue_stadium"], "Snapdragon Stadium")
        self.assertFalse(enriched[0]["is_turf"])
        self.assertFalse(enriched[0]["is_high_altitude"])
        self.assertNotIn("weather_temp_c", enriched[0])

        # Match 1: Colorado Rapids (high altitude)
        self.assertEqual(enriched[1]["venue_stadium"], "Dick's Sporting Goods Park")
        self.assertTrue(enriched[1]["is_high_altitude"])
        self.assertEqual(enriched[1]["venue_elevation_m"], 1609)
        self.assertEqual(enriched[1]["elevation_diff_m"], 1591.0)
        self.assertEqual(enriched[1]["away_rest_days"], 7.0)
        self.assertFalse(enriched[1]["away_short_rest"])

        # Match 2: Seattle Sounders (turf + short rest <= 3d)
        self.assertEqual(enriched[2]["venue_stadium"], "Lumen Field")
        self.assertTrue(enriched[2]["is_turf"])
        self.assertEqual(enriched[2]["away_rest_days"], 3.0)
        self.assertTrue(enriched[2]["away_short_rest"])

    def test_enrich_itscalledsoccer_columns_with_mock_weather(self) -> None:
        matches = [
            {
                "game_id": "g1",
                "date_time_utc": "2025-04-06 02:30:00 UTC",
                "home_team_name": "Inter Miami CF",
                "away_team_name": "San Diego FC",
            }
        ]
        enriched = enrich_matches(
            matches,
            include_weather=True,
            weather_client=_mock_weather_client(),
        )
        row = enriched[0]
        self.assertEqual(row["game_id"], "g1")
        self.assertEqual(row["venue_stadium"], "Chase Stadium")
        self.assertEqual(row["away_tz_diff_hours"], 3.0)
        self.assertEqual(row["away_jet_lag_direction"], "eastward")
        self.assertEqual(row["weather_temp_c"], 21.0)
        self.assertAlmostEqual(row["weather_temp_f"], 69.8, places=1)
        self.assertEqual(row["weather_humidity_pct"], 55.0)
        self.assertIsNotNone(row["weather_wbgt_approx_c"])

    def test_enrich_empty_list(self) -> None:
        self.assertEqual(enrich_matches([], include_weather=False), [])

    def test_enrich_pandas_dataframe_if_available(self) -> None:
        try:
            import pandas as pd
        except ImportError:
            self.skipTest("pandas not installed in this environment")

        df = pd.DataFrame(
            [
                {"date": "2025-05-01", "home_team": "San Diego FC", "away_team": "LAFC"},
                {"date": "2025-05-04", "home_team": "Real Salt Lake", "away_team": "San Diego FC"},
            ]
        )
        enriched_df = enrich_matches(
            df,
            include_weather=True,
            weather_client=_mock_weather_client(),
        )
        self.assertIsInstance(enriched_df, pd.DataFrame)
        self.assertEqual(len(enriched_df), 2)
        self.assertEqual(enriched_df.loc[0, "venue_stadium"], "Snapdragon Stadium")
        self.assertTrue(bool(enriched_df.loc[1, "is_high_altitude"]))
        self.assertTrue(bool(enriched_df.loc[1, "away_short_rest"]))
        self.assertEqual(enriched_df.loc[1, "weather_temp_c"], 21.0)


if __name__ == "__main__":
    unittest.main()

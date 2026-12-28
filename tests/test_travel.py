"""Tests for pitchclimate.travel."""

from __future__ import annotations

import unittest

from pitchclimate.stadiums import StadiumCatalog
from pitchclimate.travel import (
    compute_team_travel_and_congestion,
    fixture_congestion_score,
    haversine_km,
    haversine_miles,
    jet_lag_direction,
    stadium_distance_km,
    timezone_diff_hours,
)


class TestTravelAndCongestion(unittest.TestCase):
    def setUp(self) -> None:
        self.catalog = StadiumCatalog(load_builtin=True)

    def test_haversine_accuracy(self) -> None:
        # Identical point
        self.assertEqual(haversine_km(32.7844, -117.1228, 32.7844, -117.1228), 0.0)

        # San Diego (Snapdragon) to New York (Yankee Stadium): ~3,914 km / ~2,432 mi
        sdfc = self.catalog.lookup("SDFC")
        nyc = self.catalog.lookup("NYCFC")
        dist_km = stadium_distance_km(sdfc, nyc)
        dist_mi = haversine_miles(sdfc.latitude, sdfc.longitude, nyc.latitude, nyc.longitude)
        self.assertGreater(dist_km, 3880.0)
        self.assertLess(dist_km, 3960.0)
        self.assertAlmostEqual(dist_mi, dist_km * 0.6213711922, places=3)

        # Short derby: LAFC (BMO) to LA Galaxy (Dignity Health Sports Park): ~16.6 km
        lafc = self.catalog.lookup("LAFC")
        lag = self.catalog.lookup("LAG")
        derby_km = stadium_distance_km(lafc, lag)
        self.assertGreater(derby_km, 14.0)
        self.assertLess(derby_km, 20.0)

    def test_timezone_diff_hours_and_jet_lag_direction(self) -> None:
        # Pacific -> Eastern = +3h eastward
        east = timezone_diff_hours("America/Los_Angeles", "America/New_York", "2025-04-15T19:00:00Z")
        self.assertEqual(east, 3.0)
        self.assertEqual(jet_lag_direction(east), "eastward")

        # Eastern -> Pacific = -3h westward
        west = timezone_diff_hours("America/New_York", "America/Los_Angeles", "2025-04-15T19:00:00Z")
        self.assertEqual(west, -3.0)
        self.assertEqual(jet_lag_direction(west), "westward")

        # Same timezone
        same = timezone_diff_hours("America/Los_Angeles", "America/Vancouver", "2025-04-15T19:00:00Z")
        self.assertEqual(same, 0.0)
        self.assertEqual(jet_lag_direction(same), "none")

        # Pacific -> Mountain = +1h
        mtn = timezone_diff_hours("America/Los_Angeles", "America/Denver", "2025-06-01T19:00:00Z")
        self.assertEqual(mtn, 1.0)

    def test_fixture_congestion_score_bounds_and_monotonicity(self) -> None:
        fresh = fixture_congestion_score(
            rest_days=7.0,
            matches_last_7d=0,
            matches_last_14d=1,
            rolling_travel_14d_km=0.0,
            tz_diff_hours=0.0,
        )
        self.assertEqual(fresh, 0.0)

        congested_east = fixture_congestion_score(
            rest_days=3.0,
            matches_last_7d=2,
            matches_last_14d=4,
            rolling_travel_14d_km=6000.0,
            tz_diff_hours=3.0,
        )
        congested_west = fixture_congestion_score(
            rest_days=3.0,
            matches_last_7d=2,
            matches_last_14d=4,
            rolling_travel_14d_km=6000.0,
            tz_diff_hours=-3.0,
        )
        self.assertGreater(congested_east, congested_west)
        self.assertLessEqual(congested_east, 100.0)
        self.assertGreater(congested_east, 60.0)

    def test_rolling_travel_rest_days_and_short_rest(self) -> None:
        matches = [
            # Match 0: SDFC plays at home
            {"date": "2025-04-01T02:00:00Z", "home_team": "San Diego FC", "away_team": "LAFC"},
            # Match 1: 7 days later, SDFC travels to Colorado
            {"date": "2025-04-08T02:00:00Z", "home_team": "Colorado Rapids", "away_team": "San Diego FC"},
            # Match 2: 3 days later (short rest!), SDFC flies from Colorado to NYC
            {"date": "2025-04-11T02:00:00Z", "home_team": "New York City FC", "away_team": "San Diego FC"},
            # Match 3: 10 days later (outside 7d window, inside 14d/30d), SDFC returns home
            {"date": "2025-04-21T02:00:00Z", "home_team": "San Diego FC", "away_team": "Austin FC"},
        ]

        metrics = compute_team_travel_and_congestion(matches, catalog=self.catalog)
        self.assertEqual(len(metrics), 4)

        # Match 0: first match -> rest_days is None, short_rest is False
        self.assertIsNone(metrics[0]["home_rest_days"])
        self.assertFalse(metrics[0]["home_short_rest"])
        self.assertEqual(metrics[0]["home_leg_distance_km"], 0.0)

        # Match 1: SDFC away at Colorado, 7 days rest
        self.assertEqual(metrics[1]["away_rest_days"], 7.0)
        self.assertFalse(metrics[1]["away_short_rest"])
        self.assertEqual(metrics[1]["away_tz_diff_hours"], 1.0)
        self.assertEqual(metrics[1]["away_jet_lag_direction"], "eastward")
        sd_to_col = metrics[1]["away_leg_distance_km"]
        self.assertGreater(sd_to_col, 1300.0)
        self.assertEqual(metrics[1]["away_rolling_travel_7d_km"], sd_to_col)

        # Match 2: SDFC away at NYC, 3 days rest -> short_rest True!
        self.assertEqual(metrics[2]["away_rest_days"], 3.0)
        self.assertTrue(metrics[2]["away_short_rest"])
        self.assertEqual(metrics[2]["away_tz_diff_hours"], 3.0)
        col_to_nyc = metrics[2]["away_leg_distance_km"]
        self.assertGreater(col_to_nyc, 2500.0)
        # 7d rolling travel includes both SD->COL (3d ago) and COL->NYC
        self.assertAlmostEqual(
            metrics[2]["away_rolling_travel_7d_km"], sd_to_col + col_to_nyc, places=1
        )
        self.assertGreater(metrics[2]["away_congestion_score"], 45.0)
        self.assertGreater(
            metrics[2]["away_congestion_score"], metrics[1]["away_congestion_score"]
        )

        # Match 3: SDFC returns home from NYC after 10 days
        self.assertEqual(metrics[3]["home_rest_days"], 10.0)
        self.assertFalse(metrics[3]["home_short_rest"])
        nyc_to_sd = metrics[3]["home_leg_distance_km"]
        self.assertGreater(nyc_to_sd, 3850.0)
        # 7d rolling travel is only the return leg; 14d includes COL->NYC + SD->COL + NYC->SD
        self.assertAlmostEqual(metrics[3]["home_rolling_travel_7d_km"], nyc_to_sd, places=1)
        self.assertAlmostEqual(
            metrics[3]["home_rolling_travel_14d_km"],
            sd_to_col + col_to_nyc + nyc_to_sd,
            places=1,
        )
        self.assertAlmostEqual(
            metrics[3]["home_rolling_travel_30d_km"],
            sd_to_col + col_to_nyc + nyc_to_sd,
            places=1,
        )


if __name__ == "__main__":
    unittest.main()

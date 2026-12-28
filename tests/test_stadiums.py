"""Tests for pitchcontext.stadiums."""

from __future__ import annotations

import unittest
from zoneinfo import ZoneInfo

from pitchcontext.stadiums import Stadium, StadiumCatalog, get_stadium, lookup_stadium


ALL_30_MLS_TEAMS = [
    "San Diego FC",
    "Los Angeles FC",
    "LA Galaxy",
    "Seattle Sounders FC",
    "Portland Timbers",
    "Vancouver Whitecaps FC",
    "San Jose Earthquakes",
    "Colorado Rapids",
    "Real Salt Lake",
    "FC Dallas",
    "Austin FC",
    "Houston Dynamo FC",
    "Sporting Kansas City",
    "St. Louis City SC",
    "Minnesota United FC",
    "Chicago Fire FC",
    "Columbus Crew",
    "FC Cincinnati",
    "Nashville SC",
    "Atlanta United FC",
    "Charlotte FC",
    "Inter Miami CF",
    "Orlando City SC",
    "D.C. United",
    "Philadelphia Union",
    "New York Red Bulls",
    "New York City FC",
    "New England Revolution",
    "Toronto FC",
    "CF Montréal",
]


class TestStadiumCatalog(unittest.TestCase):
    def setUp(self) -> None:
        self.catalog = StadiumCatalog(load_builtin=True)

    def test_all_30_mls_clubs_loaded(self) -> None:
        self.assertEqual(len(self.catalog), 30)
        for team in ALL_30_MLS_TEAMS:
            stadium = self.catalog.get(team)
            self.assertIsNotNone(stadium, f"Missing MLS club: {team}")
            assert stadium is not None
            self.assertEqual(stadium.league, "MLS")
            self.assertIn(stadium.surface, {"grass", "turf"})
            self.assertIn(stadium.roof, {"open", "retractable", "dome"})
            self.assertGreater(stadium.capacity, 10000)
            # Validate IANA timezone string
            ZoneInfo(stadium.timezone)

    def test_san_diego_fc_snapdragon(self) -> None:
        sdfc = self.catalog.lookup("San Diego FC")
        self.assertEqual(sdfc.team_abbr, "SDFC")
        self.assertEqual(sdfc.stadium, "Snapdragon Stadium")
        self.assertEqual(sdfc.city, "San Diego")
        self.assertEqual(sdfc.surface, "grass")
        self.assertEqual(sdfc.roof, "open")
        self.assertEqual(sdfc.timezone, "America/Los_Angeles")
        self.assertAlmostEqual(sdfc.latitude, 32.7844, places=3)
        self.assertAlmostEqual(sdfc.longitude, -117.1228, places=3)

        # Alias / abbreviation / stadium name lookups
        self.assertEqual(self.catalog.lookup("sdfc"), sdfc)
        self.assertEqual(self.catalog.lookup("snapdragon stadium"), sdfc)
        self.assertEqual(self.catalog.lookup("SD"), sdfc)

    def test_high_altitude_stadiums(self) -> None:
        col = self.catalog.lookup("Colorado Rapids")
        rsl = self.catalog.lookup("Real Salt Lake")
        self.assertEqual(col.elevation_m, 1609)
        self.assertEqual(rsl.elevation_m, 1360)

    def test_case_insensitive_punctuation_and_accent_aliases(self) -> None:
        self.assertEqual(self.catalog.lookup("CF Montreal").team_abbr, "MTL")
        self.assertEqual(self.catalog.lookup("cf montréal").team_abbr, "MTL")
        self.assertEqual(self.catalog.lookup("DC United").team_abbr, "DC")
        self.assertEqual(self.catalog.lookup("d.c. united").team_abbr, "DC")
        self.assertEqual(self.catalog.lookup("NYCFC").team_abbr, "NYC")
        self.assertEqual(self.catalog.lookup("NY Red Bulls").team_abbr, "RBNY")
        self.assertEqual(self.catalog.lookup("Red Bull Arena").team_abbr, "RBNY")
        self.assertEqual(self.catalog.lookup("CITYPARK").team_abbr, "STL")
        self.assertEqual(self.catalog.lookup("Sporting KC").team_abbr, "SKC")
        self.assertEqual(self.catalog.lookup("LAFC").team, "Los Angeles FC")

    def test_unknown_lookup_behavior(self) -> None:
        self.assertIsNone(self.catalog.get("Nonexistent FC"))
        self.assertIsNone(self.catalog.get(""))
        with self.assertRaises(KeyError):
            self.catalog.lookup("Nonexistent FC")

    def test_register_custom_stadium_and_league_filter(self) -> None:
        custom = Stadium(
            team="Club Tijuana",
            team_abbr="TIJ",
            stadium="Estadio Caliente",
            city="Tijuana",
            state_or_province="BC",
            country="Mexico",
            latitude=32.5061,
            longitude=-116.9936,
            elevation_m=72,
            surface="turf",
            roof="open",
            timezone="America/Tijuana",
            capacity=27333,
            league="Liga MX",
            aliases=("Xolos", "Xolos de Tijuana"),
        )
        self.catalog.register(custom)
        self.assertEqual(len(self.catalog), 31)
        self.assertEqual(self.catalog.lookup("Xolos"), custom)
        self.assertEqual(len(self.catalog.list_stadiums(league="Liga MX")), 1)
        self.assertEqual(len(self.catalog.list_stadiums(league="MLS")), 30)

    def test_module_level_helpers(self) -> None:
        self.assertEqual(lookup_stadium("SDFC").stadium, "Snapdragon Stadium")
        self.assertIsNone(get_stadium("Unknown Club XYZ"))


if __name__ == "__main__":
    unittest.main()

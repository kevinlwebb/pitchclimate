"""Tests for pitchclimate.weather."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
import tempfile
import unittest

from pitchclimate.weather import (
    ARCHIVE_ENDPOINT,
    FORECAST_ENDPOINT,
    OpenMeteoClient,
    WeatherFetchError,
    compute_heat_index_c,
    compute_wbgt_approx_c,
)


def _sample_open_meteo_payload(date_str: str) -> dict:
    times = [f"{date_str}T{hour:02d}:00" for hour in range(24)]
    return {
        "latitude": 32.78,
        "longitude": -117.12,
        "hourly": {
            "time": times,
            "temperature_2m": [15.0 + (h * 0.5) for h in range(24)],
            "relative_humidity_2m": [60.0] * 24,
            "wind_speed_10m": [12.5] * 24,
            "precipitation": [0.0 if h != 19 else 1.4 for h in range(24)],
        },
    }


class TestWeather(unittest.TestCase):
    def test_heat_index_and_wbgt_calculations(self) -> None:
        # Hot & humid conditions (32°C / 89.6°F, 70% RH) -> Heat Index substantially above air temp
        hi_hot = compute_heat_index_c(32.0, 70.0)
        self.assertGreater(hi_hot, 38.0)
        self.assertLess(hi_hot, 43.0)

        # Cool conditions (15°C, 50% RH) -> Heat Index close to air temp
        hi_cool = compute_heat_index_c(15.0, 50.0)
        self.assertGreater(hi_cool, 13.0)
        self.assertLess(hi_cool, 16.5)

        # WBGT approximation at 30°C, 70% RH -> around 32.5°C
        wbgt = compute_wbgt_approx_c(30.0, 70.0)
        self.assertGreater(wbgt, 30.0)
        self.assertLess(wbgt, 35.0)

    def test_archive_vs_forecast_endpoint_selection_and_parsing(self) -> None:
        called_urls: list[str] = []

        def fake_http_get(url: str, timeout: float) -> dict:
            called_urls.append(url)
            if "2024-06-15" in url:
                return _sample_open_meteo_payload("2024-06-15")
            return _sample_open_meteo_payload("2026-12-28")

        client = OpenMeteoClient(http_get=fake_http_get)
        now = datetime(2026, 12, 28, 12, 0, tzinfo=timezone.utc)

        # Historical date -> archive endpoint
        wx_hist = client.get_kickoff_weather(
            32.7844, -117.1228, "2024-06-15T19:20:00Z", now_utc=now
        )
        self.assertIsNotNone(wx_hist)
        assert wx_hist is not None
        self.assertEqual(wx_hist.source, "archive")
        self.assertTrue(called_urls[0].startswith(ARCHIVE_ENDPOINT))
        # Closest hour to 19:20 is 19:00 -> temp = 15 + 19*0.5 = 24.5°C, precip = 1.4mm
        self.assertAlmostEqual(wx_hist.temperature_c, 24.5, places=2)
        self.assertAlmostEqual(wx_hist.temperature_f, 76.1, places=1)
        self.assertAlmostEqual(wx_hist.relative_humidity_pct, 60.0, places=1)
        self.assertAlmostEqual(wx_hist.wind_speed_kmh, 12.5, places=1)
        self.assertAlmostEqual(wx_hist.precipitation_mm, 1.4, places=2)

        # Today / upcoming date -> forecast endpoint
        wx_fc = client.get_kickoff_weather(
            32.7844, -117.1228, "2026-12-28T19:00:00Z", now_utc=now
        )
        assert wx_fc is not None
        self.assertEqual(wx_fc.source, "forecast")
        self.assertTrue(called_urls[1].startswith(FORECAST_ENDPOINT))

    def test_disk_cache_avoids_duplicate_requests(self) -> None:
        calls = 0

        def fake_http_get(url: str, timeout: float) -> dict:
            nonlocal calls
            calls += 1
            return _sample_open_meteo_payload("2024-07-04")

        now = datetime(2026, 12, 28, 12, 0, tzinfo=timezone.utc)
        with tempfile.TemporaryDirectory() as tmpdir:
            client1 = OpenMeteoClient(cache_dir=tmpdir, http_get=fake_http_get)
            wx1 = client1.get_kickoff_weather(
                32.7844, -117.1228, "2024-07-04T20:00:00Z", now_utc=now
            )
            self.assertIsNotNone(wx1)
            self.assertEqual(calls, 1)

            # Second client instance pointing to same cache_dir should hit disk cache
            client2 = OpenMeteoClient(cache_dir=tmpdir, http_get=fake_http_get)
            wx2 = client2.get_kickoff_weather(
                32.7844, -117.1228, "2024-07-04T20:00:00Z", now_utc=now
            )
            self.assertEqual(wx1, wx2)
            self.assertEqual(calls, 1)
            self.assertEqual(len(list(Path(tmpdir).glob("*.json"))), 1)

    def test_error_handling(self) -> None:
        def failing_get(url: str, timeout: float) -> dict:
            raise WeatherFetchError("Simulated network failure")

        client = OpenMeteoClient(http_get=failing_get)
        with self.assertRaises(WeatherFetchError):
            client.get_kickoff_weather(32.78, -117.12, "2024-05-01T19:00:00Z", raise_on_error=True)

        result = client.get_kickoff_weather(
            32.78, -117.12, "2024-05-01T19:00:00Z", raise_on_error=False
        )
        self.assertIsNone(result)


if __name__ == "__main__":
    unittest.main()

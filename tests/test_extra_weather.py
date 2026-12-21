"""Проверка единиц, отбраковки и изоляции сезонных источников."""
import gzip
from pathlib import Path
import tempfile
import unittest

import pandas as pd

import extra_weather as ew


class ExtraWeatherTest(unittest.TestCase):
    def test_quality_and_units(self):
        with tempfile.TemporaryDirectory() as work:
            path = Path(work) / "RSM00027612.csv.gz"
            with gzip.open(path, "wt", encoding="ascii") as f:
                for element, value, flag in [("TAVG", -32, ""), ("PRCP", 17, ""),
                                             ("SNWD", 61, ""), ("TMIN", -400, "X")]:
                    f.write(f"RSM00027612,20200101,{element},{value},,{flag},S,\n")
            coords = pd.DataFrame([dict(station="27612", lat=55.83, lon=37.62)])
            daily, rejected = ew.read_ghcn(path, coords)
            self.assertEqual(rejected, 1)
            self.assertTrue(pd.isna(daily.tmin.iloc[0]))
            self.assertEqual(daily.temperature.iloc[0], -3.2)
            self.assertEqual(daily.precipitation.iloc[0], 1.7)
            self.assertEqual(daily.snow_depth_mm.iloc[0], 61)

    def test_partial_season_keeps_baseline(self):
        dates = pd.date_range("2018-09-01", "2023-04-04").difference(pd.to_datetime(["2023-02-01"]))
        q = pd.DataFrame(dict(provider=ew.GHCN, station="27612", lat=55.83, lon=37.62,
                              date=dates, temperature=-1., precipitation=1.))
        base = pd.DataFrame(dict(provider="RusWeather-GF", station="27612", lat=55.83, lon=37.62,
                                 year=[2022, 2023], march_years=5, march_anomaly_c=1.,
                                 autumn_mm=50., winter_mm=20., frost_days=88))
        sites, eligible, count = ew.merge_seasons(base, q, 2022, 2023)
        self.assertEqual(count, 1)
        self.assertEqual(eligible.year.tolist(), [2022])
        self.assertEqual(eligible.winter_mm.iloc[0], 90.)
        self.assertEqual(sites.set_index("year").loc[2023, "provider"], "RusWeather-GF")

    def test_open_meteo_without_daily_mean(self):
        with tempfile.TemporaryDirectory() as work:
            f = Path(work) / "open.csv"
            f.write_text("latitude,longitude\n55.78,37.58\n\n"
                         "time,temperature_2m_min (°C),temperature_2m_max (°C),"
                         "precipitation_sum (mm),snowfall_sum (cm)\n2024-01-02,-5,2,7,3\n", encoding="utf-8")
            t = ew.read_open(f)
            self.assertTrue(t.temperature.isna().all())
            self.assertEqual(t.snowfall_cm.iloc[0], 3)

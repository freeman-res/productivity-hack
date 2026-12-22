"""Generate disposable Series IV outputs using the same writers as production."""

import json
import tempfile
import unittest
from pathlib import Path
import pandas as pd

import train_winter as tw
from backend.series import PAIRS, REGION, build, enrich_snapshot


def sample_run(path):
    years = list(range(2007, 2027))
    sites = pd.DataFrame(
        dict(
            year=years,
            provider="A",
            station="S",
            lat=54.0,
            lon=37.0,
            autumn_mm=100.0,
            winter_mm=90.0,
            frost_days=80,
            march_years=5,
            march_anomaly_c=1.0,
        )
    )
    metrics = []
    for group, crop in PAIRS:
        raw = pd.DataFrame(
            dict(
                year=years,
                group=group,
                kultur=tw.CROPS[crop],
                oktmo="00123456",
                oktmo_stable="00123456",
                municipality="Тестовый район",
                region_name=REGION,
                geo_lat=54.0,
                geo_lon=37.0,
                yield_t_ha=[3 + i / 10 for i in range(len(years) - 1)] + [None],
            )
        )
        data = tw.wf.make_inputs(raw, raw, sites)
        data[tw.TARGET] = raw[tw.TARGET]
        data["sown_ha"] = 50.0
        m, _, _ = tw.experiment(data, sites, group, crop, path / f"{group}_{crop}")
        metrics.append(m)
    m = pd.concat(metrics)
    tw.train.csv(
        m[m.stage.eq("test") & m.year.eq("both") & m.selected], path / "summary.csv"
    )
    tw.write_json(
        path / "run.json", dict(completed=True, year=2026, pairs=PAIRS, smoke=False)
    )


class BridgeTest(unittest.TestCase):
    def test_roundtrip(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)
            sample_run(path)
            data = build(path)
            json.dumps(data, allow_nan=False)
            self.assertEqual(
                data["manifest"]["counts"],
                dict(places=1, forecast=6, actuals=114, check=12),
            )
            self.assertEqual(data["places"][0]["id"], "00123456")
            for f in data["forecast"]:
                f.pop("weather")
                f.pop("terms")
            enrich_snapshot(data, path)
            for f in data["forecast"]:
                self.assertEqual(f["weather"]["station"], "S")
                self.assertAlmostEqual(sum(f["terms"].values()), f["prediction"])
            data["forecast"][-1]["prediction"] += 1
            with self.assertRaisesRegex(ValueError, "Расхождение"):
                enrich_snapshot(data, path)
            summary = pd.read_csv(path / "summary.csv")
            summary["MAE"] += 1
            tw.train.csv(summary, path / "summary.csv")
            with self.assertRaisesRegex(ValueError, "summary.csv"):
                build(path)

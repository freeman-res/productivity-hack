"""Cross-check the packaged map, forecast, validation and farm calculations."""
import json
from pathlib import Path
from statistics import mean
import unittest

from backend.calculators import Calculators
from backend.server import bundled

BASE = Path(__file__).resolve().parents[1] / "backend/national"


def load(name):
    return json.loads((BASE / name).read_text(encoding="utf-8"))


class Regions(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.index = load("index.json")
        cls.regions = cls.index["regions"]
        cls.bundles = {}
        for r in cls.regions:
            code = r["code"]
            cls.bundles[code] = bundled()[0] if code == "TUL" else load(code+".json")

    def test_inventory(self):
        self.assertEqual(len(self.regions), 82)
        self.assertEqual(len(self.bundles), 82)
        codes = set()
        forecasts = 0
        for code, data in self.bundles.items():
            self.assertTrue(self.index["paths"][code].startswith("M"))
            ids = {p["id"] for p in data["places"]}
            self.assertFalse(codes & ids)
            codes.update(ids)
            forecasts += len(data["forecast"])
            self.assertEqual(ids, {r["id"] for r in data["forecast"]})
            for name in ("forecast","actuals","check"):
                keys = {(r["id"],r["year"],r["category"],r["crop"]) for r in data[name]}
                self.assertEqual(len(keys),len(data[name]))
                self.assertTrue(all(k[0] in ids for k in keys))
            if code != "TUL":
                shapes = load(code+".geojson")["features"]
                polygons = [f["properties"]["id"] for f in shapes if f["properties"]["id"]]
                self.assertTrue(polygons)
                self.assertTrue(set(polygons) <= ids)
                self.assertEqual(len(set(polygons)),len(polygons))
        self.assertEqual((len(codes),forecasts),(2209,8413))

    def test_regional_values(self):
        for r in self.regions:
            data = self.bundles[r["code"]]
            self.assertEqual(data["manifest"]["region"], r["name"])
            for name, stats in r["stats"].items():
                def match(row):
                    return row["category"]+"_"+row["crop"] == name
                values = [f["prediction"] for f in data["forecast"] if match(f)]
                errors = [abs(c["actual"]-c["prediction"]) for c in data["check"] if match(c)]
                self.assertEqual(len(values),stats["n"])
                self.assertEqual(len(errors),stats["checks"])
                self.assertAlmostEqual(mean(values) if values else None,stats["mean"])
                self.assertAlmostEqual(mean(errors) if errors else None,stats["mae"])
                self.assertTrue(all(c["year"] in (2024,2025) for c in data["check"]))

    def test_calculators_all_regions(self):
        for code,data in self.bundles.items():
            calculator = Calculators(BASE.parent/"snapshot" if code=="TUL" else BASE,data)
            for f in data["forecast"]:
                result = calculator.calculate(dict(district=f["id"],category=f["category"],
                    crop=f["crop"],area_ha=2,economics=dict(price=1234,cost_ha=500)))
                self.assertAlmostEqual(float(result["harvest"]["tons"]),f["prediction"]*2)
                if result["interval"]:
                    self.assertEqual(result["interval"]["scenarios"][1]["tons"],result["harvest"]["tons"])
            f = data["forecast"][0]
            crops = {c:dict(area=2 if c==f["crop"] else 0,price=1234,cost=500) for c in ("potato","wheat")}
            plan = calculator.plan(dict(total=3,fixed=100,district=f["id"],category=f["category"],crops=crops))
            self.assertEqual(plan["run_id"],data["manifest"]["run_id"])
            self.assertAlmostEqual(float(plan["profit"]),f["prediction"]*2*1234-1100)

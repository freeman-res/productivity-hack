import json
import math
import unittest
from decimal import Decimal as D
from backend.server import bundled
from backend.attribution import decompose, describe
from backend.calculators import Calculators


class FinalTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data, cls.folder = bundled()
        cls.calc = Calculators(cls.folder, cls.data)
        cls.audit = json.loads((cls.folder / "audit.json").read_text(encoding="utf-8"))

    def form(self):
        return dict(
            district="70504000",
            category="all",
            total=100,
            fixed="12000",
            crops=dict(
                potato=dict(area="30,5", price=15000, cost=220000),
                wheat=dict(area=60, price=14000, cost=35000),
            ),
        )

    def test_scoped_plan(self):
        f = self.form()
        r = self.calc.plan(f)
        self.assertEqual(r["free"], D("9.5"))
        self.assertEqual(r["costs"], D("8822000"))
        self.assertEqual(r["profit"], r["revenue"] - r["costs"])
        self.assertEqual(
            sum(v["profit"] for v in r["crops"].values()) - 12000, r["profit"]
        )
        self.assertEqual(r["scenarios"][1], r["profit"])
        self.assertLess(r["scenarios"][0], r["profit"])
        self.assertGreater(r["scenarios"][2], r["profit"])

    def test_invalid_area(self):
        for v in ("40.00001", "-1", True, "nan", "0.0000001", None):
            f = self.form()
            f["crops"]["potato"]["area"] = v
            with self.assertRaises(ValueError):
                self.calc.plan(f)

    def test_zero_and_break_even(self):
        f = self.form()
        f["crops"]["potato"]["area"] = 0
        f["crops"]["wheat"].update(price=0, cost=0)
        f["fixed"] = 0
        r = self.calc.plan(f)
        self.assertEqual(r["profit"], 0)
        self.assertEqual(r["crops"]["potato"]["tons"], 0)
        self.assertIsNone(r["roi"])
        self.assertIsNone(r["crops"]["wheat"]["yield_min"])
        f["crops"]["wheat"]["area"] = 0
        with self.assertRaises(ValueError):
            self.calc.plan(f)

    def test_all_plans_and_partial_coverage(self):
        for p in self.data["places"]:
            for category in ("all", "org", "farm"):
                f = self.form()
                f.update(district=p["id"], category=category)
                seen = False
                for c in f["crops"]:
                    if (p["id"], category, c) not in self.calc.forecasts:
                        f["crops"][c]["area"] = 0
                    else:
                        seen = True
                if seen:
                    plan = self.calc.plan(f)
                    self.assertTrue(plan["used"] > 0)
                    self.assertEqual(plan["used"] + plan["free"], 100)

    def test_coverage(self):
        archive = json.loads((self.folder / "spei_march.json").read_text())["march"]
        self.assertEqual(len(archive), 25)
        for p in self.data["places"]:
            years = archive[p["id"]]
            self.assertEqual(set(years), set(map(str, range(2012, 2024))))
            for r in years.values():
                self.assertEqual(set(r), {"1", "3", "6", "12"})
                self.assertTrue(all(math.isfinite(x) for x in r.values()))
            point = self.audit["points"][p["id"]]
            self.assertLessEqual(point["km"], 100)
            self.assertEqual(len(point["years"]), 11)
            for w in point["years"].values():
                self.assertEqual(w["march_years"], 5)
                self.assertTrue(0 <= w["frost_days"] <= 91)

    def test_attributions_and_metrics(self):
        self.assertEqual(self.audit["run_id"], self.data["manifest"]["run_id"])
        self.assertEqual(len(self.data["forecast"]), 131)
        for f in self.data["forecast"]:
            t = self.audit["tasks"][f["category"] + "_" + f["crop"]]
            v = t["forecast"][f["id"]]
            self.assertAlmostEqual(sum(v["terms"].values()), v["prediction"], places=10)
            self.assertAlmostEqual(v["terms"]["history3"], f["history"])
            if f["model"] == "history3":
                years = [
                    a
                    for a in self.data["actuals"]
                    if a["id"] == f["id"]
                    and a["category"] == f["category"]
                    and a["crop"] == f["crop"]
                    and 2023 <= a["year"] <= 2025
                    and a["actual"] is not None
                ]
                if len(years) >= 2 or (len(years) == 1 and years[0]["year"] == 2025):
                    self.assertAlmostEqual(
                        sum(a["actual"] for a in years) / len(years), f["prediction"]
                    )
        count = 0
        for key, t in self.audit["tasks"].items():
            rows = [
                c for c in self.data["check"] if c["category"] + "_" + c["crop"] == key
            ]
            count += len(rows)
            m = t["metrics"]["both"]
            self.assertEqual(m["n"], len(rows))
            self.assertAlmostEqual(
                sum(abs(c["history"] - c["actual"]) for c in rows) / len(rows),
                m["history3"],
            )
        self.assertEqual(count, 242)

    def test_exact_scaling(self):
        import pandas as pd
        from sklearn.pipeline import make_pipeline
        from sklearn.preprocessing import StandardScaler
        from sklearn.linear_model import Ridge

        x = pd.DataFrame({"anchor": [1.0, 2.0, 3.0], "autumn_mm": [30.0, 120.0, 90.0]})
        models = {
            "direct_winter": make_pipeline(StandardScaler(), Ridge()).fit(
                x, [4.0, 5.0, 8.0]
            ),
            "delta_winter": make_pipeline(StandardScaler(), Ridge()).fit(
                x[["autumn_mm"]], [3.0, 3.0, 5.0]
            ),
        }
        desc = describe(models)
        for key, m in models.items():
            value = m.predict(x[list(m.feature_names_in_)])[0] + (
                1 if key == "delta_winter" else 0
            )
            row = dict(model=key, history3=1, autumn_mm=30, predicted_t_ha=value)
            self.assertAlmostEqual(sum(decompose(row, desc).values()), value)
            row["predicted_t_ha"] += 1
            with self.assertRaises(ValueError):
                decompose(row, desc)

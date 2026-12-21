import unittest
from decimal import Decimal
from unittest.mock import patch
from pathlib import Path

from backend.calculators import Calculators, REGION, estimate_band, scenarios


class CalculatorsTest(unittest.TestCase):
    def setUp(self):
        forecast = dict(id="001", category="all", crop="wheat", model="delta_winter",
                        prediction=3.72, history=3.61)
        self.calc = Calculators(Path("."), dict(forecast=[forecast], manifest=dict(run_id="test")))
        self.body = dict(district="001", category="all", crop="wheat", area_ha="1000",
                         economics=dict(price="15000", cost_ha="40000", extra=0))
        mock = patch.object(self.calc, "band", return_value=None)
        mock.start()
        self.addCleanup(mock.stop)

    def test_harvest_profit_and_break_even(self):
        result = self.calc.calculate(self.body)
        self.assertEqual(result["harvest"]["tons"], 3720)
        self.assertEqual(result["harvest"]["difference_tons"], 110)
        e = result["economics"]
        self.assertEqual(e["revenue"], 55_800_000)
        self.assertEqual(e["profit"], 15_800_000)
        self.assertEqual(e["roi_pct"], Decimal("39.5"))
        self.assertAlmostEqual(float(e["break_even_price"]), 40000 / 3.72)
        self.assertAlmostEqual(float(e["break_even_yield"]), 40000 / 15000)

    def test_comma_and_one_time_expenses(self):
        self.body["area_ha"] = "2,5"
        self.body["economics"]["extra"] = "125,29"
        result = self.calc.calculate(self.body)
        self.assertEqual(result["harvest"]["tons"], Decimal("9.30"))
        self.assertEqual(result["economics"]["total_cost"], Decimal("100125.29"))

    def test_zero_and_loss(self):
        self.body["economics"] = dict(price=0, cost_ha=0)
        e = self.calc.calculate(self.body)["economics"]
        self.assertIsNone(e["roi_pct"])
        self.assertIsNone(e["break_even_yield"])
        self.body["economics"]["extra"] = 123
        self.assertEqual(self.calc.calculate(self.body)["economics"]["profit"], -123)

    def test_invalid_or_unavailable(self):
        for v in [True, 0, "0,0", "-1", "NaN", "", "1e5", None]:
            with self.assertRaises(ValueError):
                self.calc.calculate(dict(self.body, area_ha=v))
        with self.assertRaises(ValueError):
            self.calc.calculate(dict(self.body, category="org"))
        with self.assertRaises(ValueError):
            self.calc.calculate(dict(self.body, economics=dict(price=-10, cost_ha=1)))

    def test_interval_without_test_leakage(self):
        cv = [dict(year=2016+i%8, region_name=REGION, trained_through=2015,
                   oktmo_stable=str(i), yield_t_ha=i, history3=0) for i in range(40)]
        test = [dict(cv[0], year=2024, yield_t_ha=v) for v in (1, 200)]
        band = estimate_band(cv, test, "history3")
        self.assertEqual((band["width"], band["covered"], band["check_n"]), (31, 1, 2))
        self.assertEqual(estimate_band(cv, [], "history3")["width"], 31)
        self.assertIsNone(estimate_band(cv[:10], test, "history3"))
        self.assertEqual(scenarios(band, Decimal(1), Decimal(5))["scenarios"][0]["tons"], 0)
        with self.assertRaises(ValueError):
            estimate_band(cv + [cv[0]], test, "history3")
        cv[0]["trained_through"] = 2016
        with self.assertRaises(ValueError):
            estimate_band(cv, test, "history3")

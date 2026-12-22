import unittest

from backend.calculators import Calculators
from backend.server import bundled


class SnapshotTest(unittest.TestCase):
    def test_all_forecasts(self):
        data, path = bundled()
        calc = Calculators(path, data)
        for row in data["forecast"]:
            result = calc.calculate(dict(district=row["id"], category=row["category"],
                                         crop=row["crop"], area_ha="1"))
            self.assertAlmostEqual(float(result["harvest"]["tons"]), row["prediction"])
            if result["interval"]:
                low, middle, high = result["interval"]["scenarios"]
                self.assertLessEqual(low["tons"], middle["tons"])
                self.assertLessEqual(middle["tons"], high["tons"])
                self.assertEqual(middle["tons"], result["harvest"]["tons"])

import unittest
import tempfile
from pathlib import Path
from datetime import datetime
import json
try:
    import netCDF4 as nc
except ImportError:
    nc = None
from ml.import_spei import WINDOWS, locate, extract, ROOT


def fixture(folder):
    for w in WINDOWS:
        with nc.Dataset(folder/f"spei{w:02}.nc","w") as ds:
            for name, values in [("lat",[55,54.5,54,53.5,53]),("lon",[35+i*.5 for i in range(10)])]:
                ds.createDimension(name,len(values))
                ds.createVariable(name,"f8",(name,))[:] = values
            ds.createDimension("time",4)
            t = ds.createVariable("time","f8",("time",))
            t.units="days since 1901-01-01"
            t[:] = nc.date2num([datetime(2023,3,1),datetime(2023,4,1),datetime(2024,3,1),datetime(2027,3,1)],t.units)
            v = ds.createVariable("spei","f4",("lon","lat","time"),fill_value=-9999.)
            v[:,:,0] = -w/10
            v[:,:,1] = 9
            v[:,:,2] = w/10
            v[:,:,3] = 8
            v[0,0,2] = -9999.


class TestImport(unittest.TestCase):
    def test_missing_and_duplicates(self):
        with tempfile.TemporaryDirectory() as name:
            folder = Path(name)
            with self.assertRaises(ValueError):
                locate([folder])
            for n in ("spei01.nc", "spei01 (1).nc"):
                (folder/n).touch()
            with self.assertRaisesRegex(ValueError,"Две версии"):
                locate([folder])

    @unittest.skipUnless(nc, "netCDF4")
    def test_grid(self):
        with tempfile.TemporaryDirectory() as name:
            folder = Path(name)
            fixture(folder)
            places = json.loads((ROOT/"frontend/dist/data/places.json").read_text(encoding="utf-8"))
            places.append(dict(id="missing",lat=55,lon=35))
            rows = extract(locate([folder]),places)["march"]
            self.assertEqual(len(rows),26)
            self.assertNotIn("2024",rows["missing"])
            for p in places[:-1]:
                r = rows[p["id"]]
                self.assertEqual(set(r),{"2023","2024"})
                self.assertEqual(r["2023"]["3"],-.3)
                self.assertEqual(r["2024"]["12"],1.2)

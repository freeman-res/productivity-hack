"""Локальные тесты Серии IV. Не используют файлы результатов."""
import unittest
import numpy as np
import pandas as pd

import winter_features as wf
import winter_models as wm
from ml_data import TARGET, TULA


def points(years):
    years = list(years)
    return pd.DataFrame(dict(year=years, group="all", kultur="Картофель", oktmo="001",
        oktmo_stable="001", municipality="Район", region_name=TULA, geo_lat=54., geo_lon=37.))


def sites():
    return pd.DataFrame(dict(year=[2026], provider="A", station="S", lat=54., lon=37.,
        autumn_mm=100., winter_mm=90., frost_days=80, march_years=5, march_anomaly_c=1.))


class WinterTests(unittest.TestCase):
    def test_calendar_leap_and_future(self):
        dates = pd.date_range("2019-09-01","2024-04-30")
        d = pd.DataFrame(dict(date=dates, city="S", station_id=None, lat=54., lon=37.,
                         temperature=-1., precipitation=1.))
        d.loc[d.date.dt.month.eq(3), "temperature"] = d.date.dt.year-2020
        d.loc[d.date.dt.month.eq(4), "precipitation"] = 900.
        a = wf.aggregate_weather(wf.seasonal_rows(d, 2020, 2024)).set_index("year")
        self.assertEqual(a.loc[2024,"winter_mm"],91.)
        self.assertEqual(a.loc[2024,"frost_days"],91)
        self.assertEqual(a.loc[2024,"autumn_mm"],91.)
        self.assertAlmostEqual(a.loc[2024,"march_anomaly_c"],4.-1.5)
        self.assertTrue(np.isnan(a.loc[2022,"march_anomaly_c"]))
        d = d[d.date.ne(pd.Timestamp("2024-02-29"))]
        d = pd.concat([d,d[d.date.eq(pd.Timestamp("2024-02-28"))]])
        self.assertNotIn(2024, wf.aggregate_weather(wf.seasonal_rows(d,2020,2024)).year.values)

    def test_site_with_history_and_radius(self):
        first = sites().assign(march_anomaly_c=np.nan, march_years=1)
        second = sites().assign(lat=54.1, station="B")
        out = wf.match_sites(points([2026]), pd.concat([first,second]))
        self.assertEqual(out.station.iat[0],"B")
        far = wf.match_sites(points([2026]),sites().assign(lat=56.))
        self.assertTrue(far[wf.WINTER].isna().all().all())

    def test_exact_lags_and_reserve(self):
        h = points([2022,2023,2024,2025,2026]).assign(yield_t_ha=[4.,5.,6.,13.,99.])
        request = points([2026]).assign(lag1=888., yield_t_ha=990.)
        x = wf.make_inputs(request,h,sites())
        self.assertEqual(x.anchor.iat[0],8.)
        self.assertEqual(x.reserve.iat[0],5.)
        self.assertNotIn(TARGET,x)
        y = wf.make_inputs(request,h[h.year<=2024],sites())
        self.assertTrue(np.isnan(y.lag1.iat[0]))
        self.assertEqual(y.reserve.iat[0],5.)
        self.assertEqual(wm.predict(dict(through=2025,reserve_medians=({},1.)),y,
                         delayed=True).predicted_t_ha.iat[0],5.)
        b = wf.make_inputs(request,h[h.year!=2024],sites())
        self.assertTrue(np.isnan(b.lag2.iat[0]))
        self.assertEqual(b.reserve.iat[0],4.5)

    def test_medians_do_not_see_t_minus_one(self):
        q = points(range(2019,2026)).assign(anchor=5., yield_t_ha=[2,2,2,6,6,6,90])
        for field in wf.WINTER:
            q[field] = 1.
        bundle = wm.fit(q,2026)
        self.assertEqual(bundle["reserve_medians"][1],4.)
        self.assertEqual(bundle["fallback"][1],6.)
        self.assertEqual(bundle[wm.DELTA].n_features_in_,4)
        self.assertEqual(bundle[wm.DIRECT].n_features_in_,5)
        h = points(range(2022,2026)).assign(yield_t_ha=5.)
        q = wf.make_inputs(points([2026]), h, sites()).assign(sown_ha=99999, yield_t_ha=999.)
        y = wm.predict(bundle,q)
        self.assertAlmostEqual(y[wm.DELTA].iat[0],(2+2+2+6+6+6+90)/7)
        q["march_anomaly_c"] = np.nan
        self.assertTrue(wm.predict(bundle,q)[wm.DELTA].eq(5.).all())

    def test_stability_gate(self):
        cv = points(range(2016,2024)).assign(yield_t_ha=10.)
        for n in wm.OUTPUTS:
            cv[n] = 12.
        # 7 побед, но проигрыш по худшему году. Другой метод выиграл только 5 раз.
        cv[wm.DIRECT] = [11.]*7 + [13.]
        cv[wm.DELTA] = [11.]*5 + [12.]*3
        self.assertEqual(wm.select(cv)[0],wm.BASE)
        cv[wm.DELTA] = [11.]*6 + [12.]*2
        winner, scores, _, drops = wm.select(cv)
        self.assertEqual(winner,wm.DELTA)
        self.assertEqual(scores.set_index("model").loc[wm.DELTA,"win_rate"],.75)
        self.assertEqual(len(drops),8)
        with self.assertRaises(ValueError):
            wm.select(pd.concat([cv,cv.assign(year=2024)]))

    def test_area_weights(self):
        d = pd.DataFrame(dict(yield_t_ha=[10.,20.,10.], p=[11.,23.,20.], sown_ha=[1.,3.,np.nan]))
        m = wm.measures(d,"p")
        self.assertEqual(m["n_area"],2)
        self.assertAlmostEqual(m["MAE"],14/3)
        self.assertAlmostEqual(m["MAE_same_rows"],2.)
        self.assertAlmostEqual(m["area_MAE"],2.5)
        self.assertAlmostEqual(m["area_WAPE_pct"],100*10/70)
        self.assertTrue(np.isnan(wm.measures(d.assign(sown_ha=0.),"p")["area_MAE"]))


if __name__=="__main__":
    unittest.main()

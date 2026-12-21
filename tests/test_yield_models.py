"""Быстрые тесты без записи в runs и без обучения на исходной статистике."""
import unittest
import io
import joblib
import numpy as np
import pandas as pd
import train
from train_more import synthetic, fit_block, bundle
from yield_models import (DistrictEffects, ResidualBoost, KEY, BASE, STACK,
                          learn_weights, fit_one, infer)
from ml_data import TARGET, CATS


class ModelTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tr,cls.va,cls.te,cls.fu=synthetic()

    def test_missing_categories_on_reload(self):
        for name in ("ridge","forest","hist"):
            train_data=self.tr.copy()
            train_data.loc[train_data.index%2==0,"soil_type"]=None
            model=train.fit(name,train_data,{},True)
            x=self.va.copy()
            x["soil_type"]=None
            y=x.copy()
            y["soil_type"]="unknown"
            np.testing.assert_allclose(train.predict({name:model},x),train.predict({name:model},y))

    def test_time_guard(self):
        with self.assertRaises(ValueError):
            fit_block(self.va,self.va,[BASE],None,True,"overlap")

    def test_effects_against_dense_gls(self):
        small=self.tr[self.tr[KEY].isin(self.tr[KEY].unique()[:12])]
        y=small[TARGET].to_numpy()
        model=DistrictEffects().fit(small,small[TARGET])
        a=model.matrix(small)
        z=pd.get_dummies(small[KEY],dtype=float).to_numpy()
        v=np.eye(len(y))+model.ratio*(z@z.T)
        inv=np.linalg.inv(v)
        beta=np.linalg.lstsq(a.T@inv@a,a.T@inv@y,rcond=1e-10)[0]
        effects=model.ratio*z.T@inv@(y-a@beta)
        np.testing.assert_allclose(model.predict(small),a@beta+z@effects,atol=1e-6)
        other=small.iloc[:1].copy()
        other[KEY]="never-seen"
        np.testing.assert_allclose(model.predict(other),model.matrix(other)@beta,atol=1e-6)

    def test_residual_cold_start(self):
        model=ResidualBoost(True).fit(self.tr,self.tr[TARGET])
        q=self.fu.iloc[:3].copy()
        q[["yield_lag1","yield_lag2","yield_lag3"]]=np.nan
        q["region_name"]="not-in-train"
        np.testing.assert_allclose(model.predict(q),self.tr[TARGET].median())

    def test_mix_constraints(self):
        a=pd.DataFrame({"right":[1.,2.,3.],"wrong":[7.,9.,12.]})
        w=learn_weights(a,a.right)
        self.assertAlmostEqual(sum(w.values()),1.)
        self.assertGreater(w["right"],.99)
        self.assertGreaterEqual(min(w.values()),0.)

    def test_roundtrip_and_target_isolation(self):
        names=[BASE,"extra_trees","district","residual"]
        trained={n:fit_one(n,self.tr,None,True) for n in names}
        a=self.va.copy()
        changed=a.copy()
        changed[TARGET]=999999.
        weights={n:1./len(names) for n in names}
        expected=sum(infer(n,trained[n],a)*w for n,w in weights.items())
        wired=bundle(trained,STACK,weights)
        memory=io.BytesIO()
        joblib.dump(wired,memory)
        memory.seek(0)
        np.testing.assert_allclose(train.predict(joblib.load(memory),changed),expected)

    def test_native_unseen_categories(self):
        try:
            from catboost import CatBoostRegressor
        except ImportError:
            self.skipTest("CatBoost не установлен")
        m=fit_one("cat_native",self.tr,CatBoostRegressor,True)
        x=self.fu.copy()
        x[CATS]=None
        self.assertTrue(np.isfinite(infer("cat_native",m,x)).all())
        self.assertEqual(len(m.get_cat_feature_indices()),len(CATS))


if __name__=="__main__":
    unittest.main()

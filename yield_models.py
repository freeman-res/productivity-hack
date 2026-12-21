"""Дополнительные модели. Все методы predict принимают исходный DataFrame."""
from dataclasses import dataclass
import numpy as np
import pandas as pd
from scipy.optimize import minimize_scalar, minimize
from sklearn.ensemble import ExtraTreesRegressor, HistGradientBoostingRegressor
from sklearn.pipeline import make_pipeline
from sklearn.impute import SimpleImputer
from sklearn.preprocessing import StandardScaler

from ml_data import FEATURES, CATS, TARGET, require
from train import SEED, BASE, fit, predict, pipeline, model_matrix

STACK = "temporal_stack"
KEY = "oktmo_stable"
INPUTS = [*FEATURES, KEY]


def history(x):
    # Даже единственный урожай двух- или трёхлетней давности полезен.
    return x[["yield_lag1", "yield_lag2", "yield_lag3"]].mean(axis=1)


class ResidualBoost:
    """Обучение на отклонениях от среднего за доступные прошлые годы."""
    def __init__(self, quick):
        self.quick = quick

    def fit(self, x, y):
        anchor = history(x)
        use = anchor.notna()
        require(use.any(), "Нет прошлых сезонов для residual")
        self.regional = y.groupby(x.region_name).median().to_dict()
        self.default = float(y.median())
        self.model = make_pipeline(
            pipeline("hist", {}, self.quick)[0],
            HistGradientBoostingRegressor(
                loss="absolute_error", max_leaf_nodes=15, min_samples_leaf=30,
                max_iter=5 if self.quick else 170, learning_rate=.055,
                l2_regularization=3., early_stopping=False, random_state=SEED))
        self.model.fit(model_matrix(x.loc[use]), (y - anchor)[use])
        return self

    def predict(self, x):
        anchor = history(x)
        use = anchor.notna()
        out = x.region_name.map(self.regional).fillna(self.default).to_numpy(copy=True, dtype=float)
        if use.any():
            out[use.to_numpy()] = anchor[use].to_numpy() + self.model.predict(model_matrix(x.loc[use]))
        return out


class DistrictEffects:
    """Линейная смешанная модель с одним случайным интерсептом на ОКТМО.

    V/sigma² = I + r ZZ'. Профилируем гауссово правдоподобие по r >= 0.
    Для группы из n строк обратная матрица I - r/(1+nr) 11'.
    Признаки истории урожая исключены, постоянный эффект района берётся из остатков.
    """
    cols = ["year", "geo_lat", "geo_lon", "prior5_temp_c", "prior5_rain_mm",
            "prior5_hot_days", "prior5_dry_days", "ref_ph_water", "ref_humus",
            "prev_mineral_kg_ha"]

    def matrix(self, x):
        return np.column_stack((np.ones(len(x)), self.prep.transform(x[self.cols])))

    def fit(self, x, y):
        self.prep = make_pipeline(SimpleImputer(strategy="median", keep_empty_features=True),
                                  StandardScaler()).fit(x[self.cols])
        design = self.matrix(x)
        block = np.column_stack([design, y])
        ids, levels = pd.factorize(x[KEY])
        require((ids >= 0).all(), "Пустой ОКТМО")
        counts = np.bincount(ids).astype(float)
        totals = np.zeros((len(levels), block.shape[1]))
        np.add.at(totals, ids, block)
        gram = block.T @ block

        def profile(r):
            shrink = r / (1. + r * counts)
            weighted = gram - totals.T @ (totals * shrink[:, None])
            beta = np.linalg.lstsq(weighted[:-1, :-1], weighted[:-1, -1], rcond=1e-10)[0]
            sse = max(weighted[-1,-1] - beta @ weighted[:-1,-1], 1e-10)
            deviance = len(x)*np.log(sse/len(x)) + np.log1p(r*counts).sum()
            return deviance, beta, shrink

        opt = minimize_scalar(lambda a: profile(np.expm1(a))[0], bounds=(0, 14), method="bounded")
        require(opt.success, "Не найдена дисперсия эффектов районов")
        self.ratio = float(np.expm1(opt.x)) if opt.fun < profile(0)[0] else 0.
        _, self.beta, shrink = profile(self.ratio)
        effects = shrink * (totals[:, -1] - totals[:, :-1] @ self.beta)
        self.effects = dict(zip(levels, effects))
        return self

    def predict(self, x):
        return self.matrix(x) @ self.beta + x[KEY].map(self.effects).fillna(0.).to_numpy()


def fit_one(name, frame, cat_cls, quick):
    if name == BASE:
        return fit(BASE, frame, {}, quick)
    x, y = frame[INPUTS], frame[TARGET]
    if name == "district":
        return DistrictEffects().fit(x, y)
    if name == "residual":
        return ResidualBoost(quick).fit(x, y)
    if name == "extra_trees":
        model = make_pipeline(pipeline("forest", {}, quick)[0], ExtraTreesRegressor(
            n_estimators=6 if quick else 160, max_depth=18, min_samples_leaf=4,
            max_features=.55, n_jobs=4, random_state=SEED))
    elif name == "cat_native":
        model = cat_cls(loss_function="MAE", cat_features=CATS, depth=6,
                        iterations=8 if quick else 320, learning_rate=.06,
                        random_seed=SEED, thread_count=4, allow_writing_files=False, verbose=False)
    else:
        raise KeyError(name)
    return model.fit(model_matrix(x), y)


def infer(name, model, frame):
    if name == BASE:
        return predict({BASE:model}, frame)
    raw = model.predict(frame if name in ("district","residual") else model_matrix(frame))
    require(np.isfinite(raw).all(), f"Нечисловой прогноз {name}")
    return np.maximum(raw, 0.)


@dataclass
class YieldEnsemble:
    input_columns = INPUTS
    models: dict
    weights: dict

    def predict(self, frame):
        require(set(self.weights)==set(self.models), "Несовпадение компонентов ансамбля")
        return sum(w * infer(name, self.models[name], frame) for name,w in self.weights.items())


def learn_weights(predictions, target):
    """Выпуклая смесь прогнозов. Гладкое приближение MAE, небольшой штраф на концентрацию."""
    a = predictions.to_numpy(float)
    y = np.asarray(target, float)
    n = a.shape[1]
    require(np.isfinite(a).all() and np.isfinite(y).all(), "Пропуски в данных стекинга")
    scale = max(float(np.median(np.abs(y))), 1e-6)
    def loss(w):
        return np.hypot((a @ w - y)/scale, .0001).mean() + .001*(w @ w)
    result = minimize(loss, np.ones(n)/n, method="SLSQP", bounds=[(0.,1.)]*n,
                      constraints={"type":"eq", "fun":lambda w:w.sum()-1.},
                      options={"ftol":1e-10, "maxiter":500})
    require(result.success, f"Ошибка подбора весов: {result.message}")
    w = np.clip(result.x, 0., 1.)
    w[w < 1e-7] = 0.
    require(w.sum()>0, "Пустой ансамбль")
    return dict(zip(predictions.columns,(w/w.sum()).tolist()))

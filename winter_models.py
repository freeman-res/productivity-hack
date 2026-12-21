"""Фиксированное сравнение перед сезоном. Площадь нужна только при оценке."""
import numpy as np
import pandas as pd
from sklearn.linear_model import Ridge
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from ml_data import ID, TARGET, TULA, require
from winter_features import WINTER

BASE = "history3"
RESERVE = "lag2_history"
DIRECT = "direct_winter"
DELTA = "delta_winter"
MODELS = [BASE, DIRECT, DELTA]
OUTPUTS = [*MODELS, RESERVE, "direct_no_weather", "delta_no_weather"]
FOLDS = [(2016,2017), (2018,2019), (2020,2021), (2022,2023)]
ALPHA = 400.
MIN_WINS = 6


def medians(q):
    require(len(q)>0 and q[TARGET].notna().all(), "Нет истории для медиан")
    return q.groupby("region_name")[TARGET].median().to_dict(), float(q[TARGET].median())


def fit(train, first_year):
    require(train.year.max()==first_year-1, "Неверная граница обучения")
    # Не подставляем медиану с участием собственной цели при обучении на остатках.
    use = train.dropna(subset=["anchor", *WINTER])
    require(len(use)>0, "Нет строк с полной погодой и историей")
    result = dict(through=first_year-1, fallback=medians(train),
                  reserve_medians=medians(train[train.year<=first_year-2]), n_fit=len(use))
    for name, columns in [(DIRECT, ["anchor", *WINTER]), (DELTA, WINTER),
                          ("direct_no_weather", ["anchor"])]:
        target = use[TARGET]-use.anchor if name==DELTA else use[TARGET]
        result[name] = make_pipeline(StandardScaler(), Ridge(alpha=ALPHA)).fit(use[columns], target)
    result["delta_no_weather"] = float((use[TARGET]-use.anchor).mean())
    return result


def fill(x, key, values):
    regional, global_value = values
    return x[key].fillna(x.region_name.map(regional)).fillna(global_value)


def predict(bundle, x, delayed=False):
    require(x.year.min()>bundle["through"], "Прогноз пересекается с обучением")
    keep = ID+["anchor_n","reserve_n","distance_km","provider","station","march_years",*WINTER]
    out = x[keep].copy()
    out[RESERVE] = fill(x, "reserve", bundle["reserve_medians"])
    if delayed:
        # Этому пути не нужны ни T−1, ни параметры регрессий, обученных по T−1.
        out = out.drop(columns="anchor_n")
        out["model"] = RESERVE
        out["predicted_t_ha"] = out[RESERVE]
        return out
    out[BASE] = fill(x, "anchor", bundle["fallback"])
    ok = x[["anchor", *WINTER]].notna().all(axis=1)
    out["can_apply_ml"] = ok
    for name in [DIRECT, DELTA, "direct_no_weather", "delta_no_weather"]:
        out[name] = out[BASE]
        if not ok.any():
            continue
        if name=="delta_no_weather":
            y = x.loc[ok,"anchor"].to_numpy()+bundle[name]
        else:
            cols = list(bundle[name].feature_names_in_)
            y = bundle[name].predict(x.loc[ok,cols])
            if name==DELTA:
                y += x.loc[ok,"anchor"].to_numpy()
        out.loc[ok,name] = np.maximum(0.,y)
    require(np.isfinite(out[OUTPUTS].to_numpy()).all(), "Пропуски в прогнозах")
    if "selected" in bundle:
        winner = bundle["selected"]
        out["model"] = np.where(ok, winner, BASE)
        out["predicted_t_ha"] = out[winner]
    return out


def evaluate_block(data, lo, hi):
    train = data[data.year<lo]
    q = data[data.year.between(lo,hi)]
    require(set(q.year.unique())==set(range(lo,hi+1)), "Неполный блок оценки")
    out = predict(fit(train,lo), q)
    out[TARGET] = q[TARGET]
    out["sown_ha"] = q.sown_ha
    out["trained_through"] = lo-1
    out["reserve_medians_through"] = lo-2
    return out


def select(cv):
    t = cv[cv.region_name.eq(TULA)]
    require(set(t.year.unique())==set(range(2016,2024)), "Нужны восемь сезонов Тульской области")
    annual = t[OUTPUTS].sub(t[TARGET],axis=0).abs().groupby(t.year).mean()
    require(np.isfinite(annual.to_numpy()).all(), "Ошибка в ежегодной MAE")
    ref = annual[BASE]
    table = pd.DataFrame(dict(mean_year_mae=annual.mean(), max_year_mae=annual.max(),
        wins=annual.lt(ref,axis=0).sum(), win_rate=annual.lt(ref,axis=0).mean()))

    def choose(a):
        options = [BASE]
        for name in [DIRECT, DELTA]:
            if (a[name].mean()<a[BASE].mean()
                    and (a[name]<a[BASE]).sum()*8 >= MIN_WINS*len(a)
                    and a[name].max()<=a[BASE].max()):
                options.append(name)
        return min(options, key=lambda n: a[n].mean())

    winner = choose(annual)
    table["eligible"] = ((table.wins>=MIN_WINS) & (table.max_year_mae<=ref.max())
                         & (table.mean_year_mae<ref.mean()) & table.index.isin([DIRECT,DELTA]))
    table.loc[BASE,"eligible"] = True
    table["selected"] = table.index==winner
    table["role"] = ["candidate" if n in MODELS else "diagnostic" for n in table.index]
    loyo = pd.DataFrame([dict(excluded_year=int(y), selected=choose(annual.drop(y)),
                             raw_leader=annual.drop(y)[MODELS].mean().idxmin())
                        for y in annual.index])
    table["loyo_selected"] = [int(loyo.selected.eq(n).sum()) for n in table.index]
    return winner, table.rename_axis("model").reset_index(), annual.reset_index(), loyo


def measures(q, name):
    actual = q[TARGET].to_numpy(dtype=float)
    err = np.abs(q[name].to_numpy(dtype=float)-actual)
    a = q.sown_ha.to_numpy(dtype=float)
    mask = np.isfinite(a) & (a>0)
    metrics = dict(model=name, n=len(q), MAE=err.mean(), WAPE_pct=100*err.sum()/actual.sum(),
        n_area=int(mask.sum()), area_coverage_pct=100*mask.mean(),
        MAE_same_rows=np.nan, area_MAE=np.nan, area_WAPE_pct=np.nan)
    if mask.any():
        metrics.update(MAE_same_rows=err[mask].mean(),
            area_MAE=np.average(err[mask], weights=a[mask]),
            area_WAPE_pct=100*np.dot(a[mask],err[mask])/np.dot(a[mask],actual[mask]))
    return metrics


def metrics(stage, pred, winner):
    results = []
    for area, q in [("Russia",pred),("Tula",pred[pred.region_name.eq(TULA)])]:
        for yr, sub in [("both", q), *q.groupby("year")]:
            for name in OUTPUTS:
                results.append(dict(stage=stage, area=area, year=yr,
                    selected=name==winner, **measures(sub, name)))
    return pd.DataFrame(results)

"""Диагностика по Туле. Основные выборки, модели и прогнозы не перезаписываются.

python regional_cv.py                      # все хозяйства, обе культуры
python regional_cv.py --group each         # ещё и отдельные категории
python regional_cv.py --scores-only        # только сохранённые прогнозы

В analysis/regional_cv_<время> записываются scores.csv и weights.csv.
Сравнивайте строки за одинаковый период. tula_mae и russia_mae дают каждому
году одинаковый вес. Для weighted_mae в каждом году веса Тульской области,
остального ЦФО и остальных регионов равны 50%, 30% и 20% соответственно.
Это сценарий для проверки чувствительности к выбору региона.
Базовые модели проходят проверку с 2016 года. Для ансамблей 2016–2017 годы
нужны для первых весов, поэтому сравнение с history3 начинается с 2018 года.
Второй год каждого блока использует фактическую историю предыдущего сезона.
Признаки relative, weather и fert проверяются по отдельности. combined включает
все три группы. no_year исключает только год. Число после ridge означает alpha.
ГТК рассчитан по формуле https://method.meteorf.ru/publ/tr/tr398/08.pdf
в фиксированном интервале апрель–август. Осадки августа–сентября считаются
отдельно. Даты публикации данных об урожае и удобрениях не проверены.
"""
import argparse
import json
from datetime import datetime

import train
import numpy as np
import pandas as pd
import pyarrow.parquet as pq
from scipy.optimize import minimize
from sklearn.linear_model import Ridge
from threadpoolctl import threadpool_limits

import prepare_dataset as prep
from check_training import aligned, same
from ml_data import CROPS, FARMS, ROOT, FEATURES, TARGET, TULA, ID, require
from train_more import load_parts, FOLDS

CENTRE = {s+" область" for s in (
    "Белгородская Брянская Владимирская Воронежская Ивановская Калужская "
    "Костромская Курская Липецкая Московская Орловская Рязанская Смоленская "
    "Тамбовская Тверская Тульская Ярославская").split()} | {"Москва", "г. Москва"}
BLOCKS = [*FOLDS, (2022, 2023)]
SITE = ["wx_source", "site", "year"]
FERT = ["mineral_kg_ha", "organic_t_ha"]


def weather_sites():
    """ГТК за апрель–август для дней со средней T > 10 °C и осадки августа–сентября."""
    cache = pd.read_parquet(prep.CACHE/"weather_seasons.parquet")
    sums, september = [], []
    cols = ["date", "city", "station_id", "temperature", "precipitation", "lat", "lon"]
    for batch in pq.ParquetFile(prep.WEATHER).iter_batches(300000, columns=cols):
        x = batch.to_pandas(date_as_object=False)
        date = x.date.dt
        x = x[date.month.between(4, 9) & date.year.between(2002, 2025)
              & x.lat.notna() & x.lon.notna()].copy()
        if x.empty:
            continue
        x["wx_source"] = np.where(x.city.notna(), "city_434", "RusWeather-GF")
        x["site"] = x.city.fillna(x.station_id)
        x["year"] = x.date.dt.year
        sep = x.date.dt.month.eq(9)
        september.append(x.loc[sep, SITE+["date", "precipitation"]])
        hot = x[~sep & x.temperature.gt(10)]
        sums.append(hot.groupby(SITE)[["temperature", "precipitation"]].sum())
    # Только полные сезоны, прошедшие проверку в исходном кэше.
    h = pd.concat(sums).groupby(level=[0, 1, 2]).sum()
    htc = (10*h.precipitation/h.temperature).rename("htc")
    s = pd.concat(september, ignore_index=True)
    s["ok"] = s.precipitation.between(0, 1000)
    m = s.groupby(SITE).agg(n=("date", "size"), valid=("ok", "sum"),
                            days=("date", "nunique"), rain=("precipitation", "sum"))
    valid = m.n.eq(30) & m.valid.eq(30) & m.days.eq(30)
    out = cache.join(htc, on=SITE).join(m.loc[valid, "rain"], on=SITE)
    out["aug_sep_mm"] = out.pop("rain") + out.rain_mm_08
    return out


def regional_rates():
    """Только нормы на гектар всей посевной площади. Пропуски не считаем нулями."""
    folder = prep.D/"05_fertilizers"
    a = pd.read_parquet(folder/"regional_fertilizers_2000_2021.parquet")
    a = a[a.object_level.eq("регион")].copy()
    a["kind"] = a.indicator_code.map({"13240100": FERT[0], "13240200": FERT[1]})
    a["value"] = pd.to_numeric(a.indicator_value, errors="coerce")
    a = a.rename(columns={"object_name": "region_name"})
    b = pd.read_parquet(folder/"fertilizer_use.parquet")
    b = b[b.sheet.isin(["11", "12"]) & b.column.eq("A")
          & b.source.str.fullmatch(r"9-Sh_20\d\d\.xlsx")].copy()
    b["year"] = b.source.str[5:9]
    b["kind"] = b.sheet.map({"11": FERT[0], "12": FERT[1]})
    b = b.rename(columns={"label": "region_name"})
    keys = ["year", "region_name", "kind", "value"]
    f = pd.concat([a[keys], b[keys]], ignore_index=True)
    f.year = f.year.astype(int)
    # В ранних таблицах встречаются отрицательные служебные коды.
    f = f.pivot(index=["region_name", "year"], columns="kind", values="value")
    for k, limit in zip(FERT, [1000, 150]):
        f[k] = f[k].where(f[k].between(0, limit))
    return f


def lagged(frame, source, key, lag):
    """Точное совпадение календарного года даже при разрывах рядов."""
    index = pd.MultiIndex.from_arrays([frame[key], frame.year-lag], names=[key, "year"])
    result = source.reindex(index)
    result.index = frame.index
    return result


def enrich(frame):
    x = frame.reset_index(drop=True).copy()
    previous = x[["yield_lag3", "yield_lag2", "yield_lag1"]].to_numpy(dtype=float)
    # Наклон прямой по двум или трём фактическим точкам с календарным шагом.
    time = np.where(np.isfinite(previous), [-3., -2., -1.], 0.)
    mean_time = time.sum(axis=1)/np.maximum(x.yield_prior3_n.to_numpy(), 1)
    centered = np.where(np.isfinite(previous), time-mean_time[:, None], 0.)
    ss = (centered**2).sum(axis=1)
    x["yield_slope3"] = np.nansum(centered*previous, axis=1)/np.where(ss>0, ss, np.nan)
    x["yield_ratio"] = x.yield_lag1/x.yield_prior3_mean.where(x.yield_prior3_mean>0)
    x["yield_diff"] = x.yield_lag1-x.yield_prior3_mean
    blocks = {"relative": ["yield_slope3", "yield_ratio", "yield_diff"], "weather": [], "fert": []}

    z = pd.read_parquet(prep.OUT/"municipal_geography.parquet")
    geo = prep.resolve(x[["oktmo", "oktmo_stable"]], z)
    same(x.geo_lat, geo.geo_lat, "Изменились координаты")
    same(x.geo_lon, geo.geo_lon, "Изменились координаты")
    x["geo_code"] = geo.geo_code
    sites = weather_sites()
    w = prep.match_weather(sites, z, range(2002, 2027)).set_index(["geo_code", "year"])
    fields = ["temp_c", "rain_mm", "htc", "aug_sep_mm"]
    w = w[["observed_"+k for k in fields]].set_axis(fields, axis=1)
    for lag in (1, 2):
        obs = lagged(x, w, "geo_code", lag).add_prefix(f"wx{lag}_")
        x[obs.columns] = obs
        blocks["weather"].extend(obs.columns)
    for k in ("rain_mm", "temp_c"):
        x["delta_"+k] = x["wx1_"+k]-x["prior5_"+k]
        blocks["weather"].append("delta_"+k)

    municipal = prep.fertilizers().set_index(["oktmo_stable", "year"])[FERT]
    region = regional_rates()
    for lag in (1, 2, 3):
        local = lagged(x, municipal, "oktmo_stable", lag)
        broader = lagged(x, region, "region_name", lag)
        if lag == 1:
            same(local[FERT[0]], x.prev_mineral_kg_ha, "Изменились минеральные удобрения")
        for k in FERT:
            name = f"lag{lag}_{k}"
            x[name] = local[k].fillna(broader[k])
            x[name+"_regional"] = (local[k].isna() & broader[k].notna()).astype(float)
            blocks["fert"].extend([name, name+"_regional"])
    cols = sum(blocks.values(), [])
    require(not np.isinf(x[cols].to_numpy()).any(), "Бесконечное значение признака")
    return x, blocks


def area_weights(t):
    """Половина веса у Тулы, 30% у остального ЦФО, 20% у остальных регионов."""
    zones = np.select([t.region_name.eq(TULA), t.region_name.isin(CENTRE)], [0, 1], 2)
    count = t.groupby(["year", zones]).year.transform("size")
    weights = np.array([.50, .30, .20])[zones]/count.to_numpy()/t.year.nunique()
    require(np.isclose(weights.sum(), 1), "В одном из годов пропущена целая зона")
    return weights


def local_stack(past, names):
    p = past[names].to_numpy()
    y = past[TARGET].to_numpy()
    row_weights = area_weights(past)
    scale = max(float(np.median(y)), 1e-6)

    def loss(w):
        return row_weights @ np.hypot((p@w-y)/scale, .0001) + .001*(w@w)

    fit = minimize(loss, np.full(len(names), 1/len(names)), method="SLSQP",
                   bounds=[(0., 1.)]*len(names), options={"ftol": 1e-10, "maxiter": 300},
                   constraints={"type": "eq", "fun": lambda w: w.sum()-1})
    require(fit.success and np.isclose(fit.x.sum(), 1), "Ошибка оптимизации весов")
    return fit.x


def saved_predictions(folder, data):
    spec = json.loads((folder/"selection.json").read_text(encoding="utf-8"))
    names = list(spec["stack_weights"])
    # Воспроизводим double без округления при чтении, иначе оптимизатор
    # с численной производной может выбрать немного другие веса.
    p = pd.concat([pd.read_csv(folder/file, float_precision="round_trip",
                               dtype={"oktmo": str, "oktmo_stable": str})
                   for file in ("oof.csv", "validation_predictions.csv")], ignore_index=True)
    aligned(data[data.year.between(2016, 2023)], p)
    require(np.isfinite(p[names].to_numpy()).all(), "Неполные прогнозы")
    for lo, hi in FOLDS:
        require(p.loc[p.year.between(lo, hi), "trained_through"].eq(lo-1).all(),
                "Неверные годы обучения")
    # Готовые веса temporal_stack учились по 2021 год. Для более ранних
    # периодов оба ансамбля калибруем заново исключительно по предыдущим блокам.
    from yield_models import learn_weights
    records = []
    for lo, hi in BLOCKS[1:]:
        past = p[p.year < lo]
        mask = p.year.between(lo, hi)
        national = learn_weights(past[names], past[TARGET])
        for label, w in [("stack_ru", np.array([national[n] for n in names])),
                         ("stack_local", local_stack(past, names))]:
            p.loc[mask, label] = p.loc[mask, names].to_numpy() @ w
            records.append(dict(model=label, start=lo, end=hi, **dict(zip(names, w))))
    same(p.loc[p.year.ge(2022), "stack_ru"], p.loc[p.year.ge(2022), "temporal_stack"],
         "Не воспроизвёлся исходный ансамбль")
    return p[ID+[TARGET, *names, "stack_ru", "stack_local"]], names, records


def feature_sets(blocks):
    return {"base": FEATURES, "no_year": [k for k in FEATURES if k != "year"],
            **{k: FEATURES+v for k, v in blocks.items()},
            "combined": FEATURES+sum(blocks.values(), [])}


def feature_transform(columns):
    transform = train.pipeline("ridge", {}, False)[0]
    key, numeric, _ = transform.transformers[0]
    transform.transformers[0] = (key, numeric, [c for c in columns if c not in train.CATS])
    return transform


def feature_models():
    from lightgbm import LGBMRegressor
    return {"ridge40": Ridge(alpha=40), "ridge400": Ridge(alpha=400),
            "lgb": LGBMRegressor(n_estimators=100, learning_rate=.06, num_leaves=15,
                                 n_jobs=4, random_state=42, verbosity=-1)}


def compare_features(q, blocks):
    """Все алгоритмы обучаются по РФ. Меняем по одной группе факторов."""
    options = feature_sets(blocks)
    out = []
    for lo, hi in BLOCKS:
        tr = q[q.year < lo]
        valid = q[q.year.between(lo, hi)]
        require(tr.year.max() == lo-1, "Ошибка временного разбиения")
        preds = {}
        for label, columns in options.items():
            transform = feature_transform(columns)
            a = transform.fit_transform(train.model_matrix(tr, columns))
            b = transform.transform(train.model_matrix(valid, columns))
            for name, model in feature_models().items():
                model.fit(a, tr[TARGET])
                estimate = model.booster_.predict(b, num_threads=4) if name=="lgb" else model.predict(b)
                preds[name+"_"+label] = np.maximum(0, estimate)
        out.append(pd.DataFrame(preds))
    return pd.concat(out, ignore_index=True)


def report(p, columns, start):
    sub = p[p.year.between(start, 2023)]
    err = sub[columns].sub(sub[TARGET], axis=0).abs()
    require(np.isfinite(err.to_numpy()).all(), "Не все прогнозы рассчитаны")
    local = sub.region_name.eq(TULA)
    tula = err[local].groupby(sub.year).mean()
    return pd.DataFrame(dict(period=f"{start}-2023", n_tula=local.sum(),
        tula_mae=tula.mean(), russia_mae=err.groupby(sub.year).mean().mean(),
        weighted_mae=area_weights(sub) @ err.to_numpy(),
        years_better_than_history=tula.lt(tula.history3, axis=0).sum(axis=0),
        **{f"tula_{y}": tula.loc[y] for y in tula.index})).rename_axis("model").reset_index()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--group", choices=[*FARMS, "each"], default="all")
    parser.add_argument("--scores-only", action="store_true")
    args = parser.parse_args()
    groups = list(FARMS) if args.group == "each" else [args.group]
    parts, hashes = load_parts()
    pairs = [(g, c) for g in groups for c in CROPS]
    root = next((p.parent for p in sorted((ROOT/"runs_more").glob("*/run.json"), reverse=True)
                 if json.loads(p.read_text(encoding="utf-8"))["inputs"] == hashes
                 and all((p.parent/f"{g}_{c}"/"forecast_2026.csv").exists() for g,c in pairs)), None)
    require(root is not None, "Нужен завершённый train_more.cmd на тех же выборках")
    data = pd.concat(parts, ignore_index=True)
    if not args.scores_only:
        print("Подготовка признаков в памяти", flush=True)
        data, blocks = enrich(data)
    results, weights = [], []
    for g,c in pairs:
        q = data[(data.group==g) & (data.kultur==CROPS[c]) & data.year.le(2023)]
        p, names, records = saved_predictions(root/f"{g}_{c}", q)
        weights.extend(dict(group=g, crop=c, **r) for r in records)
        if not args.scores_only:
            more = compare_features(q, blocks)
            p = pd.concat([p, more], axis=1)
            names.extend(more.columns)
        table = pd.concat([report(p, names, 2016),
                           report(p, ["history3", "stack_ru", "stack_local"], 2018)])
        results.append(table.assign(group=g, crop=c, source=root.name))
        print(g, c, table.sort_values("weighted_mae").groupby("period").head(3).iloc[:,:6]
              .round(4).to_string(index=False), flush=True)
    dest = ROOT/"analysis"/("regional_cv_"+datetime.now().strftime("%Y%m%d_%H%M%S_%f"))
    dest.mkdir(parents=True)
    train.csv(pd.concat(results, ignore_index=True), dest/"scores.csv")
    train.csv(pd.DataFrame(weights), dest/"weights.csv")
    print(dest)


if __name__ == "__main__":
    with threadpool_limits(limits=4):
        main()

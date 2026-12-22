"""Reproducible Tula-only supplemental experiment, always separate from Series IV."""

import json, csv, math
from pathlib import Path
import numpy as np
import pandas as pd
from sklearn.linear_model import Ridge
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from winter_features import aggregate_weather, WINTER

ROOT = Path(__file__).resolve().parents[1]
SNAP = ROOT / "backend/snapshot"
ERA = ROOT / "analysis/era5"
SPEI = ["spei1", "spei3", "spei6", "spei12"]


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def station_years(places):
    stations = read(ERA / "stations.json")
    tables = {}
    for s in stations:
        path = ERA / (s["code"] + ".csv")
        with path.open(encoding="utf-8-sig") as f:
            grid = next(csv.DictReader(f))
        w = pd.read_csv(path, skiprows=3, parse_dates=["time"])
        w.columns = ["date", "temperature", "precipitation"]
        if (
            not w.date.equals(pd.Series(pd.date_range("2010-09-01", "2026-03-31")))
            or w.isna().any().any()
        ):
            raise ValueError(f"Неполные данные {path}")
        w = w[~w.date.dt.month.between(4, 8)].copy()
        w["year"] = w.date.dt.year + w.date.dt.month.ge(9)
        w["station"] = s["code"]
        w["lat"], w["lon"], w["provider"] = s["lat"], s["lon"], "ERA5"
        s["cell"] = [float(grid["latitude"]), float(grid["longitude"])]
        tables[s["code"]] = aggregate_weather(w).set_index("year")
    results = {}
    for p in places:

        def distance(s):
            lat, lon, a, b = map(math.radians, [p["lat"], p["lon"], s["lat"], s["lon"]])
            return 12742 * math.asin(
                math.sqrt(
                    math.sin((lat - a) / 2) ** 2
                    + math.cos(lat) * math.cos(a) * math.sin((lon - b) / 2) ** 2
                )
            )

        s = min(stations, key=distance)
        if distance(s) > 100:
            raise ValueError("Точка вне радиуса")
        years = tables[s["code"]].loc[2016:2026, WINTER + ["march_years"]]
        if len(years) != 11 or years.isna().any().any():
            raise ValueError("Нет полных сезонов")
        results[p["id"]] = dict(
            name=s["name"],
            code=s["code"],
            cell=s["cell"],
            km=distance(s),
            years={
                str(y): {k: float(v) for k, v in row.items()}
                for y, row in years.iterrows()
            },
        )
    return results


def fit(frame, columns):
    return make_pipeline(StandardScaler(), Ridge(alpha=400.0)).fit(
        frame[columns], frame.yield_t_ha - frame.history3
    )


def mae(q, name):
    return float((q[name] - q.yield_t_ha).abs().mean())


def test_era(q):
    train = q[q.year <= 2023]
    test = q[q.year.between(2024, 2025)].copy()
    model = fit(train, WINTER)
    test["reference"] = np.maximum(0, test.history3 + model.predict(test[WINTER]))
    test["bias"] = np.maximum(
        0, test.history3 + (train.yield_t_ha - train.history3).mean()
    )
    return {
        period: dict(
            n=len(t),
            **{
                k: mae(t, k)
                for k in [
                    "history3",
                    "delta_no_weather",
                    "delta_winter",
                    "bias",
                    "reference",
                ]
            },
        )
        for period, t in [
            ("both", test),
            ("2024", test[test.year == 2024]),
            ("2025", test[test.year == 2025]),
        ]
    }


def test_spei(q):
    blocks = []
    for y in range(2020, 2024):
        train = q[q.year < y]
        t = q[q.year == y].copy()
        for name, cols in [("weather", WINTER), ("extended", WINTER + SPEI)]:
            model = fit(train, cols)
            t[name] = np.maximum(0, t.history3 + model.predict(t[cols]))
        blocks.append(t)
    t = pd.concat(blocks)
    return dict(
        n=len(t), **{key: mae(t, key) for key in ["history3", "weather", "extended"]}
    )


def explain(model, anchor, weather):
    x = pd.DataFrame([weather], columns=WINTER)
    z = model[0].transform(x)[0]
    terms = dict(
        history3=anchor,
        intercept=float(model[1].intercept_),
        **{k: float(v) for k, v in zip(WINTER, z * model[1].coef_)},
    )
    raw = sum(terms.values())
    if raw < 0:
        terms["clamp"] = -raw
    prediction = max(0.0, anchor + float(model.predict(x)[0]))
    if not math.isclose(sum(terms.values()), prediction, abs_tol=1e-10):
        raise ArithmeticError("Неверная сумма")
    return dict(terms=terms, prediction=prediction)


def main():
    public = ROOT / "frontend/public/data"
    points = station_years(read(public / "places.json"))
    archive = read(SNAP / "spei_march.json")["march"]
    result = dict(
        run_id=read(public / "manifest.json")["run_id"], points=points, tasks={}
    )
    forecasts = read(public / "forecast.json")
    for folder in sorted(SNAP.glob("*_*")):
        if not folder.is_dir():
            continue
        group, crop = folder.name.split("_")
        q = pd.concat(
            [
                pd.read_csv(
                    folder / (k + "_predictions.csv"),
                    dtype={"oktmo_stable": str, "station": str},
                )
                for k in ["cv", "test"]
            ],
            ignore_index=True,
        )
        if (
            q.duplicated(["oktmo_stable", "year"]).any()
            or (q.trained_through >= q.year).any()
        ):
            raise ValueError("Ошибка исторического разбиения")
        history = {}
        for _, r in q.iterrows():
            code = r.oktmo_stable
            year = str(r.year)
            history.setdefault(code, {})[year] = {
                k: None if pd.isna(r[k]) else r[k]
                for k in ["provider", "station", "distance_km", "march_years", *WINTER]
            }
        for k in WINTER:
            q[k] = [
                points[c]["years"][str(y)][k] for c, y in zip(q.oktmo_stable, q.year)
            ]
        for k in SPEI:
            q[k] = [
                archive[c].get(str(y), {}).get(k[4:])
                for c, y in zip(q.oktmo_stable, q.year)
            ]
        model = fit(q, WINTER)
        future = {
            f["id"]: explain(model, f["history"], points[f["id"]]["years"]["2026"])
            for f in forecasts
            if f["category"] == group and f["crop"] == crop
        }
        metrics = test_era(q)
        spei = test_spei(q)
        result["tasks"][folder.name] = dict(
            metrics=metrics, spei=spei, forecast=future, archive=history
        )
        print(folder.name, metrics["both"], spei)
    if len(result["tasks"]) != 6:
        raise ValueError("Неполный комплект")
    report = []
    for key, task in result["tasks"].items():
        group, crop = key.split("_")
        m = task["metrics"]["both"]
        d = task["spei"]
        report.append(
            dict(
                category=group,
                crop=crop,
                n_2024_25=m["n"],
                history3=m["history3"],
                series4_no_weather=m["delta_no_weather"],
                series4_weather=m["delta_winter"],
                local_no_weather=m["bias"],
                local_era5=m["reference"],
                effect_era5=m["reference"] - m["bias"],
                n_2020_23=d["n"],
                history3_2020_23=d["history3"],
                era5_2020_23=d["weather"],
                era5_spei_2020_23=d["extended"],
                effect_spei=d["extended"] - d["weather"],
            )
        )
    pd.DataFrame(report).to_csv(
        ROOT / "analysis/accuracy.csv",
        index=False,
        encoding="utf-8-sig",
        float_format="%.8f",
    )
    (SNAP / "audit.json").write_text(
        json.dumps(result, ensure_ascii=False, allow_nan=False), encoding="utf-8"
    )


if __name__ == "__main__":
    main()

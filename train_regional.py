"""Подбор по Тульской области. Отдельное обучение с сохранением результатов."""
import argparse
from datetime import datetime
import tempfile
from pathlib import Path

import train
import joblib
import numpy as np
import pandas as pd
import sklearn
from sklearn.pipeline import make_pipeline
from threadpoolctl import threadpool_limits

import regional_cv as cv
from check_training import same
from ml_data import CROPS, FARMS, ROOT, ID, TARGET, TULA, FEATURES, require
from train_more import load_parts, write_json


def select_model(q, blocks):
    """q содержит сезоны только до 2023 года включительно."""
    require(q.year.max() == 2023, "Неверная граница подбора")
    q = q.sort_values("year", kind="stable").reset_index(drop=True)
    baselines = []
    for lo, hi in cv.BLOCKS:
        past = q[q.year < lo]
        held = q[q.year.between(lo, hi)]
        require(past.year.max() == lo-1, "Неверный период обучения")
        base = train.fit(train.BASE, past, {}, False)
        baselines.append(train.predict({train.BASE: base}, held))
    preds = cv.compare_features(q, blocks)
    preds.insert(0, train.BASE, np.concatenate(baselines))
    truth = q.loc[q.year.between(2016, 2023), ID+[TARGET]].reset_index(drop=True)
    table = pd.concat([truth, preds], axis=1)
    require(set(table.loc[table.region_name.eq(TULA), "year"]) == set(range(2016, 2024)),
            "По Тульской области нужны все восемь сезонов")
    scores = cv.report(table, list(preds.columns), 2016)
    scores = scores.sort_values("tula_mae", kind="stable").reset_index(drop=True)
    return scores, table


def fit_models(q, winner, blocks):
    models = {train.BASE: train.fit(train.BASE, q, {}, False)}
    cols = FEATURES
    if winner != train.BASE:
        name, variant = winner.split("_", 1)
        cols = cv.feature_sets(blocks)[variant]
        model = make_pipeline(cv.feature_transform(cols), cv.feature_models()[name])
        model.fit(train.model_matrix(q, cols), q[TARGET])
        model.input_columns = cols
        models[winner] = model
    return models, cols


def run_one(data, blocks, group, crop, folder):
    folder.mkdir()
    q = data[(data.group == group) & (data.kultur == CROPS[crop])].copy()
    past = q[q.year <= 2023]
    scores, predictions = select_model(past, blocks)
    winner = scores.model.iat[0]
    print(f"  Выбор по Тульской области за 2016–2023 годы — {winner}", flush=True)
    train.csv(scores, folder/"cv_scores.csv")
    train.csv(predictions, folder/"cv_predictions.csv")
    models, cols = fit_models(past, winner, blocks)
    meta = dict(category=group, crop=crop, selected=winner, features=cols, trained_through=2025,
                cv_tula_mae=float(scores.tula_mae.iat[0]), cv_years=[2016, 2023])
    write_json(folder/"selection.json", meta)
    test = q[q.year.between(2024, 2025)]
    saved = test[ID+[TARGET]].copy()
    rows = []
    for name, model in models.items():
        pred = train.predict({name: model}, test)
        saved[name] = pred
        rows.extend(train.scores("test", name, test, pred))
    metrics = pd.DataFrame(rows).assign(category=group, crop=crop)
    metrics["selected"] = metrics.model.eq(winner)
    train.csv(saved, folder/"test_predictions.csv")
    train.csv(metrics, folder/"metrics.csv")

    final, _ = fit_models(q[q.year <= 2025], winner, blocks)
    bundle = dict(**meta, models={winner: final[winner]}, baseline={train.BASE: final[train.BASE]})
    path = folder/"model.joblib"
    joblib.dump(bundle, path, compress=2)
    future = q[q.year == 2026]
    require(len(future) and future[TARGET].isna().all(), "Ошибка выборки для прогноза")
    inputs = folder/"forecast_inputs.parquet"
    future[list(dict.fromkeys(ID+FEATURES+cols))].to_parquet(inputs, index=False)
    restored = joblib.load(path)
    features = pd.read_parquet(inputs)
    result = features[ID+["yield_prior3_n", "prior5_seasons"]].copy()
    result["category"] = group
    result["model"] = winner
    for part, col in [("models", "predicted_t_ha"), ("baseline", "history3_t_ha")]:
        result[col] = train.predict(restored[part], features)
        same(result[col], train.predict(bundle[part], future), "Прогноз после загрузки изменился")
    train.csv(result, folder/"forecast_2026.csv")
    return metrics, result


def run(args, dest):
    print("Проверяю выборки и рассчитываю признаки прошлых сезонов", flush=True)
    parts, hashes = load_parts()
    data, blocks = cv.enrich(pd.concat(parts, ignore_index=True))
    pairs = [(g, c) for g in FARMS for c in CROPS
             if args.group in ("each", g) and args.crop in ("both", c)]
    if args.smoke:
        pairs = pairs[:1]
    dest.mkdir(parents=True)
    print("Папка запуска", dest, flush=True)
    metrics, forecasts = [], []
    for i, (g, c) in enumerate(pairs, 1):
        print(f"[{i}/{len(pairs)}] {FARMS[g]} / {CROPS[c]}", flush=True)
        m, p = run_one(data, blocks, g, c, dest/f"{g}_{c}")
        metrics.append(m)
        forecasts.append(p)
    combined = pd.concat(metrics, ignore_index=True)
    all_pred = pd.concat(forecasts, ignore_index=True)
    summary = combined[combined.year.eq("both") & combined.selected].copy()
    require(len(summary) == 2*len(pairs), "Неполная сводка")
    require(not all_pred.duplicated(["category", "kultur", "oktmo_stable"]).any(), "Повтор прогноза")
    train.csv(combined, dest/"metrics.csv")
    train.csv(summary, dest/"summary.csv")
    train.csv(all_pred[all_pred.region_name.eq(TULA)], dest/"tula_2026.csv")
    import lightgbm
    write_json(dest/"run.json", dict(arguments=vars(args), inputs=hashes, blocks=blocks,
               folds=cv.BLOCKS, criterion="mean annual MAE in Tula", seed=train.SEED,
               sklearn=sklearn.__version__, lightgbm=lightgbm.__version__,
               pandas=pd.__version__, numpy=np.__version__, completed=True))
    print(summary[summary.area.eq("Tula")].to_string(index=False), flush=True)
    print(f"Проверено прогнозов после загрузки моделей — {len(all_pred)}", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--group", choices=[*FARMS, "each"], default="each")
    parser.add_argument("--crop", choices=[*CROPS, "both"], default="both")
    parser.add_argument("--smoke", action="store_true", help="Одна задача во временной папке")
    args = parser.parse_args()
    with threadpool_limits(limits=4):
        if args.smoke:
            with tempfile.TemporaryDirectory() as tmp:
                run(args, Path(tmp)/"trial")
            print("Пробная проверка завершена. Временные файлы удалены.")
        else:
            dest = ROOT/"runs_regional"/datetime.now().strftime("%Y%m%d_%H%M%S_%f")
            run(args, dest)
            print("Готово", dest)


if __name__ == "__main__":
    main()

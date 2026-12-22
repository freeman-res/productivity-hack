"""Серия IV. Обучение и повторный прогноз из одного набора входных данных."""
import argparse
import hashlib
import json
import platform
import tempfile
from datetime import datetime
from pathlib import Path

import train
import joblib
import numpy as np
import pandas as pd
import sklearn
from threadpoolctl import threadpool_limits

import winter_features as wf
import winter_models as wm
from ml_data import ROOT, ID, TARGET, TULA, CROPS, FARMS, require
from train_more import load_parts, write_json

OUTPUT = ROOT/"runs_winter"
YEAR = 2026


def stamp():
    return datetime.now().strftime("%Y%m%d_%H%M%S_%f")


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def recipe():
    return {f.name: digest(f) for f in [Path(__file__), Path(wf.__file__), Path(wm.__file__)]}


def rebuild(folder, sites, lag2=False, missing=()):
    """По запросу скрываем последний год до построения лагов, включая частичную задержку."""
    bundle = joblib.load(folder/"model.joblib")
    requests = pd.read_parquet(folder/"requests.parquet")
    history = pd.read_parquet(folder/"history.parquet")
    require(requests.year.eq(YEAR).all() and history.year.max()<YEAR, "Ошибка года прогноза")
    hide = requests.oktmo_stable.isin(missing) | lag2
    withheld = requests.loc[hide,"oktmo_stable"]
    history = history[~(history.year.eq(YEAR-1) & history.oktmo_stable.isin(withheld))]
    x = wf.make_inputs(requests, history, sites)
    require(x.loc[hide,"lag1"].isna().all(), "В резервном режиме доступен прошлый урожай")
    if lag2 or hide.any():
        # Нормальная модель и её медианы не используются для задержанных строк.
        pieces = []
        if hide.any():
            pieces.append(wm.predict(bundle, x.loc[hide], delayed=True))
        if (~hide).any():
            pieces.append(wm.predict(bundle, x.loc[~hide]))
        out = pd.concat(pieces).sort_index()
    else:
        out = wm.predict(bundle, x)
    out["category"] = bundle["category"]
    out["lag2_mode"] = hide
    out["history_available_t1"] = x.lag1.notna()
    return out


def experiment(data, sites, group, crop, folder):
    folder.mkdir()
    q = data[data.group.eq(group) & data.kultur.eq(CROPS[crop])].reset_index(drop=True)
    observed = q[q.year<YEAR]
    future = q[q.year==YEAR].reset_index(drop=True)
    require(not future.empty and future[TARGET].isna().all(), "Некорректный год прогноза")
    past = observed[observed.year<=2023]
    cv = pd.concat([wm.evaluate_block(past, lo, hi) for lo,hi in wm.FOLDS], ignore_index=True)
    winner, scores, annual, loyo = wm.select(cv)
    print(f"  Выбор по 2016–2023 годам — {winner}", flush=True)
    write_json(folder/"selection.json", dict(selected=winner, criterion="Tula annual MAE",
               min_wins=wm.MIN_WINS, max_year_no_worse=True, alpha=wm.ALPHA,
               weather=wf.WINTER, folds=wm.FOLDS, trained_through=YEAR-1))
    for name, table in [("cv_predictions",cv), ("cv_scores",scores),
                        ("annual_mae",annual), ("leave_one_year_out",loyo)]:
        train.csv(table, folder/(name+".csv"))

    test = wm.evaluate_block(observed, 2024, 2025)
    train.csv(test, folder/"test_predictions.csv")
    metrics = pd.concat([wm.metrics("validation",cv,winner), wm.metrics("test",test,winner)],
                        ignore_index=True).assign(category=group, crop=crop)
    train.csv(metrics, folder/"metrics.csv")
    bundle = wm.fit(observed, YEAR)
    bundle.update(selected=winner, category=group, crop=crop)
    joblib.dump(bundle, folder/"model.joblib", compress=2)
    import sys
    if str(ROOT) not in sys.path:
        sys.path.insert(0,str(ROOT))
    from backend.attribution import describe
    write_json(folder/"coefficients.json",describe(bundle))
    future[wf.REQUEST].to_parquet(folder/"requests.parquet", index=False)
    observed[wf.KEY+[TARGET]].to_parquet(folder/"history.parquet", index=False)
    forecast = rebuild(folder, sites)
    direct = wm.predict(bundle, future)
    pd.testing.assert_frame_equal(forecast[direct.columns], direct, check_dtype=False)
    reserve = rebuild(folder, sites, lag2=True)
    np.testing.assert_allclose(reserve.predicted_t_ha, forecast[wm.RESERVE], atol=1e-10)
    train.csv(forecast, folder/"forecast_2026.csv")
    return metrics, forecast, scores.assign(category=group, crop=crop)


def train_run(args, dest):
    print("Проверяю исходные данные и погоду с сентября по март", flush=True)
    parts, hashes = load_parts()
    raw = pd.concat(parts,ignore_index=True)
    sites = wf.load_weather(int(raw.year.min()), YEAR)
    data = wf.make_inputs(raw,raw,sites)
    for lag in (1,2,3):
        np.testing.assert_allclose(data[f"lag{lag}"], raw[f"yield_lag{lag}"], equal_nan=True)
    data[TARGET] = raw[TARGET]
    data = data.merge(wf.load_area(), on=wf.KEY, how="left", validate="1:1")
    pairs = [(g,c) for g in FARMS for c in CROPS
             if args.group in ("each",g) and args.crop in ("both",c)]
    if args.smoke:
        pairs = pairs[:1]
    dest.mkdir(parents=True)
    sources = [wf.prep.WEATHER, wf.prep.D/"02_harvest/municipal_crop_statistics.parquet"]
    meta = dict(completed=False, year=YEAR, pairs=pairs, inputs=hashes, recipe=recipe(),
        raw_inputs={f.name:digest(f) for f in sources}, python=platform.python_version(),
        sklearn=sklearn.__version__, pandas=pd.__version__, numpy=np.__version__,
        weather=wf.WINTER, cutoff="31 March", folds=wm.FOLDS, min_wins=wm.MIN_WINS,
        smoke=args.smoke)
    write_json(dest/"run.json",meta)
    print("Папка запуска", dest, flush=True)
    covered = data.assign(complete=data[wf.WINTER].notna().all(axis=1),
                          tula=data.region_name.eq(TULA))
    coverage = covered.groupby(["year","tula"]).agg(rows=("group","size"),
        weather_complete=("complete","sum"), sites=("station","nunique"),
        max_km=("distance_km","max")).reset_index()
    train.csv(coverage,dest/"coverage.csv")
    results = []
    for i,(g,c) in enumerate(pairs,1):
        print(f"[{i}/{len(pairs)}] {FARMS[g]} / {CROPS[c]}",flush=True)
        results.append(experiment(data,sites,g,c,dest/f"{g}_{c}"))
    metrics, forecast, scores = [pd.concat(col,ignore_index=True) for col in zip(*results)]
    test = metrics[metrics.stage.eq("test") & metrics.year.eq("both")]
    summary = test[test.selected].copy()
    require(len(summary)==len(pairs)*2, "Неполный отчёт")
    keys = ["category","crop","area"]
    for name in (wm.BASE, wm.RESERVE):
        ref = test[test.model.eq(name)][keys+["MAE"]].rename(columns={"MAE":name+"_MAE"})
        summary = summary.merge(ref,on=keys,validate="1:1")
    summary["diff_vs_history3"] = summary.MAE-summary.history3_MAE
    summary["cost_lag2_vs_normal"] = summary.lag2_history_MAE-summary.MAE
    require(not forecast.duplicated(["category","kultur","oktmo_stable"]).any(),"Дубликат прогноза")
    for name, table in [("metrics",metrics), ("summary",summary), ("cv_scores",scores),
                        ("tula_2026",forecast[forecast.region_name.eq(TULA)])]:
        train.csv(table,dest/(name+".csv"))
    meta.update(completed=True, forecast_count=len(forecast))
    write_json(dest/"run.json",meta)
    shown = ["category","crop","model","n","MAE","history3_MAE","lag2_history_MAE","area_MAE","n_area"]
    print(summary.loc[summary.area.eq("Tula"),shown].round(4).to_string(index=False), flush=True)
    print("Прогнозы проверены в обычном и резервном режимах", len(forecast), flush=True)


def repeat(args):
    paths = sorted(OUTPUT.glob("*/run.json"), reverse=True)
    valid = [(p.parent, json.loads(p.read_text(encoding="utf-8"))) for p in paths
             if not args.run or args.run==p.parent.name]
    valid = [(r, m) for r,m in valid if m["completed"] and r.resolve().parent==OUTPUT.resolve()]
    require(bool(valid), "Не найден завершённый запуск Серии IV")
    folder, meta = valid[0]
    require(meta["recipe"]==recipe(), "Изменился код подготовки. Используйте версию запуска.")
    require(digest(wf.prep.WEATHER)==meta["raw_inputs"][wf.prep.WEATHER.name],
            "Изменился погодный архив. Для обновления данных нужен новый запуск.")
    sites = wf.load_weather(YEAR,YEAR)
    forecasts = []
    for g,c in meta["pairs"]:
        loc = folder/f"{g}_{c}"
        out = rebuild(loc, sites, args.lag2, args.missing or [])
        ref = pd.read_csv(loc/"forecast_2026.csv",dtype={"oktmo_stable":str})
        require(out.oktmo_stable.tolist()==ref.oktmo_stable.tolist(), "Иной состав прогноза")
        expected = np.where(out.lag2_mode,ref[wm.RESERVE],ref.predicted_t_ha)
        np.testing.assert_allclose(out.predicted_t_ha,expected,rtol=1e-9,atol=1e-9)
        forecasts.append(out)
    result = pd.concat(forecasts,ignore_index=True)
    require(not set(args.missing or [])-set(result.oktmo_stable), "Код ОКТМО отсутствует в прогнозе")
    dest = folder/"replays"/stamp()
    dest.mkdir(parents=True)
    train.csv(result, dest/"forecast_2026.csv")
    train.csv(result[result.region_name.eq(TULA)], dest/"tula_2026.csv")
    print(f"Проверено {len(result)} прогнозов, из них резервных {int(result.lag2_mode.sum())}",dest)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--group", choices=[*FARMS, "each"], default="each")
    parser.add_argument("--crop", choices=[*CROPS, "both"], default="both")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--smoke", action="store_true", help="Одна задача во временной папке")
    mode.add_argument("--predict", action="store_true", help="Повторить прогноз без переобучения")
    parser.add_argument("--run", help="Название папки уже завершённого запуска")
    delay = parser.add_mutually_exclusive_group()
    delay.add_argument("--lag2", action="store_true", help="Убрать урожай T−1 во всех районах")
    delay.add_argument("--missing", nargs="+", help="Стабильные ОКТМО районов с задержкой")
    args = parser.parse_args()
    if (args.lag2 or args.missing or args.run) and not args.predict:
        parser.error("--lag2, --missing и --run применяются только с --predict")
    if args.predict and (args.group!="each" or args.crop!="both"):
        parser.error("--predict берёт набор задач из выбранного запуска")
    with threadpool_limits(limits=4):
        if args.predict:
            repeat(args)
        elif args.smoke:
            with tempfile.TemporaryDirectory() as tmp:
                train_run(args,Path(tmp)/"trial")
            print("Проверка пройдена. Временные результаты удалены.")
        else:
            dest = OUTPUT/stamp()
            train_run(args,dest)
            print("Готово",dest)


if __name__=="__main__":
    main()

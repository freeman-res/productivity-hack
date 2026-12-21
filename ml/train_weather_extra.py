"""Сравнимый с Серией IV эксперимент на новой версии погодных признаков."""
import argparse
import json
from pathlib import Path
import tempfile

import train_winter as tw
import extra_weather as extra
import pandas as pd
from threadpoolctl import threadpool_limits

from ml_data import ROOT, TULA, CROPS, FARMS, require

DEST = ROOT / "runs_weather_extra"
CACHE = extra.OUT
TABLES = ["daily.parquet", "eligible_seasons.parquet", "sites.parquet", "inputs.parquet"]


def get_inputs(force=False):
    paths = sorted((extra.RAW / extra.GHCN).glob("RSM*.csv.gz"))
    paths += sorted((extra.RAW / extra.OPEN).glob("*.csv"))
    require(paths, "Не найдены дополнительные погодные файлы")
    parts, hashes = tw.load_parts()
    sources = [tw.wf.prep.WEATHER, tw.wf.prep.D / "02_harvest/municipal_crop_statistics.parquet",
               Path(extra.__file__), Path(__file__), Path(tw.wf.prep.__file__), *paths]
    signature = dict(parts=hashes, recipe=tw.recipe(),
                     files={p.relative_to(ROOT).as_posix(): tw.digest(p) for p in sources})
    manifest = CACHE / "manifest.json"
    previous = json.loads(manifest.read_text(encoding="utf-8")) if manifest.exists() else {}
    if force or previous.get("signature") != signature or any(
        not (CACHE / f).exists() or previous.get("tables", {}).get(f) != tw.digest(CACHE / f)
        for f in TABLES
    ):
        raw = pd.concat(parts, ignore_index=True)
        report = extra.prepare(raw, paths, int(raw.year.min()), tw.YEAR)
        previous = dict(signature=signature, coverage=report, tables={f: tw.digest(CACHE / f) for f in TABLES})
        tw.write_json(manifest, previous)
    else:
        print("Использую проверенные таблицы", CACHE)
    data = pd.read_parquet(CACHE / "inputs.parquet")
    # Parquet возвращает None для пустых строк, а сопоставление станций при прогнозе даёт NaN.
    for field in ("provider", "station"):
        data[field] = data[field].where(data[field].notna(), float("nan"))
    return data, pd.read_parquet(CACHE / "sites.parquet"), previous


def run(data, sites, provenance, folder, smoke=False):
    folder.mkdir(parents=True)
    pairs = [(g, c) for g in FARMS for c in CROPS] if not smoke else [("all", "wheat")]
    meta = dict(completed=False, year=tw.YEAR, pairs=pairs, smoke=smoke, weather=tw.wf.WINTER,
                cutoff="31 March", provenance=provenance, folds=tw.wm.FOLDS)
    tw.write_json(folder / "run.json", meta)
    sites[sites.year.eq(tw.YEAR)].to_parquet(folder / "forecast_sites.parquet", index=False)
    results = []
    for i, (g, c) in enumerate(pairs, 1):
        print(f"[{i}/{len(pairs)}] {FARMS[g]} / {CROPS[c]}", flush=True)
        results.append(tw.experiment(data, sites, g, c, folder / f"{g}_{c}"))
    metrics, forecast, scores = [pd.concat(col, ignore_index=True) for col in zip(*results)]
    test = metrics[metrics.stage.eq("test") & metrics.year.eq("both")]
    keys = ["area", "category", "crop"]
    summary = test[test.selected].copy()
    require(len(summary) == 2 * len(pairs), "Неполная сводка")
    for model in (tw.wm.BASE, tw.wm.RESERVE):
        ref = test[test.model.eq(model)][keys + ["MAE"]].rename(columns={"MAE": model + "_MAE"})
        summary = summary.merge(ref, on=keys, validate="1:1")
    summary["diff_vs_history3"] = summary.MAE - summary.history3_MAE
    summary["cost_lag2_vs_normal"] = summary.lag2_history_MAE - summary.MAE
    require(not forecast.duplicated(["category", "kultur", "oktmo_stable"]).any(), "Дубли прогнозов")
    for name, table in [("metrics", metrics), ("summary", summary), ("cv_scores", scores),
                        ("tula_2026", forecast[forecast.region_name.eq(TULA)])]:
        tw.train.csv(table, folder / (name + ".csv"))
    view = summary[summary.area.eq("Tula")][["category", "crop", "model", "n", "MAE"]].copy()
    base = ROOT / "runs_winter" / "20261221_163359_560392"
    if (base / "summary.csv").exists() and (base / "run.json").exists():
        old = json.loads((base / "run.json").read_text(encoding="utf-8-sig"))
        if old.get("inputs") == provenance["signature"]["parts"] and old.get("recipe") == tw.recipe():
            ref = pd.read_csv(base / "summary.csv")
            ref = ref[ref.area.eq("Tula")][["category", "crop", "n", "MAE"]]
            view = view.merge(ref.rename(columns={"MAE": "previous_MAE"}),
                              on=["category", "crop", "n"], validate="1:1", how="left")
            view["delta_MAE"] = view.MAE - view.previous_MAE
            meta["reference_run"] = base.name
            tw.train.csv(view, folder / "comparison_tula.csv")
    print(view.round(6).to_string(index=False))
    meta.update(completed=True, forecast_count=len(forecast))
    tw.write_json(folder / "run.json", meta)
    if not smoke:
        print("Готово", folder)
        print(f'Открыть сайт: .\\start_demo.cmd --run "{folder}"')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--prepare", action="store_true")
    mode.add_argument("--smoke", action="store_true")
    args = parser.parse_args()
    with threadpool_limits(limits=4):
        print("Проверяю источники и признаки до 31 марта", flush=True)
        data, sites, provenance = get_inputs(force=args.prepare)
        if args.prepare:
            print("Подготовлено", CACHE)
        elif args.smoke:
            with tempfile.TemporaryDirectory(dir=CACHE) as tmp:
                run(data, sites, provenance, Path(tmp) / "trial", True)
            print("Проверка пройдена")
        else:
            run(data, sites, provenance, DEST / tw.stamp())


if __name__ == "__main__":
    main()

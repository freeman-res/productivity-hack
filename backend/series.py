"""Read-only adapter between Series IV outputs and the browser."""

import csv
import json
import math
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REGION = "Тульская область"
PAIRS = [(g, c) for g in ("all", "org", "farm") for c in ("potato", "wheat")]
WEATHER = ("autumn_mm", "winter_mm", "march_anomaly_c", "frost_days")


def latest(explicit=None, *, extra=False):
    if explicit:
        return Path(explicit).resolve(strict=True)
    folder = ROOT / ("runs_weather_extra" if extra else "runs_winter")
    for file in sorted(folder.glob("*/run.json"), reverse=True):
        info = json.loads(file.read_text(encoding="utf-8-sig"))
        if (
            info.get("year") == 2026
            and info.get("completed")
            and not info.get("smoke")
            and set(map(tuple, info["pairs"])) == set(PAIRS)
        ):
            return file.parent
    return None


def rows(file):
    with file.open(encoding="utf-8-sig", newline="") as stream:
        yield from csv.DictReader(stream)


def number(value):
    if value is None or value == "":
        return None
    n = float(value)
    return n if math.isfinite(n) else None


def build(path):
    import pyarrow.parquet as pq

    meta = json.loads((path / "run.json").read_text(encoding="utf-8-sig"))
    if not meta.get("completed") or meta.get("smoke") or meta["year"] != 2026:
        raise ValueError("Нужен завершённый запуск IV за 2026 год")
    places, forecast, actuals, check = {}, [], [], []
    for group, crop in PAIRS:
        loc = path / f"{group}_{crop}"
        selected = json.loads((loc / "selection.json").read_text(encoding="utf-8-sig"))[
            "selected"
        ]

        def key(r):
            return dict(
                id=str(r["oktmo_stable"]),
                category=group,
                crop=crop,
                year=int(r["year"]),
            )

        def val(r):
            return dict(
                history=number(r["history3"]), lag2_history=number(r["lag2_history"])
            )

        wanted = set()
        for r in pq.read_table(loc / "requests.parquet").to_pylist():
            if r["region_name"] != REGION:
                continue
            code = str(r["oktmo_stable"])
            wanted.add(code)
            places[code] = dict(
                id=code,
                name=r["municipality"],
                lat=number(r["geo_lat"]),
                lon=number(r["geo_lon"]),
            )
        for r in rows(loc / "forecast_2026.csv"):
            if r["region_name"] != REGION:
                continue
            wanted.remove(r["oktmo_stable"])
            forecast.append(
                dict(
                    **key(r),
                    **val(r),
                    model=r["model"],
                    prediction=number(r["predicted_t_ha"]),
                    history_n=int(float(r["anchor_n"])),
                    weather_n=sum(number(r[k]) is not None for k in WEATHER),
                )
            )
        if wanted:
            raise ValueError(f"Нет прогнозов для {wanted}")
        subset = []
        for r in rows(loc / "test_predictions.csv"):
            if r["region_name"] != REGION:
                continue
            model = selected if r["can_apply_ml"].lower() == "true" else "history3"
            subset.append(
                dict(
                    **key(r),
                    **val(r),
                    name=r["municipality"],
                    model=model,
                    prediction=number(r[model]),
                    actual=number(r["yield_t_ha"]),
                    area=number(r["sown_ha"]),
                )
            )
        summary = next(
            r
            for r in rows(path / "summary.csv")
            if r["area"] == "Tula" and r["category"] == group and r["crop"] == crop
        )
        if (
            not subset
            or len(subset) != int(summary["n"])
            or not math.isclose(
                sum(abs(r["prediction"] - r["actual"]) for r in subset) / len(subset),
                float(summary["MAE"]),
                abs_tol=1e-7,
            )
        ):
            raise ValueError(f"Расхождение с summary.csv для {group}/{crop}")
        check.extend(subset)
        for r in pq.read_table(
            loc / "history.parquet", filters=[("year", ">=", 2007), ("year", "<=", 2025)]
        ).to_pylist():
            if int(r["year"]) <= 2025:
                actuals.append(dict(**key(r), actual=number(r["yield_t_ha"])))
    # A territory may have past observations even when this particular task has no forecast.
    actuals = [r for r in actuals if r["id"] in places]
    for table in (actuals, forecast, check):
        if len({(r["id"], r["crop"], r["category"], r["year"]) for r in table}) != len(
            table
        ):
            raise ValueError("Повторяющиеся ключи данных")
    data = dict(
        places=sorted(places.values(), key=lambda x: x["name"]),
        forecast=forecast,
        actuals=actuals,
        check=check,
    )
    data["manifest"] = dict(
        run_id=path.name,
        region=REGION,
        forecast_year=2026,
        schema_version="IV.1",
        generated_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
        counts={k: len(v) for k, v in data.items()},
    )
    return data

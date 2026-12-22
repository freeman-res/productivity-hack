"""Extract pre-season March SPEI at municipal reference coordinates."""

import argparse
import json
import math
import re
from pathlib import Path
import tempfile

ROOT = Path(__file__).resolve().parents[1]
WINDOWS = (1, 3, 6, 12)


def locate(roots):
    found = {}
    for folder in roots:
        if not folder.is_dir():
            continue
        for path in folder.rglob("*"):
            m = re.fullmatch(
                r"spei[_ -]?0?(1|3|6|12)(?: ?\(\d+\))?\.nc", path.name, re.I
            )
            if m and path.is_file():
                w = int(m[1])
                if w in found and found[w] != path.resolve():
                    raise ValueError(
                        f"Две версии SPEI-{w}: {found[w]}, {path}. Укажите отдельную папку."
                    )
                found[w] = path.resolve()
    missing = [w for w in WINDOWS if w not in found]
    if missing:
        raise ValueError(
            f"Нет файлов SPEI {missing}. Перетащите папку с четырьмя .nc на import_spei.cmd"
        )
    return found


def extract(files, places):
    import netCDF4 as nc
    import numpy as np

    rows = {p["id"]: {} for p in places}
    coverage = {}
    if not places or len(rows) != len(places):
        raise ValueError("Проверьте справочник районов")
    for w in WINDOWS:
        with nc.Dataset(files[w]) as ds:
            var = ds.variables["spei"]
            time = ds.variables["time"]
            dates = nc.num2date(
                time[:], time.units, calendar=getattr(time, "calendar", "standard")
            )
            months = [(d.year, d.month) for d in dates]
            if months != sorted(set(months)):
                raise ValueError("Повтор или нарушение порядка дат")
            march = [
                (i, str(y))
                for i, (y, m) in enumerate(months)
                if m == 3 and 2012 <= y <= 2026
            ]
            if not march:
                raise ValueError(f"Нет марта 2012–2026 в {files[w]}")
            coverage[str(w)] = [y for _, y in march]
            if set(var.dimensions) != {"time", "lat", "lon"} or var.ndim != 3:
                raise ValueError(f"Неизвестные оси {var.dimensions}")
            for p in places:
                index = {"time": slice(None)}
                for key in ("lat", "lon"):
                    axis = np.asarray(ds.variables[key][:])
                    delta = np.abs(axis - float(p[key]))
                    j = int(delta.argmin())
                    if not math.isfinite(delta[j]) or delta[j] > 0.25001:
                        raise ValueError(f"Точка {p['id']} за пределами сетки SPEIbase")
                    index[key] = j
                series = var[tuple(index[k] for k in var.dimensions)]
                for i, year in march:
                    value = series[i]
                    if (
                        not np.ma.is_masked(value)
                        and np.isfinite(value)
                        and abs(value) < 100
                    ):
                        rows[p["id"]].setdefault(year, {})[str(w)] = round(
                            float(value), 4
                        )
        if not any(
            str(w) in v for district in rows.values() for v in district.values()
        ):
            raise ValueError(f"Нет значений SPEI-{w} в регионе")
        print(files[w].name, coverage[str(w)][0], "–", coverage[str(w)][-1])
    return {
        "march": rows,
        "coverage": coverage,
        "points": {p["id"]: [p["lat"], p["lon"]] for p in places},
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", nargs="?", type=Path)
    args = parser.parse_args()
    roots = (
        [args.folder]
        if args.folder
        else [
            base / name
            for base in (
                ROOT,
                ROOT.parent,
                Path.home() / "Desktop" / "хакатон по полям",
            )
            for name in ("datasets", "датасеты")
        ]
    )
    files = locate(roots)
    places = json.loads(
        (ROOT / "frontend/dist/data/places.json").read_text(encoding="utf-8")
    )
    data = extract(files, places)
    out = ROOT / "prepared" / "spei_march.json"
    out.parent.mkdir(exist_ok=True)
    with tempfile.NamedTemporaryFile(
        mode="w", dir=out.parent, delete=False, encoding="utf-8"
    ) as f:
        json.dump(data, f, allow_nan=False)
    Path(f.name).replace(out)
    print(out, "Муниципалитетов с данными:", sum(map(bool, data["march"].values())))


if __name__ == "__main__":
    main()

"""Read only the grid cells needed for Tula from the public CSIC ncwebmapper."""

import json, math, re, struct, tempfile, zlib
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.request import Request, urlopen
from time import sleep

ROOT = Path(__file__).resolve().parents[1]
BASE = "https://spei.csic.es/spei_database_2_10/"


def get(path, start=None, size=None):
    headers = {} if start is None else {"Range": f"bytes={start}-{start + size - 1}"}
    for attempt in range(3):
        try:
            with urlopen(Request(BASE + path, headers=headers), timeout=35) as r:
                if size and not r.headers.get("Content-Range", "").startswith(
                    f"bytes {start}-{start + size - 1}/"
                ):
                    raise ValueError(f"Сервер не подтвердил диапазон {path}")
                data = r.read()
                if size and len(data) != size:
                    raise ValueError("Неполный ответ CSIC")
                return data
        except (OSError, ValueError):
            if attempt == 2:
                raise
            sleep(attempt + 1)


def fetch(scale, points, calendar):
    key = f"spei{scale:02d}"
    dates = json.loads(re.search(key + r":(\[[^\]]+\])", calendar).group(1))
    if len(dates) != 1476 or any(
        v[:7] != f"{1901 + i // 12}-{i % 12 + 1:02d}" for i, v in enumerate(dates)
    ):
        raise ValueError("Изменился календарь SPEIbase 2.10")
    offsets = get("nc/" + key + "-t.bin")
    if len(offsets) != 720 * 360 * 12:
        raise ValueError("Неизвестный формат индекса")
    result = {}
    for y in sorted(set(y for x, y in points)):
        cells = {
            x: struct.unpack_from("<QI", offsets, 12 * (720 * y + x))
            for x, j in points
            if y == j
        }
        lo = min(a for a, n in cells.values())
        hi = max(a + n for a, n in cells.values())
        if hi - lo > 2**20:
            raise ValueError("Слишком большой диапазон для Тульской области")
        chunk = get("nc/" + key + "-t.nc", lo, hi - lo)
        for x, (a, n) in cells.items():
            series = struct.unpack(
                "<1476f", zlib.decompress(chunk[a - lo : a - lo + n])
            )
            result[x, y] = {
                str(year): round(series[(year - 1901) * 12 + 2], 4)
                for year in range(2012, 2024)
            }
            if not all(
                math.isfinite(v) and abs(v) < 100 for v in result[x, y].values()
            ):
                raise ValueError(f"Нет данных в {x},{y}")
    print(key, len(result), "ячеек", flush=True)
    return str(scale), result


def main():
    places = json.loads(
        (ROOT / "frontend/public/data/places.json").read_text(encoding="utf-8")
    )
    cells = {
        p["id"]: (int((180 + p["lon"]) * 2), int((90 + p["lat"]) * 2)) for p in places
    }
    calendar = get("times.js").decode()
    with ThreadPoolExecutor(4) as pool:
        values = dict(
            pool.map(lambda w: fetch(w, set(cells.values()), calendar), [1, 3, 6, 12])
        )
    years = [str(i) for i in range(2012, 2024)]
    result = dict(
        source=BASE,
        version="2.10",
        coverage={w: years for w in values},
        points={p["id"]: [p["lat"], p["lon"]] for p in places},
        march={
            k: {y: {w: v[cell][y] for w, v in values.items()} for y in years}
            for k, cell in cells.items()
        },
    )
    dest = ROOT / "backend/snapshot/spei_march.json"
    with tempfile.NamedTemporaryFile(mode="w", dir=dest.parent, delete=False) as f:
        json.dump(result, f, allow_nan=False)
    Path(f.name).replace(dest)


if __name__ == "__main__":
    main()

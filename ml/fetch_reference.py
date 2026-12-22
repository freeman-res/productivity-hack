"""Reproduce the supplemental ERA5 dataset for Tula (Open-Meteo)."""

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.request import urlopen
import json
from time import sleep

OUT = Path(__file__).resolve().parents[1] / "analysis/era5"
STATIONS = {
    "27618": "Серпухов",
    "27625": "Коломна",
    "27627": "Кашира",
    "27703": "Калуга",
    "27707": "Сухиничи",
    "27719": "Тула",
    "27729": "Михайлов",
    "27817": "Мценск",
    "27821": "Узловая",
    "27823": "Павелец",
    "27921": "Ефремов",
}


def fetch(row):
    code, lat, lon = row
    url = f"https://archive-api.open-meteo.com/v1/archive?latitude={lat}&longitude={lon}&start_date=2010-09-01&end_date=2026-03-31&daily=temperature_2m_mean,precipitation_sum&timezone=Europe%2FMoscow&format=csv&models=era5"
    if (OUT / f"{code}.csv").exists():
        return dict(
            code=code, name=STATIONS[code], lat=float(lat), lon=float(lon), url=url
        )
    for i in range(3):
        try:
            with urlopen(url, timeout=60) as response:
                data = response.read()
            if b"2026-03-31," not in data or b"NaN" in data:
                raise ValueError(f"Bad weather {code}")
            (OUT / f"{code}.csv").write_bytes(data)
            print(code, len(data), flush=True)
            return dict(
                code=code, name=STATIONS[code], lat=float(lat), lon=float(lon), url=url
            )
        except (ValueError, OSError):
            if i == 2:
                raise
            sleep(40)


if __name__ == "__main__":
    OUT.mkdir(exist_ok=True, parents=True)
    station_url = "https://www.ncei.noaa.gov/pub/data/ghcn/daily/ghcnd-stations.txt"
    with urlopen(station_url, timeout=90) as r:
        lines = r.read().decode("ascii", errors="replace").splitlines()
    points = [
        (line[6:11], *line.split()[1:3])
        for line in lines
        if line.startswith("RSM000") and line[6:11] in STATIONS
    ]
    if len(points) != len(STATIONS):
        raise ValueError("Неполный справочник GHCN")
    with ThreadPoolExecutor(1) as pool:
        result = list(pool.map(fetch, points))
    (OUT / "stations.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8"
    )

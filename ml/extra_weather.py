"""Дополнительные источники погоды. Базовые данные и контрольный запуск не изменяются."""
import csv
from pathlib import Path

import numpy as np
import pandas as pd

import winter_features as wf
from ml_data import ROOT, TULA, TARGET, require

RAW = ROOT / "datasets/01_weather/raw"
OUT = ROOT / "prepared/weather_extra"
GHCN = "GHCN-Daily"
OPEN = "Open-Meteo"
ELEMENTS = {"TAVG": "temperature", "PRCP": "precipitation", "TMIN": "tmin",
            "TMAX": "tmax", "SNWD": "snow_depth_mm"}


def read_ghcn(path, stations):
    code = path.name.split(".")[0]
    raw = pd.read_csv(path, header=None, names="id date element value m q s time".split(),
                      dtype={"date": str}, keep_default_na=False)
    require(len(raw) and raw.id.eq(code).all() and code.startswith("RSM000"),
            f"Неверный код станции в {path.name}")
    station = code[6:]
    coords = stations[stations.station.eq(station)][["lat", "lon"]].drop_duplicates()
    require(len(coords) == 1, f"Нет однозначной привязки {station} к RusWeather-GF")
    valid = raw.q.str.strip().eq("") & raw.value.ne(-9999)
    rows = raw[valid & raw.element.isin(ELEMENTS)]
    require(not rows.duplicated(["date", "element"]).any(), f"Дубли в {path.name}")
    daily = rows.pivot(index="date", columns="element", values="value").reindex(columns=list(ELEMENTS))
    daily.index = pd.to_datetime(daily.index, format="%Y%m%d")
    # NOAA GHCN-Daily: °C и мм осадков хранятся в десятых, толщина снега в мм.
    for field in ("TAVG", "TMIN", "TMAX", "PRCP"):
        daily[field] = daily[field] / 10.0
    daily = daily.rename(columns=ELEMENTS).reset_index()
    daily["station"] = station
    daily["provider"] = GHCN
    daily["lat"], daily["lon"] = coords.iloc[0].tolist()
    return daily, int((~valid).sum())


def read_open(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.reader(stream)
        meta = dict(zip(next(reader), next(reader)))
        require(not next(reader), "Ожидается разделитель после координат Open-Meteo")
        t = pd.read_csv(stream)
    names = {"time": "date", "temperature_2m_min (°C)": "tmin", "temperature_2m_max (°C)": "tmax",
             "precipitation_sum (mm)": "precipitation", "snowfall_sum (cm)": "snowfall_cm",
             "temperature_2m_mean (°C)": "temperature"}
    require({"time", "precipitation_sum (mm)"}.issubset(t), f"Проверьте единицы {path.name}")
    t = t.rename(columns=names).reindex(columns=list(names.values()))
    t["date"] = pd.to_datetime(t.date, format="%Y-%m-%d")
    t["lat"], t["lon"] = float(meta["latitude"]), float(meta["longitude"])
    t["provider"] = OPEN
    t["station"] = f'{meta["latitude"]},{meta["longitude"]}'
    # Среднее экстремумов не равно среднесуточной температуре.
    return t


def normalize(paths, base):
    chunks, excluded = [], 0
    stations = base[base.provider.eq("RusWeather-GF")]
    for path in paths:
        if path.parent.name == GHCN:
            t, count = read_ghcn(path, stations)
            excluded += count
        else:
            t = read_open(path)
        chunks.append(t)
    daily = pd.concat(chunks, ignore_index=True)
    require(not daily.duplicated(wf.STATION + ["date"]).any(), "Дубли станций и дат")
    require(daily.date.notna().all() and daily.lat.between(-90, 90).all()
            and daily.lon.between(-180, 180).all(), "Ошибка даты или координат")
    return daily, excluded


def merge_seasons(base, daily, first, last):
    dt = daily.date.dt
    year = dt.year + dt.month.ge(9)
    take = year.between(first - 5, last) & ~dt.month.between(4, 8)
    q = daily.loc[take].copy()
    q["year"] = year.loc[take]
    # Норма марта строится по полным зимам того же источника, строго до сезона T.
    seasons = wf.aggregate_weather(q)
    eligible = seasons[seasons.year.ge(first) & seasons[wf.WINTER].notna().all(axis=1)]
    require(len(eligible), "Нет полных дополнительных сезонов с мартовской нормой")
    # В одной точке и одном году оставляем один источник. Не склеиваем дни разных сетей.
    key = ["station", "lat", "lon", "year"]
    replacements = eligible[eligible.provider.eq(GHCN)]
    overlaps = pd.MultiIndex.from_frame(replacements[key])
    replace = base.provider.eq("RusWeather-GF") & pd.MultiIndex.from_frame(base[key]).isin(overlaps)
    sites = pd.concat([base.loc[~replace], eligible], ignore_index=True)
    require(not sites.duplicated(wf.STATION + ["year"]).any(), "Повтор метеоточки")
    return sites, eligible, int(replace.sum())


def prepare(raw, paths, first, last):
    OUT.mkdir(exist_ok=True, parents=True)
    base = wf.load_weather(first, last)
    daily, rejected = normalize(paths, base)
    sites, eligible, replaced = merge_seasons(base, daily, first, last)
    inputs = wf.make_inputs(raw, raw, sites)
    old = wf.match_sites(raw[["year", "geo_lat", "geo_lon"]], base)
    require(len(old) == len(inputs), "Состав выборки изменился")
    same = np.isclose(inputs[wf.WINTER].to_numpy(dtype=float), old[wf.WINTER].to_numpy(dtype=float),
                      rtol=0, atol=1e-10, equal_nan=True).all(axis=1)
    inputs["weather_changed"] = ~same
    inputs[TARGET] = raw[TARGET]
    for lag in (1, 2, 3):
        np.testing.assert_allclose(inputs[f"lag{lag}"], raw[f"yield_lag{lag}"], equal_nan=True)
    inputs = inputs.merge(wf.load_area(), on=wf.KEY, how="left", validate="1:1")
    require(inputs[wf.KEY].equals(raw[wf.KEY]), "Изменился порядок строк после объединения")
    daily.to_parquet(OUT / "daily.parquet", index=False)
    eligible.to_parquet(OUT / "eligible_seasons.parquet", index=False)
    sites.to_parquet(OUT / "sites.parquet", index=False)
    inputs.to_parquet(OUT / "inputs.parquet", index=False)
    changed = inputs.weather_changed
    report = dict(station_days=len(daily), rejected_values=rejected, eligible_seasons=len(eligible),
                  replaced_seasons=replaced, rows=len(inputs), changed=int(changed.sum()),
                  tula_changed=int((changed & inputs.region_name.eq(TULA)).sum()),
                  forecast_changed=int((changed & inputs.year.eq(last)).sum()))
    print("Суточных строк", len(daily), "пригодных сезонов", len(eligible), "заменено", replaced)
    print("Изменены погодные признаки", report["changed"], "из", len(inputs),
          "в Тульской области", report["tula_changed"])
    return report

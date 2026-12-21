"""Серия IV. Общая подготовка входов как на 1 апреля, до начала полевых работ."""
from datetime import date
import numpy as np
import pandas as pd
import pyarrow.parquet as pq
from scipy.spatial import cKDTree

import prepare_dataset as prep
from ml_data import CROPS, FARMS, ID, TARGET, require

WINTER = ["autumn_mm", "winter_mm", "march_anomaly_c", "frost_days"]
STATION = ["provider", "station", "lat", "lon"]
PLACE = ["group", "kultur", "oktmo_stable"]
KEY = PLACE + ["year"]
REQUEST = list(dict.fromkeys(["group", *ID, "geo_lat", "geo_lon"]))
DAILY = ["date", "city", "station_id", "lat", "lon", "temperature", "precipitation"]


def seasonal_rows(frame, first, last):
    """Месяцы IX–XII относятся к урожаю следующего года. Апрель исключён."""
    dt = frame.date.dt
    year = dt.year + dt.month.ge(9)
    take = year.between(first, last) & ~dt.month.between(4, 8)
    take &= frame.lat.between(-90, 90) & frame.lon.between(-180, 180)
    s = frame.loc[take, DAILY].copy()
    s["year"] = year[take].astype("int16")
    s["provider"] = np.where(s.city.notna(), "city_434", "RusWeather-GF")
    s["station"] = s.city.fillna(s.station_id)
    return s.drop(columns=["city", "station_id"])


def aggregate_weather(daily):
    """Требуем полные 212 или 213 суток без дублей. Норму строим на той же точке."""
    w = daily.copy()
    month = w.date.dt.month
    winter = month.isin([12, 1, 2])
    w["valid"] = w.temperature.between(-90, 60) & w.precipitation.between(0, 1000)
    w["autumn_mm"] = w.precipitation.where(month.between(9, 11), 0.)
    w["winter_mm"] = w.precipitation.where(winter, 0.)
    w["frost_days"] = winter & w.temperature.lt(0)
    w["march"] = w.temperature.where(month.eq(3))
    a = w.groupby(STATION+["year"], sort=True).agg(
        days=("date","nunique"), rows=("date","size"), good=("valid","sum"),
        autumn_mm=("autumn_mm","sum"), winter_mm=("winter_mm","sum"),
        march=("march","mean"), frost_days=("frost_days","sum")).reset_index()
    length = {int(y): (date(int(y),4,1)-date(int(y)-1,9,1)).days for y in a.year.unique()}
    needed = a.year.map(length)
    a = a[a.days.eq(needed) & a.rows.eq(needed) & a.good.eq(needed)].copy()
    require(len(a)>0, "Нет полных осенне-зимних периодов")
    # Точные календарные годы. Если зима пропущена, не сдвигаем окно на более старый год.
    idx = a.set_index(STATION+["year"]).march
    previous = []
    for lag in range(1, 6):
        key = pd.MultiIndex.from_frame(a[STATION+["year"]].assign(year=a.year-lag))
        previous.append(idx.reindex(key).to_numpy())
    prior = pd.DataFrame(np.column_stack(previous), index=a.index)
    a["march_years"] = prior.count(axis=1)
    a["march_anomaly_c"] = a.march-prior.mean(axis=1).where(a.march_years>=3)
    return a[STATION+["year","march_years",*WINTER]].reset_index(drop=True)


def load_weather(first, last, path=prep.WEATHER):
    # Блоки сортированы по источнику, граница блока может разделять одну зиму.
    chunks = []
    for batch in pq.ParquetFile(path).iter_batches(250000, columns=DAILY):
        z = seasonal_rows(batch.to_pandas(date_as_object=False), first-5, last)
        if not z.empty:
            chunks.append(z)
    require(bool(chunks), "Погодные ряды для указанных сезонов не найдены")
    daily = pd.concat(chunks, ignore_index=True)
    del chunks
    a = aggregate_weather(daily)
    require(last in a.year.values, "Последний сезон не имеет ни одной полной метеоточки")
    return a[a.year.ge(first)].reset_index(drop=True)


def match_sites(requests, sites):
    keys = ["year","geo_lat","geo_lon"]
    coords = requests[keys].drop_duplicates().dropna()
    fields = ["provider","station","march_years",*WINTER]
    matches = []
    for year, q in coords.groupby("year"):
        pool = sites[sites.year.eq(year)].reset_index(drop=True)
        if pool.empty:
            continue
        points = prep.sphere(q.geo_lat, q.geo_lon)
        station_points = prep.sphere(pool.lat, pool.lon)
        d, ix = cKDTree(station_points).query(points)
        # У новых источников нет 3 мартов. Берём ближайшую точку с собственной
        # нормой в пределах радиуса. Не смешиваем значения разных станций.
        eligible = np.flatnonzero(pool.march_anomaly_c.notna())
        if len(eligible):
            alt, j = cKDTree(station_points[eligible]).query(points)
            use = prep.kms(alt) <= prep.LIMIT
            d[use], ix[use] = alt[use], eligible[j[use]]
        row = q.reset_index(drop=True).copy()
        row["distance_km"] = prep.kms(d)
        row[fields] = pool.iloc[ix][fields].reset_index(drop=True)
        matches.append(row[row.distance_km.le(prep.LIMIT)])
    if not matches:
        return requests.assign(**{k: np.nan for k in fields+["distance_km"]})
    return requests.merge(pd.concat(matches, ignore_index=True), on=keys, how="left", validate="m:1")


def make_inputs(requests, history, sites):
    """Сырые идентификаторы и координаты, архив урожаев и сезонная погода.

    Готовые лаги из входной таблицы игнорируются. Урожай года T и площадь
    никогда не попадают в матрицу признаков. Один и тот же путь для fit и predict.
    """
    x = requests[REQUEST].reset_index(drop=True).copy()
    require(not x.duplicated(KEY).any() and not x[KEY].isna().any().any(), "Неоднозначный запрос")
    h = history.loc[history[TARGET].notna(), KEY+[TARGET]]
    require(not h.duplicated(KEY).any() and h[TARGET].gt(0).all(), "Ошибка архива урожайности")
    lookup = h.set_index(KEY)[TARGET]
    for j in range(1, 5):
        index = pd.MultiIndex.from_frame(x[KEY].assign(year=x.year-j))
        x[f"lag{j}"] = lookup.reindex(index).to_numpy()
    for start, label in [(1,"anchor"), (2,"reserve")]:
        values = x[[f"lag{j}" for j in range(start,start+3)]]
        x[label+"_n"] = values.count(axis=1)
        x[label] = values.mean(axis=1).where(x[label+"_n"].ge(2), values.iloc[:,0])
    out = match_sites(x, sites)
    require(out[KEY].equals(x[KEY]), "Изменился порядок наблюдений")
    require(not np.isinf(out[WINTER].to_numpy(dtype=float)).any(), "Невалидная погода")
    return out


def load_area():
    """Только для последующей оценки. Фактический посев года T не передаётся модели."""
    data = pd.read_parquet(prep.D/"02_harvest/municipal_crop_statistics.parquet",
        columns=["kategor","kultur","oktmo_stable","year","mun_level","indicator_value"],
        filters=[("indicator_code","=","Y48007018"),("indicator_unit","=","Гектар"),
                 ("comment","=","CD"),("indicator_period","=","Значение показателя за год"),
                 ("kategor","in",list(FARMS.values())),("kultur","in",list(CROPS.values())),
                 ("year",">=",2016),("year","<=",2025)])
    data = data[data.mun_level.str.contains("верхнего уровня", na=False)].copy()
    data["group"] = data.kategor.map({v:k for k,v in FARMS.items()})
    values = data.indicator_value
    data["sown_ha"] = values.where(np.isfinite(values) & values.gt(0))
    return data.loc[~data.duplicated(KEY,keep=False),KEY+["sown_ha"]]

"""Подготовка отдельных выборок для прогноза перед посевной."""
from pathlib import Path
import json
import pandas as pd
import numpy as np
import prepare_dataset as prep

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "prepared" / "ml"
CROPS = {"potato": "Картофель", "wheat": "Пшеница яровая"}
FARMS = {"all": "Хозяйства всех категорий",
         "org": "Сельскохозяйственные организации (все сельхозорганизации)",
         "farm": "Крестьянские (фермерские) хозяйства и индивидуальные предприниматели"}
KEY = ["oktmo_stable", "kultur", "year"]
TARGET = "yield_t_ha"
TULA = "Тульская область"
HISTORY = ["yield_lag1", "yield_lag2", "yield_lag3", "yield_prior3_n", "yield_prior3_mean"]
WEATHER = ["prior5_" + s for s in ["temp_c", "rain_mm", "dry_days", "hot_days", "gdd5",
           "max_rain_mm", "seasons"] + [f"{s}_{m:02}" for s in ["temp_c","rain_mm"] for m in range(4,9)]]
GROUPS = {"time": ["year"], "location": ["region_name","geo_lat","geo_lon"],
          "soil": ["soil_type","soil_zone","soil_mode_share","soil_weak","ref_ph_water","ref_humus"],
          "weather": WEATHER, "history": HISTORY, "mineral": ["prev_mineral_kg_ha"]}
FEATURES = sum(GROUPS.values(), [])
CATS = ["region_name", "soil_type", "soil_zone"]
ID = ["region_name","municipality","oktmo", *KEY]


def require(ok, msg):
    if not ok:
        raise ValueError(msg)


def targets():
    master = pd.read_parquet(ROOT / "prepared/master_dataset.parquet")
    main = master[ID + [TARGET, "area_warning"]].copy()
    main["group"] = "all"
    frames = [main]
    path = ROOT / "datasets/02_harvest/municipal_crop_statistics.parquet"
    for group in ["org", "farm"]:
        x = pd.read_parquet(path, columns=ID + ["indicator_value","indicator_code","indicator_unit","mun_level"],
            filters=[("indicator_period","=","Значение показателя за год"),("comment","=","CD"),
                     ("kategor","=",FARMS[group]),("kultur","in",list(CROPS.values())),
                     ("indicator_code","in",["Y48007025","Y48007018","Y48007019"])])
        x = x[x.mun_level.str.contains("верхнего уровня",na=False) & x.oktmo_stable.str.fullmatch(r"[0-9]+",na=False)]
        def rows(code, unit, field, scale):
            z = x[(x.indicator_code==code)&x.indicator_unit.str.startswith(unit,na=False)].copy()
            z[field] = z.indicator_value / scale
            return z.loc[~z.duplicated(KEY,keep=False),ID+[field]]
        y = rows("Y48007025","Центнер с гектара убранной площади",TARGET,10)
        y = y[(y[TARGET]>0)&(y[TARGET]<=np.where(y.kultur=="Картофель",100,12))]
        for table in (rows("Y48007018","Гектар","area",1), rows("Y48007019","Центнер (","gross",10)):
            y = y.merge(table,on=ID,how="left",validate="1:1")
        y["area_warning"] = y.gross/y[TARGET] > y.area*1.1 + 1
        y["group"] = group
        frames.append(y[main.columns])
    return pd.concat(frames,ignore_index=True)


def validate(t):
    keys = ["group",*KEY]
    require(not t.duplicated(keys).any() and not t[keys].isna().any().any(), "Неоднозначные ключи")
    require(t.loc[t.year<=2025,TARGET].gt(0).all() and t.loc[t.year==2026,TARGET].isna().all(), "Ошибка целевой переменной")
    require(not set(FEATURES).difference(json.loads((ROOT/"prepared/preseason_features.json").read_text(encoding="utf-8"))), "Проверь список признаков")
    require(not np.isinf(t[sorted(set(FEATURES)-set(CATS))].to_numpy(dtype=float)).any(),"Бесконечные значения")
    lookup = t.set_index(keys)[TARGET]
    for i in [1,2,3]:
        k = t[keys].copy()
        k.year -= i
        require(np.allclose(lookup.reindex(pd.MultiIndex.from_frame(k)).to_numpy(), t[f"yield_lag{i}"],equal_nan=True),"Смешение групп или годов")
    for _,g in t.groupby(["group","kultur"]):
        require(set(range(2021,2027)).issubset(g.year.unique()),"Нет необходимых сезонов")


def build():
    print("Собираю годовые показатели по категориям хозяйств...",flush=True)
    t = targets()
    DATA.mkdir(exist_ok=True,parents=True)
    t[t.area_warning].to_parquet(DATA/"review_area.parquet",index=False)
    t = t[~t.area_warning & t.year.between(2007,2025)].drop(columns="area_warning").copy()
    keys = ["group","oktmo_stable","kultur"]
    future = t[t.year>=2023].sort_values("year").drop_duplicates(keys,keep="last").copy()
    future["year"] = 2026
    future[TARGET] = np.nan
    t = pd.concat([t,future],ignore_index=True)
    z = pd.read_parquet(ROOT/"prepared/municipal_geography.parquet")
    t = prep.resolve(t,z)
    print("Проверяю погоду и историю урожайности...",flush=True)
    sites = pd.read_parquet(ROOT/"prepared/cache/weather_seasons.parquet")
    w = prep.match_weather(sites,z,range(2002,2027))
    t = t.merge(w[["year","geo_code",*WEATHER]],how="left",on=["geo_code","year"],validate="m:1")
    f = prep.fertilizers()[["oktmo_stable","year","mineral_kg_ha"]].rename(columns={"mineral_kg_ha":"prev_mineral_kg_ha"})
    f.year += 1
    t = t.merge(f,how="left",on=["oktmo_stable","year"],validate="m:1")
    t = pd.concat([prep.add_history(g.copy()) for _,g in t.groupby("group")],ignore_index=True)
    t["soil_weak"] = t.soil_weak.astype(float)
    cols = list(dict.fromkeys(["group",*ID,*FEATURES,TARGET]))
    t = t[cols].sort_values(["group","kultur","year","oktmo_stable"]).reset_index(drop=True)
    validate(t)
    for name,q in [("train",t.year<=2021),("validation",t.year.between(2022,2023)),("test",t.year.between(2024,2025)),("forecast",t.year==2026)]:
        t[q].to_parquet(DATA/f"{name}.parquet",index=False,compression="zstd")
    counts = t.assign(split=np.select([t.year<=2021,t.year<=2023,t.year<=2025],["train","validation","test"],default="forecast"),
                      tula=t.region_name.eq(TULA)).groupby(["group","kultur","split"]).agg(rows=("year","size"),tula=("tula","sum"))
    counts.to_csv(DATA/"counts.csv",encoding="utf-8-sig")
    (DATA/"features.json").write_text(json.dumps(GROUPS,ensure_ascii=False,indent=2),encoding="utf-8")
    print(counts.to_string())
    return t


if __name__=="__main__":
    build()

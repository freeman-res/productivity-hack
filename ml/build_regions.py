"""Rebuild the regional release from the prepared preseason observations."""
from pathlib import Path
import json
import math
import sys
import re
from hashlib import sha256

import pandas as pd
import numpy as np
from threadpoolctl import threadpool_limits

import winter_models as wm
from ml_data import ROOT, TARGET

sys.path.insert(0, str(ROOT / ".geo_lib"))
from shapely.geometry import shape, mapping, Point
from shapely.ops import transform, unary_union
from pyproj import Transformer

OUT = ROOT / "backend/national"
PUBLIC = ROOT / "frontend/public"
CODES = {
    "Алтайский край": "ALT",
    "Амурская область": "AMU",
    "Архангельская область": "ARK",
    "Астраханская область": "AST",
    "Белгородская область": "BEL",
    "Брянская область": "BRY",
    "Владимирская область": "VLA",
    "Волгоградская область": "VGG",
    "Вологодская область": "VLG",
    "Воронежская область": "VOR",
    "Еврейская автономная область": "YEV",
    "Забайкальский край": "ZAB",
    "Ивановская область": "IVA",
    "Иркутская область": "IRK",
    "Кабардино-Балкарская Республика": "KB",
    "Калининградская область": "KGD",
    "Калужская область": "KLU",
    "Камчатский край": "KAM",
    "Карачаево-Черкесская Республика": "KC",
    "Кемеровская область": "KEM",
    "Кировская область": "KIR",
    "Костромская область": "KOS",
    "Краснодарский край": "KDA",
    "Красноярский край": "KYA",
    "Курганская область": "KGN",
    "Курская область": "KRS",
    "Ленинградская область": "LEN",
    "Липецкая область": "LIP",
    "Магаданская область": "MAG",
    "Московская область": "MOS",
    "Мурманская область": "MUR",
    "Ненецкий автономный округ": "NEN",
    "Нижегородская область": "NIZ",
    "Новгородская область": "NGR",
    "Новосибирская область": "NVS",
    "Омская область": "OMS",
    "Оренбургская область": "ORE",
    "Орловская область": "ORL",
    "Пензенская область": "PNZ",
    "Пермский край": "PER",
    "Приморский край": "PRI",
    "Псковская область": "PSK",
    "Республика Адыгея": "AD",
    "Республика Алтай": "AL",
    "Республика Башкортостан": "BA",
    "Республика Бурятия": "BU",
    "Республика Дагестан": "DA",
    "Республика Ингушетия": "IN",
    "Республика Калмыкия": "KL",
    "Республика Карелия": "KR",
    "Республика Коми": "KO",
    "Республика Крым": "CR",
    "Республика Марий Эл": "ME",
    "Республика Мордовия": "MO",
    "Республика Саха (Якутия)": "SA",
    "Республика Северная Осетия — Алания": "SE",
    "Республика Татарстан": "TA",
    "Республика Тыва": "TY",
    "Республика Хакасия": "KK",
    "Ростовская область": "ROS",
    "Рязанская область": "RYA",
    "Самарская область": "SAM",
    "Саратовская область": "SAR",
    "Сахалинская область": "SAK",
    "Свердловская область": "SVE",
    "Смоленская область": "SMO",
    "Ставропольский край": "STA",
    "Тамбовская область": "TAM",
    "Тверская область": "TVE",
    "Томская область": "TOM",
    "Тульская область": "TUL",
    "Тюменская область": "TYU",
    "Удмуртская Республика": "UD",
    "Ульяновская область": "ULY",
    "Хабаровский край": "KHA",
    "Ханты-Мансийский автономный округ — Югра": "KHM",
    "Челябинская область": "CHE",
    "Чеченская Республика": "CE",
    "Чувашская Республика": "CU",
    "Чукотский автономный округ": "CHU",
    "Ямало-Ненецкий автономный округ": "YAN",
    "Ярославская область": "YAR",
}
CROPS = {"Картофель": "potato", "Пшеница яровая": "wheat"}


def save(name, value):
    (OUT / name).write_text(json.dumps(value, ensure_ascii=False, allow_nan=False,
                                      separators=(",", ":")), encoding="utf-8")


def choose(cv):
    # Same eligibility rule as Series IV, evaluated within each region only.
    annual = cv[wm.MODELS].sub(cv[TARGET], axis=0).abs().groupby(cv.year).mean()
    base = annual[wm.BASE]
    if len(base) != 8 or len(cv) < 30:
        return wm.BASE
    choices = [wm.BASE] + [m for m in wm.MODELS[1:] if
        (annual[m] < base).sum() >= wm.MIN_WINS and annual[m].max() <= base.max()]
    return min(choices, key=lambda m: annual[m].mean())


def interval(cv, test, model):
    if len(cv) < 30 or cv.year.nunique() < 5:
        return None
    errors = sorted((cv[model] - cv[TARGET]).abs())
    w = errors[math.ceil(0.8 * len(errors)) - 1]
    return dict(width=w, calibration_n=len(errors), check_n=len(test),
                covered=int(((test[model] - test[TARGET]).abs() <= w).sum()))


def common(r, group, crop):
    return dict(id=r.oktmo_stable, category=group, crop=crop, year=int(r.year))


def build(data):
    future = data[data.year == 2026]
    assert future.groupby("oktmo_stable").region_name.nunique().max() == 1
    bundles = {}
    for region, rows in future.groupby("region_name"):
        places = rows.drop_duplicates("oktmo_stable").sort_values("municipality")
        places = places.rename(columns=dict(oktmo_stable="id", municipality="name", geo_lat="lat", geo_lon="lon"))
        bundles[region] = dict(places=json.loads(places[["id","name","lat","lon"]].to_json(orient="records")),
                               forecast=[], actuals=[], check=[], bands={})
    for (group, culture), block in data.groupby(["group", "kultur"]):
        crop = CROPS[culture]
        prev = block[block.year < 2026]
        cv = pd.concat([wm.evaluate_block(prev, lo, hi) for lo, hi in wm.FOLDS])
        test = wm.evaluate_block(prev, 2024, 2025)
        pred = wm.predict(wm.fit(prev, 2026), block[block.year == 2026])
        print(group, crop, len(pred), flush=True)
        for region, b in bundles.items():
            if CODES[region] == "TUL":
                continue
            ids = {p["id"] for p in b["places"]}
            valid = cv[cv.region_name == region]
            checks = test[(test.region_name == region) & test.oktmo_stable.isin(ids)]
            model = choose(valid)
            b["bands"][group+"_"+crop] = interval(valid, checks, model)
            for r in prev[(prev.region_name == region) & prev.oktmo_stable.isin(ids)].itertuples():
                b["actuals"].append(dict(**common(r, group, crop), actual=r.yield_t_ha))
            for table, field in [(pred[pred.region_name == region], "forecast"), (checks, "check")]:
                for r in table.itertuples():
                    item = dict(**common(r, group, crop), history=r.history3,
                                model=model if r.can_apply_ml else wm.BASE,
                                prediction=getattr(r, model), lag2_history=r.lag2_history)
                    if field == "check":
                        item.update(actual=r.yield_t_ha, name=r.municipality,
                                    area=None if pd.isna(r.sown_ha) else r.sown_ha)
                    else:
                        item.update(history_n=int(r.anchor_n), weather_n=sum(pd.notna(getattr(r,k)) for k in wm.WINTER))
                        if item["weather_n"] == 4:
                            item["weather"] = {k:getattr(r,k) for k in [*wm.WINTER,"station","provider","distance_km","march_years"]}
                    b[field].append(item)
    return bundles


def norm(name):
    name = re.sub(r"\b(муниципальный|городской|муниципального|городского|округа?|района?|город|г|мо|мр|го|зато)\b", "", name.lower())
    return re.sub("[^а-я0-9]", "", name.replace("ё","е"))


def geometry(region, code, b, raw):
    if code == "TUL":
        return None
    key = region.split(" — ")[0]
    src = next(p for p in raw if p.name.startswith(key + "_") or
               p.name.startswith(key + " ") or p.name.startswith(key + "-"))
    features = json.loads(src.read_text(encoding="utf-8-sig"))["features"]
    shapes = []
    for f in features:
        geom = shape(f["geometry"])
        if not geom.is_valid:
            geom = geom.buffer(0)
        if geom.is_empty:
            continue
        if code == "CHU":
            geom = transform(lambda x,y: (x+360 if x < 0 else x,y), geom)
        shapes.append((f["properties"]["district"], geom))
    names = [norm(n) for n, _ in shapes]
    points = {}
    for p in b["places"]:
        k = norm(p["name"])
        if k and names.count(k) == 1:
            points[p["id"]] = names.index(k)
        elif p["lon"] is not None and p["lat"] is not None:
            pt = Point(p["lon"], p["lat"])
            matches = [i for i, (_,g) in enumerate(shapes) if g.contains(pt)]
            if len(matches)==1:
                points[p["id"]] = matches[0]
    polygons = []
    for i, (name,g) in enumerate(shapes):
        candidates = [p for p in b["places"] if points.get(p["id"]) == i]
        exact = [p for p in candidates if norm(p["name"]) == names[i]]
        if exact:
            candidates = exact
        pid = candidates[0]["id"] if len(candidates)==1 else None
        simplified = g.simplify(0.006, preserve_topology=True)
        polygons.append(dict(type="Feature", properties=dict(id=pid, district=name),
                             geometry=mapping(simplified)))
    save(code+".geojson", dict(type="FeatureCollection", features=polygons))
    if code == "CR":
        return unary_union([s for _,s in shapes]).simplify(0.03)


def outlines(extra):
    features = json.loads((PUBLIC/"maps/russia-regions.geojson").read_text(encoding="utf8"))["features"]
    geos = {f["properties"]["shapeISO"][3:]:shape(f["geometry"]) for f in features}
    geos["CR"] = extra
    project = Transformer.from_crs("EPSG:4326","+proj=aea +lat_1=52 +lat_2=68 +lat_0=60 +lon_0=100 +ellps=WGS84",always_xy=True)
    geos = {k: transform(project.transform, g).simplify(4500) for k,g in geos.items()}
    xmin = min(g.bounds[0] for g in geos.values())
    ymax = max(g.bounds[3] for g in geos.values())
    def path(g):
        parts = [g] if g.geom_type=="Polygon" else g.geoms
        return "".join("M"+" ".join(f"{(x-xmin)/7000:.1f},{(ymax-y)/7000:.1f}" for x,y in ring.coords)+"Z"
                       for p in parts for ring in [p.exterior,*p.interiors])
    return dict(width=math.ceil((max(g.bounds[2] for g in geos.values())-xmin)/7000),
                height=math.ceil((ymax-min(g.bounds[1] for g in geos.values()))/7000),
                paths={k:path(g) for k,g in geos.items()})


def summary(b):
    result = {}
    for group in ("all","org","farm"):
        for crop in ("wheat","potato"):
            def task(key):
                return [r for r in b[key] if r["category"]==group and r["crop"]==crop]
            pred = [r["prediction"] for r in task("forecast") if r["prediction"] is not None]
            errors = [abs(r["prediction"]-r["actual"]) for r in task("check") if r["actual"] is not None]
            result[group+"_"+crop] = dict(n=len(pred), mean=np.mean(pred) if pred else None,
                                           checks=len(errors), mae=np.mean(errors) if errors else None)
    return result


def main():
    OUT.mkdir(exist_ok=True)
    data = pd.read_parquet(ROOT / "prepared/weather_extra/inputs.parquet")
    data.region_name = data.region_name.str.replace(r" без автономн.*$", "", regex=True)
    with threadpool_limits(limits=2):
        bundles = build(data)
    raw = list((ROOT/"datasets/07_geography").rglob("Regions/*/*.geojson"))
    regions = []
    extra = None
    for name,b in sorted(bundles.items()):
        code = CODES[name]
        if code == "TUL":
            b = {k:json.loads((PUBLIC/"data"/(k+".json")).read_text(encoding="utf8"))
                 for k in ["places","forecast","actuals","check","manifest"]}
        else:
            counts = {k:len(b[k]) for k in ["places","forecast","actuals","check"]}
            digest = sha256(json.dumps(b,sort_keys=True).encode()).hexdigest()[:12]
            b["manifest"] = dict(run_id=f"regions-{code}-{digest}", region=name, generated_at=None,
                                 forecast_year=2026, schema_version="IV.regions", counts=counts)
            save(code+".json",b)
        geom = geometry(name,code,b,raw)
        if geom is not None:
            extra=geom
        regions.append(dict(code=code,name=name,stats=summary(b),count=len(b["places"])))
    save("index.json",dict(regions=regions,**outlines(extra)))
    print("Regions:",len(regions))


if __name__ == "__main__":
    main()

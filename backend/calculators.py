"""Автономные расчёты. Вводимая экономика существует только на время запроса."""

import math
from decimal import Decimal, localcontext
from functools import lru_cache

if __package__:
    from .series import REGION, rows
else:
    from series import REGION, rows


def amount(value, label, maximum, positive=False):
    if isinstance(value, bool) or not isinstance(value, (str, int, float)):
        raise ValueError(f"Укажите {label}")
    raw = str(value).strip().replace(",", ".")
    if len(raw) > 24 or not raw.replace(".", "", 1).isdecimal():
        raise ValueError(f"Проверьте {label}")
    number = Decimal(raw)
    if number > maximum or number.as_tuple().exponent < -6 or (positive and not number):
        raise ValueError(
            f"Проверьте {label} (до {maximum}, максимум 6 знаков после запятой)"
        )
    return number


def gross(area, yield_t_ha, history):
    tons = area * yield_t_ha
    basis = None if history is None else area * history
    return dict(
        tons=tons,
        history_tons=basis,
        difference_tons=None if basis is None else tons - basis,
    )


def economics(area, tons, price, cost, extra):
    revenue = tons * price
    total = area * cost + extra
    profit = revenue - total
    return dict(
        revenue=revenue,
        total_cost=total,
        profit=profit,
        profit_ha=profit / area,
        roi_pct=100 * profit / total if total else None,
        break_even_price=total / tons if tons else None,
        break_even_yield=total / (price * area) if price else None,
    )


def estimate_band(cv, test, model):
    # В файлах Серии IV при пропущенной погоде столбцы ML уже содержат history3.
    errors, years, seen = [], set(), set()
    for r in cv:
        year = int(r["year"])
        if r["region_name"] != REGION or not 2016 <= year <= 2023:
            continue
        key = (year, r["oktmo_stable"])
        if key in seen or int(r["trained_through"]) >= year:
            raise ValueError("Ошибка разбиения ретроспективных данных")
        seen.add(key)
        err = abs(float(r["yield_t_ha"]) - float(r[model]))
        if math.isfinite(err):
            errors.append(err)
            years.add(year)
    if len(errors) < 30 or len(years) < 5:
        return None
    width = sorted(errors)[math.ceil(0.8 * len(errors)) - 1]
    verification = [
        abs(float(r["yield_t_ha"]) - float(r[model]))
        for r in test
        if r["region_name"] == REGION and 2024 <= int(r["year"]) <= 2025
    ]
    verification = [e for e in verification if math.isfinite(e)]
    return dict(
        width=width,
        calibration_n=len(errors),
        check_n=len(verification),
        covered=sum(e <= width for e in verification),
    )


def scenarios(band, forecast, area, price=None, total_cost=None):
    if band is None:
        return None
    width = Decimal(str(band["width"]))
    result = []
    for value in (max(Decimal(0), forecast - width), forecast, forecast + width):
        tons = value * area
        result.append(
            dict(
                yield_t_ha=value,
                tons=tons,
                profit=None if price is None else tons * price - total_cost,
            )
        )
    return dict(**band, scenarios=result)


class Calculators:
    def __init__(self, path, data):
        self.path = path
        self.bands = data.get("bands")
        self.forecasts = {
            (f["id"], f["category"], f["crop"]): f for f in data["forecast"]
        }
        self.run_id = data["manifest"]["run_id"]

    @lru_cache(maxsize=24)
    def band(self, category, crop, model):
        if self.bands is not None:
            return self.bands.get(category+"_"+crop)
        folder = self.path / f"{category}_{crop}"
        cv, test = folder / "cv_predictions.csv", folder / "test_predictions.csv"
        if not cv.is_file() or not test.is_file():
            return None
        return estimate_band(rows(cv), rows(test), model)

    def calculate(self, payload):
        if not isinstance(payload, dict):
            raise ValueError("Ожидается объект JSON")
        key = tuple(payload.get(k) for k in ("district", "category", "crop"))
        if not all(isinstance(v, str) for v in key) or key not in self.forecasts:
            raise ValueError("Для этого района, категории и культуры нет прогноза")
        f = self.forecasts[key]
        if f["prediction"] is None or f["prediction"] < 0:
            raise ValueError("Нет значения урожайности")
        with localcontext() as ctx:
            ctx.prec = 42
            area = amount(
                payload.get("area_ha"), "уборочную площадь больше нуля", 10**7, True
            )
            prediction = Decimal(str(f["prediction"]))
            history = None if f["history"] is None else Decimal(str(f["history"]))
            harvest = gross(area, prediction, history)
            price = money = None
            if payload.get("economics") is not None:
                econ = payload["economics"]
                if not isinstance(econ, dict):
                    raise ValueError("Ожидаются параметры экономики")
                price = amount(econ.get("price"), "цену за тонну", 10**9)
                cost = amount(econ.get("cost_ha"), "затраты на гектар", 10**9)
                extra = amount(econ.get("extra", 0), "дополнительные расходы", 10**12)
                money = economics(area, harvest["tons"], price, cost, extra)
            band = self.band(key[1], key[2], f["model"])
            interval = scenarios(
                band, prediction, area, price, money["total_cost"] if money else None
            )
            return dict(
                run_id=self.run_id,
                forecast=f,
                area_ha=area,
                harvest=harvest,
                economics=money,
                interval=interval,
            )

    def plan(self, payload):
        """One shared overhead, charged once. Crop comparisons exclude shared costs."""
        if not isinstance(payload, dict) or not isinstance(payload.get("crops"), dict):
            raise ValueError("Укажите посевы")
        if set(payload["crops"]) != {"potato", "wheat"}:
            raise ValueError("Нужны обе культуры")
        with localcontext() as ctx:
            ctx.prec = 42
            total = amount(payload.get("total"), "общую площадь", 10**7, True)
            fixed = amount(payload.get("fixed"), "общие расходы", 10**12)
            used = Decimal(0)
            output = {}
            for crop, item in payload["crops"].items():
                if not isinstance(item, dict):
                    raise ValueError("Проверьте параметры культуры")
                area = amount(item.get("area"), "площадь культуры", 10**7)
                used += area
                if used > total:
                    raise ValueError("Площадь культур превышает доступную площадь")
                key = (payload.get("district"), payload.get("category"), crop)
                if not all(isinstance(k, str) for k in key):
                    raise ValueError("Выберите район и категорию")
                if key not in self.forecasts and not area:
                    output[crop] = None
                    continue
                params = dict(
                    district=key[0],
                    category=key[1],
                    crop=crop,
                    area_ha=str(area or 1),
                    economics=dict(price=item.get("price"), cost_ha=item.get("cost")),
                )
                calc = self.calculate(params)
                econ = calc["economics"]
                profit_ha = econ["profit_ha"]
                scenarios_per_ha = None
                if calc["interval"]:
                    scenarios_per_ha = [
                        v["profit"] / (area or 1) for v in calc["interval"]["scenarios"]
                    ]
                output[crop] = dict(
                    area=area,
                    yield_t_ha=calc["forecast"]["prediction"],
                    tons=calc["harvest"]["tons"] if area else 0,
                    revenue=econ["revenue"] if area else 0,
                    cost=econ["total_cost"] if area else 0,
                    profit=profit_ha * area,
                    profit_ha=profit_ha,
                    roi=econ["roi_pct"],
                    price_min=econ["break_even_price"],
                    yield_min=econ["break_even_yield"],
                    scenarios=scenarios_per_ha,
                )
            if not used:
                raise ValueError("Отведите площадь хотя бы под одну культуру")
            crops = [c for c in output.values() if c]
            revenue = sum(c["revenue"] for c in crops)
            costs = sum(c["cost"] for c in crops) + fixed
            profit = revenue - costs
            scenario = None
            active = [c for c in crops if c["area"]]
            if all(c["scenarios"] for c in active):
                scenario = [
                    sum(c["scenarios"][i] * c["area"] for c in active) - fixed
                    for i in range(3)
                ]
            return dict(
                run_id=self.run_id,
                crops=output,
                used=used,
                free=total - used,
                revenue=revenue,
                costs=costs,
                profit=profit,
                profit_ha=profit / used,
                roi=100 * profit / costs if costs else None,
                scenarios=scenario,
            )

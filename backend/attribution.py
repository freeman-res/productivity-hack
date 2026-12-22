"""Exact Ridge terms for forecasts produced by the Series IV pipeline."""

import math


def describe(bundle):
    result = {}
    for name in ("direct_winter", "delta_winter"):
        scaler, reg = bundle[name].steps
        scaler, reg = scaler[1], reg[1]
        result[name] = dict(
            intercept=float(reg.intercept_),
            features={
                str(k): [float(a), float(b), float(c)]
                for k, a, b, c in zip(
                    scaler.feature_names_in_, scaler.mean_, scaler.scale_, reg.coef_
                )
            },
        )
    return result


def decompose(row, models):
    model = row["model"]
    h = float(row["history3"])
    prediction = float(row["predicted_t_ha"])
    if model == "history3":
        terms = {"history3": h}
    elif model in models:
        config = models[model]
        terms = {"intercept": config["intercept"]}
        if model == "delta_winter":
            terms["history3"] = h
        for key, (mean, scale, beta) in config["features"].items():
            value = h if key == "anchor" else float(row[key])
            terms[key] = (value - mean) / scale * beta
        if sum(terms.values()) < 0:
            terms["clamp"] = -sum(terms.values())
    else:
        return None
    if not math.isclose(sum(terms.values()), prediction, abs_tol=1e-8, rel_tol=1e-10):
        raise ValueError("Разложение не совпало с прогнозом")
    return terms

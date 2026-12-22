"""Manual export only for the user's own trusted model.joblib files."""

import json, sys
from pathlib import Path
import joblib

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from backend.attribution import describe, decompose
from backend.series import PAIRS, rows
from backend.server import serve
from backend.series import build


def main(folder):
    pending = {}
    for g, c in PAIRS:
        loc = folder / f"{g}_{c}"
        model = joblib.load(loc / "model.joblib")
        coeff = describe(model)
        for row in rows(loc / "forecast_2026.csv"):
            decompose(row, coeff)
        pending[loc] = coeff
    for loc, coeff in pending.items():
        (loc / "coefficients.json").write_text(
            json.dumps(coeff, allow_nan=False), encoding="utf-8"
        )
    serve(build(folder), path=folder)


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("Укажите каталог собственного завершённого запуска.")
    main(Path(sys.argv[1]).resolve())

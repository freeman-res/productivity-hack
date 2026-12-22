"""Prepare the offline viewer from a validated, complete Series IV run."""
import csv
import json
from series import PAIRS, REGION, ROOT, build, latest


def export(path):
    data = build(path)
    public = ROOT / "frontend/public/data"
    snapshot = ROOT / "backend/snapshot"
    snapshot.mkdir(exist_ok=True)
    for group, crop in PAIRS:
        task = f"{group}_{crop}"
        (snapshot / task).mkdir(exist_ok=True)
        for name in ("cv_predictions.csv", "test_predictions.csv"):
            with (path / task / name).open(encoding="utf-8-sig", newline="") as src, (
                snapshot / task / name
            ).open("w", encoding="utf-8-sig", newline="") as dst:
                reader = csv.DictReader(src)
                writer = csv.DictWriter(dst, fieldnames=reader.fieldnames)
                writer.writeheader()
                writer.writerows(r for r in reader if r["region_name"] == REGION)
    with (path / "metrics.csv").open(encoding="utf-8-sig", newline="") as src, (
        snapshot / "metrics.csv"
    ).open("w", encoding="utf-8-sig", newline="") as dst:
        reader = csv.DictReader(src)
        writer = csv.DictWriter(dst, fieldnames=reader.fieldnames)
        writer.writeheader()
        writer.writerows(r for r in reader if r["area"] == "Tula" and r["stage"] == "test")
    for name, table in data.items():
        (public / (name + ".json")).write_text(
            json.dumps(table, ensure_ascii=False, allow_nan=False), encoding="utf-8"
        )
    (snapshot / "run_id.txt").write_text(path.name, encoding="utf-8")
    print(path.name, data["manifest"]["counts"])


if __name__ == "__main__":
    path = latest()
    if not path:
        raise SystemExit("Завершите обучение всех шести задач")
    export(path)

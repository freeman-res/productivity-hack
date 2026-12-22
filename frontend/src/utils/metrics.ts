import type { Check, Mode } from "../data/types";

export function valid(value: unknown): value is number {
  return typeof value === "number" && Number.isFinite(value);
}

export function difference(
  a: number | null | undefined,
  b: number | null | undefined,
): number | null {
  return valid(a) && valid(b) ? a - b : null;
}

export function historyValue(row: Check, mode: Mode): number | null {
  return mode === "lag2" ? (row.lag2_history ?? null) : row.history;
}

export function absoluteError(
  prediction: number | null,
  actual: number | null,
): number | null {
  const delta = difference(prediction, actual);
  return delta === null ? null : Math.abs(delta);
}

export type MetricResult = {
  r2: number | null;
  mae: number | null;
  wape: number | null;
  areaMAE: number | null;
  count: number;
  areaCount: number;
};

export function calculateMetrics(rows: Check[], mode: Mode = "normal") {
  const paired = rows.filter(
    (row) =>
      valid(row.actual) &&
      valid(historyValue(row, mode)) &&
      valid(row.prediction),
  );

  function calculate(method: "history" | "prediction"): MetricResult {
    const mean = paired.reduce((s, row) => s + row.actual!, 0) / (paired.length || 1);
    const total = paired.reduce((s, row) => s + (row.actual! - mean) ** 2, 0);
    let residual = 0;
    let errorSum = 0;
    let factSum = 0;
    let weighted = 0;
    let areaSum = 0;
    let areaCount = 0;

    for (const row of paired) {
      const error = absoluteError(
        method === "history" ? historyValue(row, mode) : row.prediction,
        row.actual,
      )!;

      residual += error ** 2;
      errorSum += error;
      factSum += Math.abs(row.actual!);

      if (valid(row.area) && row.area > 0) {
        weighted += error * row.area;
        areaSum += row.area;
        areaCount++;
      }
    }

    return {
      r2: total > 0 && paired.some(row => row.actual !== paired[0].actual) ? 1 - residual / total : null,
      mae: paired.length ? errorSum / paired.length : null,
      wape: factSum > 0 ? (100 * errorSum) / factSum : null,
      areaMAE: areaSum > 0 ? weighted / areaSum : null,
      count: paired.length,
      areaCount,
    };
  }

  return {
    history: calculate("history"),
    prediction: calculate("prediction"),

    excludedActual: rows.filter((row) => !valid(row.actual)).length,

    excludedPrediction:
      rows.filter((row) => valid(row.actual)).length - paired.length,
  };
}

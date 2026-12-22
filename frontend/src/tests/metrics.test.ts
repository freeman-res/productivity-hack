import { describe, expect, it } from "vitest";

import type { Check } from "../data/types";

import { calculateMetrics, absoluteError } from "../utils/metrics";

function row(
  actual: number | null,
  history: number | null,
  prediction: number | null,
  area: number | null,
  lag2_history: number | null = 3,
): Check {
  return {
    id: "x",
    name: "Район",
    year: 2024,
    crop: "potato",
    category: "all",
    model: "history3",
    actual,
    history,
    prediction,
    area,
    lag2_history,
  };
}

describe("метрики прогноза", () => {
  it("вычисляет MAE, WAPE и взвешенную ошибку", () => {
    const result = calculateMetrics([row(10, 8, 11, 10), row(20, 24, 16, 30)]);

    expect(result.history.mae).toBe(3);
    expect(result.history.wape).toBeCloseTo(20);
    expect(result.history.areaMAE).toBe(3.5);

    expect(result.prediction.mae).toBe(2.5);
    expect(result.prediction.areaMAE).toBe(3.25);

    expect(result.history.count).toBe(2);
  });

  it("исключает null actual и отсутствующие парные прогнозы", () => {
    const result = calculateMetrics([
      row(null, 1, 3, 20),
      row(10, null, 4, 10),
      row(10, 11, 10, null),
    ]);

    expect(result.excludedActual).toBe(1);
    expect(result.excludedPrediction).toBe(1);
    expect(result.history.count).toBe(1);
    expect(result.history.areaMAE).toBeNull();
  });

  it("не выдаёт WAPE при нулевом знаменателе", () => {
    const result = calculateMetrics([row(0, 1, 2, 0)]);

    expect(result.history.wape).toBeNull();
  });

  it("пустая выборка не превращается в нулевую ошибку", () => {
    expect(calculateMetrics([]).history.mae).toBeNull();
  });

  it("Lag-2 использует только резервную историю", () => {
    expect(calculateMetrics([row(10, 8, 11, 1, 6)], "lag2").history.mae).toBe(
      4,
    );

    expect(
      calculateMetrics([row(10, 8, 11, 1, null)], "lag2").history.count,
    ).toBe(0);
  });

  it("абсолютная ошибка не заменяет null нулём", () => {
    expect(absoluteError(3, null)).toBeNull();
    expect(absoluteError(3, 5)).toBe(2);
  });
});
it("считает R² только при изменяющемся факте", () => {
  const values = [row(1,2,1,null), row(3,2,3,null)];
  expect(calculateMetrics(values).prediction.r2).toBe(1);
  expect(calculateMetrics(values).history.r2).toBe(0);
  expect(calculateMetrics([values[0]]).history.r2).toBeNull();
  expect(calculateMetrics([]).prediction.r2).toBeNull();
});

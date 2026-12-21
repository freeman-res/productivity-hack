import { describe, expect, it } from "vitest";
import { demoData } from "../data/demo";
import { rowsFor } from "../data/selectors";
import { groupCoordinates, intervalIndex, mapDomain, mapValue } from "../utils/mapScale";
const rows = rowsFor(demoData(), { crop: "wheat", category: "all" });
describe("шкала и группировка карты", () => {
  it("использует общий диапазон обоих методов", () => {
    const domain = mapDomain(rows, "history")!;
    expect(domain[0]).toBe(rows[0].forecast!.history);
    expect(domain[1]).toBe(rows[4].forecast!.prediction);
  });
  it("включает нижнюю границу и верхнюю только в последнем интервале", () => {
    expect([0, 1, 2, 3, 4].map((n) => intervalIndex(n, [0, 4]))).toEqual([0, 1, 2, 3, 3]);
    expect(intervalIndex(2, [2, 2])).toBe(0);
  });
  it("делает диапазон разницы симметричным и не подменяет пропуск нулём", () => {
    const domain = mapDomain(rows, "difference")!;
    expect(domain[0]).toBe(-domain[1]);
    expect(mapValue({ ...rows[0], forecast: undefined }, "difference")).toBeNull();
  });
  it("группирует совпадающие координаты и исключает отсутствующие", () => {
    const group = groupCoordinates([rows[0], { ...rows[1], place: { ...rows[1].place, lat: rows[0].place.lat, lon: rows[0].place.lon } }, { ...rows[2], place: { ...rows[2].place, lat: null } }]);
    expect(group).toHaveLength(1);
    expect(group[0]).toHaveLength(2);
  });
});
it("отделяет шкалу факта от прогноза", () => {
  const past = [{...rows[0], actual: null}, {...rows[1], actual: 7}];
  expect(mapDomain(past, "actual")).toEqual([7,7]);
  expect(mapValue(past[0], "actual")).toBeNull();
});

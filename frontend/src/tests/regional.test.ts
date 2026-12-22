import { expect, it } from "vitest";
import { demoData } from "../data/demo";
import { rowsFor } from "../data/selectors";
import { mean, regionalRows } from "../utils/regional";
import { mapDomain, mapValue } from "../utils/mapScale";

const scope = {crop: "potato", category: "all"} as const;
it("сравнивает с предыдущим годом и не подставляет прогноз вместо пропуска", () => {
  const d = demoData();
  const base = rowsFor(d, scope);
  const old = regionalRows(base,d,scope,2023);
  expect(old[2].actual).toBeNull();
  expect(old[2].change).toBeNull();
  expect(old[0].spread).toBeNull();
  expect(mean([])).toBeNull();
  const now = regionalRows(base,d,scope,2026);
  expect(mapValue(now[0],"change")).toBe(base[0].forecast!.prediction! - base[0].actual!);
  const [lo,hi] = mapDomain(now,"change")!;
  expect(lo).toBe(-hi);
});
it("учитывает наблюдаемые годы без заполнения разрывов", () => {
  const d = demoData();
  const base = rowsFor(d,scope);
  const id = base[0].place.id;
  d.actuals = [2, null, 4, null, 6].map((actual,i)=>({...scope,id,actual,year:2021+i}));
  d.check = d.check.filter(c=>c.id!==id);
  const [r] = regionalRows(base,d,scope,2026);
  expect(mapValue(r,"spread")).toBeCloseTo(Math.sqrt(8/3));
  expect(mapValue(r,"error")).toBeNull();
});

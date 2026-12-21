import { describe, expect, it } from "vitest";
import { demoData } from "../data/demo";
import { rowsFor, sortRows } from "../data/selectors";

const rows = rowsFor(demoData(), { crop: "potato", category: "all" });
describe("сортировка таблицы муниципалитетов", () => {
  it("сортирует прогноз в обе стороны", () => {
    expect(sortRows(rows, "prediction", false)[0].place.id).toBe("demo-1");
    expect(sortRows(rows, "prediction", true)[0].place.id).toBe("demo-5");
  });
  it("оставляет отсутствующие значения в конце при любом направлении", () => {
    const mixed = [{ ...rows[0], forecast: undefined }, rows[1], rows[2]];
    expect(sortRows(mixed, "history", false).at(-1)?.place.id).toBe("demo-1");
    expect(sortRows(mixed, "history", true).at(-1)?.place.id).toBe("demo-1");
  });
});

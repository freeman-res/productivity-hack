import { describe, expect, it } from "vitest";
import { formatNumber } from "../utils/formatters";
describe("formatNumber", () => {
  it("отображает пропуски тире", () => expect(formatNumber(null)).toBe("—"));
  it("форматирует число с двумя знаками", () => expect(formatNumber(1.2)).toBe("1,20"));
  it("не показывает отрицательный ноль", () => expect(formatNumber(-0.001)).toBe("0,00"));
});

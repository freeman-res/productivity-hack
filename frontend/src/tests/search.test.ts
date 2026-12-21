import { expect, it } from "vitest";
import { matchesSearch } from "../utils/search";
it("игнорирует регистр, пробелы и различие ё/е", () => {
  expect(matchesSearch("Венёвский район", " ВЕНЕВСКИЙ ")).toBe(true);
  expect(matchesSearch("Венёвский район", "Тула")).toBe(false);
});

import { expect, it } from "vitest";
import { addDistrict } from "../utils/comparison";
it("не добавляет дубликаты и больше четырёх территорий", () => {
  expect(addDistrict(["1", "2"], "1")).toEqual(["1", "2"]);
  expect(addDistrict(["1", "2", "3", "4"], "5")).toEqual(["1", "2", "3", "4"]);
  expect(addDistrict(["1"], "2")).toEqual(["1", "2"]);
});

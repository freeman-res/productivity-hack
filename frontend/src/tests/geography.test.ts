/// <reference types="node" />
import { readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";

const regions = JSON.parse(readFileSync("public/maps/russia-regions.geojson", "utf8")) as {
  type: string;
  features: { properties: { shapeISO?: string }; geometry: { type: string; coordinates: unknown[] } }[];
};
describe("локальная географическая подложка", () => {
  it("содержит GeoJSON-полигоны и ровно одну Тульскую область", () => {
    expect(regions.type).toBe("FeatureCollection");
    expect(regions.features.length).toBeGreaterThan(70);
    expect(regions.features.filter((f) => f.properties.shapeISO === "RU-TUL")).toHaveLength(1);
    expect(regions.features.every((f) => ["Polygon", "MultiPolygon"].includes(f.geometry.type) && f.geometry.coordinates.length > 0)).toBe(true);
  });
});

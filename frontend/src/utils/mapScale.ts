import type { DistrictRow } from "../data/selectors";
import { difference, valid } from "./metrics";

export type MapMetric = "change" | "spread" | "error" | "actual" | "history" | "prediction" | "difference";
export const sequentialColors = ["#dbead4", "#b9cf9b", "#72986e", "#326b53"];
export const differenceColors = ["#9c554b", "#dab7aa", "#c9d9c3", "#326b53"];

export function signedMetric(metric: MapMetric) {
  return metric === "difference" || metric === "change";
}

export function mapValue(row: DistrictRow, metric: MapMetric): number | null {
  if (metric === "change" || metric === "spread" || metric === "error") return row[metric] ?? null;
  if (metric === "actual") return valid(row.actual) ? row.actual : null;
  const value = metric === "difference"
    ? difference(row.forecast?.prediction, row.forecast?.history)
    : row.forecast?.[metric];
  return valid(value) ? value : null;
}

export function mapDomain(rows: DistrictRow[], metric: MapMetric): [number, number] | null {
  const values = metric !== "history" && metric !== "prediction"
    ? rows.map((row) => mapValue(row, metric)).filter(valid)
    : rows.flatMap((row) => [row.forecast?.history, row.forecast?.prediction]).filter(valid);
  if (!values.length) return null;
  if (signedMetric(metric)) {
    const max = Math.max(...values.map(Math.abs));
    return [-max, max];
  }
  return [Math.min(...values), Math.max(...values)];
}

export function intervalIndex(value: number, domain: [number, number]): number {
  const [min, max] = domain;
  if (max === min) return 0;
  return Math.max(0, Math.min(3, Math.floor(((value - min) / (max - min)) * 4)));
}

export function groupCoordinates(rows: DistrictRow[]): DistrictRow[][] {
  const groups = new Map<string, DistrictRow[]>();
  for (const row of rows) {
    if (!valid(row.place.lat) || !valid(row.place.lon)) continue;
    const key = JSON.stringify([row.place.lat, row.place.lon]);
    const group = groups.get(key) ?? [];
    group.push(row);
    groups.set(key, group);
  }
  return [...groups.values()];
}

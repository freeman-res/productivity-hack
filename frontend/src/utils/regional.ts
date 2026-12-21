import type { DistrictRow, Scope } from "../data/selectors";
import type { DataBundle } from "../data/types";
import { valid, difference, absoluteError } from "./metrics";

export function mean(values: number[]) {
  return values.length ? values.reduce((a,b) => a+b, 0) / values.length : null;
}

export function regionalRows(rows: DistrictRow[], data: DataBundle, scope: Scope, year: number) {
  const match = (r: Scope) => r.crop === scope.crop && r.category === scope.category;
  const facts = data.actuals.filter(match);
  const tests = data.check.filter(match);
  return rows.map(row => {
    const local = facts.filter(a => a.id === row.place.id);
    const at = (y:number) => local.find(a => a.year === y)?.actual ?? null;
    const past = local.filter(a => a.year >= year-5 && a.year < year).map(a => a.actual).filter(valid);
    const avg = mean(past);
    const current = year === data.manifest.forecast_year ? row.forecast?.prediction : at(year);
    return {
      ...row, actual: year === data.manifest.forecast_year ? at(year-1) : at(year),
      change: difference(current, at(year-1)),
      spread: past.length >= 3 && avg !== null ? Math.sqrt(mean(past.map(v => (v-avg)**2))!) : null,
      error: mean(tests.filter(t => t.id === row.place.id).map(t => absoluteError(t.prediction,t.actual)).filter(valid)),
    };
  });
}

export function shortName(name: string) {
  return name.split(" муниципаль")[0].replace(/^(город |рабочий поселок )/, "");
}

import type {
  Actual,
  Category,
  Crop,
  DataBundle,
  Forecast,
  Place,
} from "./types";

import { difference } from "../utils/metrics";
import { matchesSearch } from "../utils/search";

export type Scope = {
  crop: Crop;
  category: Category;
};

export type DistrictRow = {
  place: Place;
  forecast: Forecast | undefined;
  actual: number | null;
  change?: number | null;
  spread?: number | null;
  error?: number | null;
};

export type SortKey =
  | "name"
  | "history"
  | "prediction"
  | "difference"
  | "actual";

export function actualAt(
  actuals: Actual[],
  id: string,
  year: number,
  scope: Scope,
) {
  return (
    actuals.find(
      (a) =>
        a.id === id &&
        a.year === year &&
        a.crop === scope.crop &&
        a.category === scope.category,
    )?.actual ?? null
  );
}

export function rowsFor(data: DataBundle, scope: Scope): DistrictRow[] {
  return data.places.map((place) => ({
    place,

    forecast: data.forecast.find(
      (f) =>
        f.id === place.id &&
        f.year === data.manifest.forecast_year &&
        f.crop === scope.crop &&
        f.category === scope.category,
    ),

    actual: actualAt(data.actuals, place.id, 2025, scope),
  }));
}

export function sortRows(
  rows: DistrictRow[],
  sort: SortKey,
  descending: boolean,
  query = "",
) {
  const filtered = rows.filter((r) => matchesSearch(r.place.name, query));

  function number(r: DistrictRow) {
    if (sort === "history") return r.forecast?.history;
    if (sort === "prediction") return r.forecast?.prediction;

    if (sort === "difference") {
      return difference(r.forecast?.prediction, r.forecast?.history);
    }

    return r.actual;
  }

  return filtered.sort((a, b) => {
    if (sort === "name") {
      return (
        a.place.name.localeCompare(b.place.name, "ru") * (descending ? -1 : 1)
      );
    }

    const x = number(a);
    const y = number(b);

    if (x == null) return y == null ? 0 : 1;
    if (y == null) return -1;

    return (x - y) * (descending ? -1 : 1);
  });
}

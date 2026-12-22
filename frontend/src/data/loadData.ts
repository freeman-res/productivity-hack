import type { DataBundle } from "./types";

type RecordData = Record<string, unknown>;

const object = (v: unknown): v is RecordData =>
  !!v && typeof v === "object" && !Array.isArray(v);

const text = (v: unknown) => typeof v === "string" && v.length > 0;

const number = (v: unknown) => typeof v === "number" && Number.isFinite(v);

const nullable = (v: unknown) => v === null || number(v);

function scope(row: RecordData) {
  return (
    text(row.id) &&
    ["potato", "wheat"].includes(String(row.crop)) &&
    ["all", "org", "farm"].includes(String(row.category)) &&
    Number.isInteger(row.year)
  );
}

function validateRows(
  value: unknown,
  filename: string,
  validate: (row: RecordData) => boolean,
) {
  if (!Array.isArray(value)) {
    throw new Error(filename + ": ожидается JSON-массив");
  }

  for (const [index, row] of value.entries()) {
    if (!object(row) || !validate(row)) {
      throw new Error(filename + ": неверная запись №" + (index + 1));
    }
  }
}

export async function loadData(signal?: AbortSignal, region = "TUL"): Promise<DataBundle> {
  const names = ["manifest", "places", "forecast", "actuals", "check"] as const;

  let regional: RecordData | undefined;
  if (region !== "TUL") {
    if (!/^[A-Z]{2,3}$/.test(region)) throw Error("Некорректный регион");
    const response = await fetch("/data/regions/"+region+".json", { signal });
    if (!response.ok) throw Error("Данные региона недоступны");
    regional = await response.json();
  }
  const values = regional ? names.map(name => regional![name]) : await Promise.all(
    names.map(async (name) => {
      const response = await fetch(
        `${import.meta.env.BASE_URL}data/${name}.json`,
        { signal },
      );

      if (!response.ok) {
        throw new Error(
          `Не удалось загрузить ${name}.json (${response.status})`,
        );
      }

      return response.json() as Promise<unknown>;
    }),
  );

  const [manifest, places, forecast, actuals, check] = values;

  if (
    !object(manifest) ||
    !Number.isInteger(manifest.forecast_year) ||
    !text(manifest.region)
  ) {
    throw new Error("manifest.json: неверный формат");
  }

  validateRows(
    places,
    "places.json",
    (r) => text(r.id) && text(r.name) && nullable(r.lat) && nullable(r.lon),
  );

  validateRows(
    forecast,
    "forecast.json",
    (r) =>
      scope(r) &&
      text(r.model) &&
      nullable(r.history) &&
      nullable(r.prediction) &&
      nullable(r.history_n) &&
      nullable(r.weather_n),
  );

  validateRows(actuals, "actuals.json", (r) => scope(r) && nullable(r.actual));

  validateRows(
    check,
    "check.json",
    (r) =>
      scope(r) &&
      text(r.name) &&
      nullable(r.actual) &&
      nullable(r.history) &&
      nullable(r.prediction) &&
      text(r.model) &&
      (r.area === undefined || nullable(r.area)) &&
      (r.lag2_history === undefined || nullable(r.lag2_history)),
  );

  return {
    manifest,
    places,
    forecast,
    actuals,
    check,
  } as unknown as DataBundle;
}

import type { DataBundle, Category, Crop } from "./types";

export function demoData(): DataBundle {
  const places = [
    { id: "demo-1", name: "Демо-район А", lat: 54.36, lon: 37.12 },
    { id: "demo-2", name: "Демо-район Б", lat: 54.01, lon: 38.22 },
    { id: "demo-3", name: "Демо-район В", lat: 53.57, lon: 37.58 },
    { id: "demo-4", name: "Демо-район Г", lat: 54.12, lon: 36.65 },
    { id: "demo-5", name: "Демо-район Д", lat: 53.87, lon: 38.72 },
  ];

  const result: DataBundle = {
    manifest: {
      run_id: "DEMO",
      generated_at: null,
      forecast_year: 2026,
      region: "Демонстрационные данные",
      schema_version: "demo",
      counts: {},
    },
    places,
    forecast: [],
    actuals: [],
    check: [],
  };

  const crops: Crop[] = ["potato", "wheat"];
  const categories: Category[] = ["all", "org", "farm"];

  for (const crop of crops) {
    for (const category of categories) {
      for (const [i, p] of places.entries()) {
        const base =
          (crop === "potato" ? 22 + i * 2 : 3 + i * 0.35) *
          (category === "org" ? 1.1 : category === "farm" ? 0.92 : 1);

        const delta = crop === "potato" ? -0.8 : 0.25;

        const model = crop === "potato" ? "history3" : "delta_winter";

        result.forecast.push({
          id: p.id,
          crop,
          category,
          year: 2026,
          model,
          history: base,
          prediction: model === "history3" ? base : base + delta,
          history_n: i === 2 ? 2 : 3,
          weather_n: i === 2 ? 4 : 5,
        });

        for (let year = 2021; year <= 2025; year++) {
          const actual =
            i === 2 && year === 2023 ? null : base + (year - 2024) * delta;

          result.actuals.push({
            id: p.id,
            crop,
            category,
            year,
            actual,
          });

          if (year >= 2024) {
            result.check.push({
              id: p.id,
              name: p.name,
              crop,
              category,
              year,
              actual: i === 4 && year === 2024 ? null : actual,
              history: base - delta,
              prediction: model === "history3" ? base - delta : base + delta / 2,
              model,
              area: 100 + i * 20,
              lag2_history: base - delta * 2,
            });
          }
        }
      }
    }
  }

  return result;
}

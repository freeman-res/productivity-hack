export type Category = "all" | "org" | "farm";
export type Crop = "potato" | "wheat";
export type Mode = "normal" | "lag2";

export interface Manifest {
  run_id: string | null;
  generated_at: string | null;
  forecast_year: number;
  region: string;
  schema_version: string | null;
  counts: Record<string, number>;
}

export interface Place {
  id: string;
  name: string;
  lat: number | null;
  lon: number | null;
}

export interface Forecast {
  terms?:Record<string,number>|null;
  weather?:WeatherRecord;
  id: string;
  category: Category;
  crop: Crop;
  year: number;
  model: string;
  history: number | null;
  prediction: number | null;
  history_n: number | null;
  weather_n: number | null;
}

export interface Actual {
  id: string;
  category: Category;
  crop: Crop;
  year: number;
  actual: number | null;
}

export interface Check {
  id: string;
  name: string;
  category: Category;
  crop: Crop;
  year: number;
  actual: number | null;
  history: number | null;
  prediction: number | null;
  model: string;
  area?: number | null;
  lag2_history?: number | null;
}

export interface DataBundle {
  manifest: Manifest;
  places: Place[];
  forecast: Forecast[];
  actuals: Actual[];
  check: Check[];
}

export const cropLabels: Record<Crop, string> = {
  potato: "Картофель",
  wheat: "Яровая пшеница",
};

export const categoryLabels: Record<Category, string> = {
  all: "Все хозяйства",
  org: "Сельхозорганизации",
  farm: "КФХ и ИП",
};

export interface WeatherRecord {
  station?:string;
  provider?:string;
  distance_km?:number;
  autumn_mm:number;
  winter_mm:number;
  frost_days:number;
  march_anomaly_c:number|null;
  march_years:number|null;
}

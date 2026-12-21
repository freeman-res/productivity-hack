import type { DataBundle } from "../data/types";
import type { DistrictRow, Scope, SortKey } from "../data/selectors";
import type { MapMetric } from "../utils/mapScale";
import { useState } from "react";

import { formatNumber } from "../utils/formatters";

import DistrictSearch from "../components/DistrictSearch";
import DistrictMap from "../components/DistrictMap";
import DistrictDetails from "../components/DistrictDetails";

export default function OverviewPage({
  data,
  scope,
  rows,
  mapRows,
  metric,
  onMetric,
  selected,
  onSelect,
  query,
  onQuery,
  sort,
  onSort,
  onAdd,
  onCheck,
  onExport,
}: {
  data: DataBundle;
  scope: Scope;
  rows: DistrictRow[];
  mapRows: DistrictRow[];
  metric: MapMetric;
  onMetric: (value: MapMetric) => void;
  selected: string | null;
  onSelect: (id: string | null) => void;
  query: string;
  onQuery: (s: string) => void;
  sort: SortKey;
  onSort: (s: SortKey) => void;
  onAdd: (id: string) => void;
  onCheck: () => void;
  onExport: () => void;
}) {
  const [mobileView, setMobileView] = useState<"map" | "list">("map");
  const place = data.places.find((p) => p.id === selected);

  const row = place
    ? {
        place,
        forecast: data.forecast.find(
          (f) =>
            f.id === place.id &&
            f.crop === scope.crop &&
            f.category === scope.category &&
            f.year === data.manifest.forecast_year,
        ),
        actual: null,
      }
    : null;

  return (
    <>
      <div className="page-heading">
        <div>
          <h1>Прогноз на {data.manifest.forecast_year} год</h1>

          <p>Средняя урожайность по муниципалитету, т/га</p>
        </div>

        <button className="button secondary" onClick={onExport}>
          Экспорт CSV
        </button>
      </div>

      <div className="overview-kpis" aria-label="Сводка по данным">
        <div><span className="kpi-icon" aria-hidden="true">◈</span><p>Территории в справочнике<strong>{mapRows.length}</strong></p></div>
        <div><span className="kpi-icon kpi-icon--green" aria-hidden="true">↗</span><p>Доступно прогнозов<strong>{mapRows.filter((item) => item.forecast && (item.forecast.history !== null || item.forecast.prediction !== null)).length}<small> из {mapRows.length}</small></strong></p></div>
        <div><span className="kpi-icon" aria-hidden="true">◷</span><p>Прогнозный сезон<strong>{data.manifest.forecast_year}<small> год</small></strong></p></div>
      </div>
      <div className="mobile-map-tabs" role="group" aria-label="Режим обзора">
        <button className="button secondary" type="button" aria-pressed={mobileView === "map"} onClick={() => setMobileView("map")}>Карта</button>
        <button className="button secondary" type="button" aria-pressed={mobileView === "list"} onClick={() => setMobileView("list")}>Список</button>
      </div>
      <div className="overview-grid">
        <div className={mobileView === "map" ? "overview-map" : "overview-map mobile-hidden"}>
          <DistrictMap rows={mapRows} selected={selected} onSelect={onSelect} query={query} scope={scope} metric={metric} onMetric={onMetric} />
        </div>

        <div className={mobileView === "list" || row ? "overview-list" : "overview-list mobile-hidden"}>
        {row ? (
          <DistrictDetails
            row={row}
            actuals={data.actuals.filter(
              (a) =>
                a.id === row.place.id &&
                a.crop === scope.crop &&
                a.category === scope.category,
            )}
            onBack={() => onSelect(null)}
            onAdd={() => onAdd(row.place.id)}
            onCheck={onCheck}
          />
        ) : (
          <section className="card">
            <h2>Муниципалитеты · {rows.length}</h2>

            <DistrictSearch value={query} onChange={onQuery} />

            <label className="control-label">
              Сортировка
              <select
                value={sort}
                onChange={(e) => onSort(e.target.value as SortKey)}
              >
                <option value="name">По названию (А–Я)</option>
                <option value="prediction">По прогнозу (убывание)</option>
                <option value="history">По истории (убывание)</option>
                <option value="difference">По разнице (убывание)</option>
                <option value="actual">По факту 2025 (убывание)</option>
              </select>
            </label>

            <div className="district-list-list">
              {rows.length ? (
                rows.map((r) => (
                  <button
                    className="district-row"
                    key={r.place.id}
                    onClick={() => onSelect(r.place.id)}
                  >
                    <span>{r.place.name}</span>

                    <strong>
                      {formatNumber(r.forecast?.prediction)} <small>т/га</small>
                    </strong>

                    <span aria-hidden="true">›</span>
                  </button>
                ))
              ) : (
                <p className="empty">Нет подходящих муниципалитетов</p>
              )}
            </div>
          </section>
        )}
        </div>
      </div>
    </>
  );
}

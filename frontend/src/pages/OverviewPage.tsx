import type { DataBundle } from "../data/types";
import type { DistrictRow, Scope, SortKey } from "../data/selectors";
import type { MapMetric } from "../utils/mapScale";
import { useState } from "react";

import { formatNumber, formatSigned } from "../utils/formatters";
import { difference } from "../utils/metrics";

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
  descending,
  onSort,
  onAdd,
  onAddDirect,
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
  descending: boolean;
  onSort: (s: SortKey) => void;
  onAdd: (id: string) => void;
  onAddDirect: (id: string) => void;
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
        {row && (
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
        )}
          <section className="card" hidden={!!row}>
            <h2>Муниципалитеты · {rows.length}</h2>

            <DistrictSearch value={query} onChange={onQuery} />

            <div className="district-list-list table-scroll" tabIndex={0} aria-label="Таблица муниципалитетов">
              {rows.length ? <table className="overview-table">
                <thead><tr>
                  {([["name", "Муниципалитет"], ["history", "История, т/га"], ["prediction", "Прогноз, т/га"], ["difference", "Разница, т/га"]] as const).map(([key, label]) =>
                    <th key={key} scope="col" aria-sort={sort === key ? (descending ? "descending" : "ascending") : "none"}>
                      <button type="button" className="sort-button" onClick={() => onSort(key)}>{label} <span aria-hidden="true">{sort === key ? (descending ? "↓" : "↑") : "↕"}</span></button>
                    </th>)}
                  <th scope="col">Действие</th>
                </tr></thead>
                <tbody>{rows.map((r) => <tr key={r.place.id}>
                  <th scope="row"><button type="button" className="district-name" onClick={() => onSelect(r.place.id)}>{r.place.name}</button></th>
                  <td>{formatNumber(r.forecast?.history)}</td>
                  <td><strong>{formatNumber(r.forecast?.prediction)}</strong></td>
                  <td>{formatSigned(difference(r.forecast?.prediction, r.forecast?.history))}</td>
                  <td><button type="button" className="button secondary compare-add" onClick={() => onAddDirect(r.place.id)} aria-label={`В сравнение: ${r.place.name}`}>В сравнение</button></td>
                </tr>)}</tbody>
              </table> : <p className="empty">Ничего не найдено. {query && <button type="button" className="button secondary" onClick={() => onQuery("")}>Очистить поиск</button>}</p>}
            </div>
          </section>
        </div>
      </div>
    </>
  );
}

import type { DataBundle } from "../data/types";
import type { DistrictRow, Scope, SortKey } from "../data/selectors";
import type { MapMetric } from "../utils/mapScale";
import { useState } from "react";

import { formatNumber, formatSigned } from "../utils/formatters";
import { difference } from "../utils/metrics";

import DistrictSearch from "../components/DistrictSearch";
import RegionSummary from "../components/RegionSummary";
import Timeline from "../components/Timeline";
import DistrictMap from "../components/DistrictMap";
import DistrictDetails from "../components/DistrictDetails";

export default function OverviewPage({
  data, region,
  scope,
  rows,
  year,onYear,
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
  onCalculate,
  onCheck,
  onExport,
}: {
  data: DataBundle; region:string;
  scope: Scope;
  rows: DistrictRow[];
  year: number; onYear:(y:number,auto?:boolean)=>void;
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
  onCalculate: () => void;
  onCheck: () => void;
  onExport: () => void;
}) {
  const [mobileView, setMobileView] = useState<"map" | "list">("map");
  const historical = year !== data.manifest.forecast_year;
  function choose(id: string) {
    onSelect(id);
    if (window.matchMedia("(max-width:1099px)").matches) {
      setMobileView("list");
      requestAnimationFrame(() => document.querySelector(".overview-list")?.scrollIntoView({block:"start"}));
    }
  }


  const values=data.actuals.filter(a=>a.category===scope.category&&a.crop===scope.crop&&a.year>=2012&&a.year<=2025)
    .flatMap(a=>a.actual===null?[]:[a.actual]);
  const fixed:[number,number]|undefined=values.length?[Math.min(...values),Math.max(...values)]:undefined;
  const row = mapRows.find(r => r.place.id === selected);

  return (
    <>
      <div className="page-heading">
        <div>
          <h1>{historical ? "Урожайность за" : "Прогноз на"} {year} год</h1>

          <p>Средняя урожайность по муниципалитету, т/га</p>
        </div>

        <button className="button secondary" disabled={!rows.length} onClick={onExport}>
          Экспорт CSV
        </button>
      </div>

      <RegionSummary rows={mapRows} historical={historical} year={year} select={choose} />
      <div className="mobile-map-tabs" role="group" aria-label="Режим обзора">
        <button className="button secondary" type="button" aria-pressed={mobileView === "map"} onClick={() => {setMobileView("map"); onSelect(null)}}>Карта</button>
        <button className="button secondary" type="button" aria-pressed={mobileView === "list"} onClick={() => {setMobileView("list"); onSelect(null)}}>Список</button>
      </div>
      <div className="overview-grid">
        <div className={mobileView === "map" ? "overview-map" : "overview-map mobile-hidden"}>
          {fixed && !data.places[0]?.id.startsWith("demo-") && <Timeline year={year} onYear={onYear}/>}
          <DistrictMap region={region} fixed={historical?fixed:undefined} rows={mapRows} selected={selected} onSelect={choose} query={query} scope={scope} metric={historical ? "actual" : metric} onMetric={onMetric} />
        </div>

        <div className={mobileView === "list" || row ? "overview-list" : "overview-list mobile-hidden"}>
        {row && (
          <DistrictDetails
            task={scope.category+"_"+scope.crop}
            year={year}
            row={row}
            actuals={data.actuals.filter(
              (a) =>
                a.id === row.place.id &&
                a.crop === scope.crop &&
                a.category === scope.category,
            )}
            onCalculate={onCalculate}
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
                  {historical ? <><th>Муниципалитет</th><th><button className="sort-button" onClick={() => onSort("actual")}>Факт, т/га ↕</button></th></> : ([["name", "Муниципалитет"], ["history", "История, т/га"], ["prediction", "Прогноз, т/га"], ["difference", "Разница, т/га"]] as const).map(([key, label]) =>
                    <th key={key} scope="col" aria-sort={sort === key ? (descending ? "descending" : "ascending") : "none"}>
                      <button type="button" className="sort-button" onClick={() => onSort(key)}>{label} <span aria-hidden="true">{sort === key ? (descending ? "↓" : "↑") : "↕"}</span></button>
                    </th>)}
                  {!historical && <th scope="col">Действие</th>}
                </tr></thead>
                <tbody>{rows.map((r) => <tr key={r.place.id}>
                  <th scope="row"><button type="button" className="district-name" onClick={() => choose(r.place.id)}>{r.place.name}</button></th>
                  {historical ? <td>{formatNumber(r.actual)}</td> : <>
                  <td>{formatNumber(r.forecast?.history)}</td>
                  <td><strong>{formatNumber(r.forecast?.prediction)}</strong></td>
                  <td>{formatSigned(difference(r.forecast?.prediction, r.forecast?.history))}</td>
                  <td><button type="button" className="button secondary compare-add" onClick={() => onAddDirect(r.place.id)} aria-label={`В сравнение: ${r.place.name}`}>В сравнение</button></td></>}
                </tr>)}</tbody>
              </table> : <p className="empty">Ничего не найдено. {query && <button type="button" className="button secondary" onClick={() => onQuery("")}>Очистить поиск</button>}</p>}
            </div>
          </section>
        </div>
      </div>
    </>
  );
}

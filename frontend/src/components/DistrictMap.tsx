import { useState } from "react";
import type { DistrictRow } from "../data/selectors";
import type { Scope } from "../data/selectors";
import { formatNumber } from "../utils/formatters";
import { differenceColors, groupCoordinates, mapDomain, mapValue, sequentialColors } from "../utils/mapScale";
import type { MapMetric } from "../utils/mapScale";
import GeoMap from "./GeoMap";

const labels: Record<MapMetric, string> = {
  history: "По истории района", prediction: "Региональная модель", difference: "Разница методов",
};

export default function DistrictMap({ rows, selected, onSelect, query, scope, metric, onMetric }: {
  rows: DistrictRow[]; selected: string | null; onSelect: (id: string) => void;
  query: string; scope: Scope; metric: MapMetric; onMetric: (metric: MapMetric) => void;
}) {
  const [openGroup, setOpenGroup] = useState<string | null>(null);
  const groups = groupCoordinates(rows);
  const domain = mapDomain(rows, metric);
  const colors = metric === "difference" ? differenceColors : sequentialColors;
  const currentGroup = groups.find((group) => group.some((row) => row.place.id === openGroup));
  function choose(id: string) { setOpenGroup(null); onSelect(id); }
  return <section className="card" aria-label="Карта муниципалитетов">
    <h2>Карта муниципалитетов</h2>
    <label className="control-label">Показатель карты
      <select value={metric} onChange={(event) => onMetric(event.target.value as MapMetric)}>
        {(Object.keys(labels) as MapMetric[]).map((key) => <option key={key} value={key}>{labels[key]}</option>)}
      </select>
    </label>
    <p className="muted map-caption">Точки — муниципалитеты · границы регионов по данным 2017 года</p>
    <GeoMap rows={rows} metric={metric} scope={scope} selected={selected} query={query} onSelect={onSelect} onGroup={setOpenGroup} />
    {currentGroup && <div className="map-group" role="group" aria-label="Муниципалитеты в одной точке">
      <p>В этой точке несколько муниципалитетов. Выберите территорию:</p>
      {currentGroup.map((row) => <button className="button secondary" type="button" key={row.place.id} onClick={() => choose(row.place.id)}>
        {row.place.name} · {mapValue(row, metric) === null ? "Нет прогноза" : `${formatNumber(mapValue(row, metric))} т/га`}
      </button>)}
      <button type="button" className="button secondary" onClick={() => setOpenGroup(null)}>Закрыть список</button>
    </div>}
    <div className="map-legend" aria-label="Легенда карты">
      <strong>{metric === "difference" ? "Модель минус история, т/га" : `${labels[metric]}, т/га`}</strong>
      {!domain ? <p>Нет данных для шкалы</p> : domain[0] === domain[1]
        ? <p><span className="legend-swatch" style={{ background: metric === "difference" ? "#ecefe9" : colors[0] }} /> {metric === "difference" ? "Методы совпадают" : formatNumber(domain[0])}</p>
        : <ul>{colors.map((color, index) => {
          const lo = domain[0] + (domain[1] - domain[0]) * index / 4;
          const hi = domain[0] + (domain[1] - domain[0]) * (index + 1) / 4;
          return <li key={color}><span className="legend-swatch" style={{ background: color }} /> {formatNumber(lo)} ≤ x {index === 3 ? "≤" : "<"} {formatNumber(hi)}</li>;
        })}</ul>}
      {metric === "difference" && domain && domain[0] !== domain[1] && <p><span className="legend-swatch" style={{ background: "#ecefe9" }} /> Ноль — методы совпадают</p>}
      {groups.some((group) => group.length > 1) && <p><span className="legend-swatch" style={{ background: "#617368" }} /> Число внутри точки — количество муниципалитетов; значение группы не усредняется.</p>}
      <p><span className="legend-swatch legend-swatch--empty" /> Нет прогноза. Без координат: {rows.length - groups.reduce((sum, group) => sum + group.length, 0)}.</p>
    </div>
  </section>;
}

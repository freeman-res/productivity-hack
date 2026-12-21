import { useState } from "react";
import type { DistrictRow } from "../data/selectors";
import { categoryLabels, cropLabels } from "../data/types";
import type { Scope } from "../data/selectors";
import { formatNumber } from "../utils/formatters";
import { matchesSearch } from "../utils/search";
import { differenceColors, groupCoordinates, intervalIndex, mapDomain, mapValue, sequentialColors } from "../utils/mapScale";
import type { MapMetric } from "../utils/mapScale";

const labels: Record<MapMetric, string> = {
  history: "По истории района", prediction: "Региональная модель", difference: "Разница методов",
};

export default function DistrictMap({ rows, selected, onSelect, query, scope, metric, onMetric }: {
  rows: DistrictRow[]; selected: string | null; onSelect: (id: string) => void;
  query: string; scope: Scope; metric: MapMetric; onMetric: (metric: MapMetric) => void;
}) {
  const [openGroup, setOpenGroup] = useState<string | null>(null);
  const groups = groupCoordinates(rows);
  const xs = groups.map(([r]) => r.place.lon!);
  const ys = groups.map(([r]) => r.place.lat!);
  const minX = Math.min(...xs), maxX = Math.max(...xs), minY = Math.min(...ys), maxY = Math.max(...ys);
  const scale = Math.min(490 / Math.max((maxX - minX) * 0.6, 0.01), 290 / Math.max(maxY - minY, 0.01));
  const domain = mapDomain(rows, metric);
  const colors = metric === "difference" ? differenceColors : sequentialColors;
  const matching = (row: DistrictRow) => !query.trim() || matchesSearch(row.place.name, query);
  const currentGroup = groups.find((group) => group.some((row) => row.place.id === openGroup));
  function choose(id: string) { setOpenGroup(null); onSelect(id); }
  function pointColor(row: DistrictRow) {
    const value = mapValue(row, metric);
    if (value === null || !domain) return "white";
    if (metric === "difference" && value === 0) return "#ecefe9";
    return colors[intervalIndex(value, domain)];
  }
  return <section className="card" aria-label="Карта муниципалитетов">
    <h2>Карта муниципалитетов</h2>
    <label className="control-label">Показатель карты
      <select value={metric} onChange={(event) => onMetric(event.target.value as MapMetric)}>
        {(Object.keys(labels) as MapMetric[]).map((key) => <option key={key} value={key}>{labels[key]}</option>)}
      </select>
    </label>
    <p className="muted">Точки обозначают муниципалитеты. Положение условное; север сверху. Границы не показаны.</p>
    {groups.length === 0 ? <p className="map-placeholder__body">Нет координат для карты</p> :
      <svg viewBox="0 0 560 360" className="map-svg" role="group" aria-label="Расположение муниципалитетов">
        <rect width="560" height="360" rx="12" fill="#f1f5eb" />
        <text x="535" y="20" textAnchor="middle" fontSize="14" aria-hidden="true">С ↑</text>
        {groups.map((group) => {
          const row = group[0], x = 280 + (row.place.lon! - (maxX + minX) / 2) * 0.6 * scale;
          const y = 180 - (row.place.lat! - (maxY + minY) / 2) * scale;
          const isSelected = group.some((item) => item.place.id === selected);
          const isMatch = group.some(matching);
          const value = mapValue(row, metric);
          const title = group.length > 1
            ? `${group.length} муниципалитетов в одной точке: ${group.map((item) => item.place.name).join(", ")}`
            : `${row.place.name}, ${cropLabels[scope.crop]}, ${categoryLabels[scope.category]}, ${labels[metric]}: ${value === null ? "Нет прогноза" : `${formatNumber(value)} т/га`}`;
          const activate = () => group.length > 1 ? setOpenGroup(row.place.id) : choose(row.place.id);
          return <g key={row.place.id} role="button" tabIndex={0} aria-label={title}
            aria-expanded={group.length > 1 ? currentGroup === group : undefined}
            className="map-point" onClick={activate}
            onKeyDown={(event) => { if (event.key === "Enter" || event.key === " ") { event.preventDefault(); activate(); } }}>
            <title>{title}</title>
            {isSelected && <circle cx={x} cy={y} r="15" fill="none" stroke="#102d25" strokeWidth="2" />}
            <circle cx={x} cy={y} r={group.length > 1 ? 12 : 9}
              fill={group.length > 1 ? "#617368" : pointColor(row)}
              stroke={query.trim() && isMatch ? "#102d25" : value === null && group.length === 1 ? "#8c9395" : "white"}
              strokeWidth={query.trim() && isMatch ? 3 : 2} opacity={isMatch ? 1 : 0.45} />
            {group.length > 1
              ? <text x={x} y={y + 4} textAnchor="middle" fontSize="11" fill="white">{group.length}</text>
              : <text x={x + 12} y={y - 10} fontSize="10">{row.place.name.replace(" район", "")}</text>}
          </g>;
        })}
      </svg>}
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

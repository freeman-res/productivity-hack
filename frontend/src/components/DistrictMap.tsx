import { useState } from "react";
import type { DistrictRow } from "../data/selectors";
import type { Scope } from "../data/selectors";
import { formatNumber } from "../utils/formatters";
import { signedMetric, differenceColors, groupCoordinates, mapDomain, mapValue, sequentialColors } from "../utils/mapScale";
import type { MapMetric } from "../utils/mapScale";
import GeoMap from "./GeoMap";

const labels: Record<MapMetric, string> = {
  change: "К факту 2025 года", spread: "Изменчивость за 2021–2025", error: "MAE за 2024–2025",
  actual: "Фактическая урожайность", history: "По истории района", prediction: "Прогноз", difference: "Разница методов",
};

export default function DistrictMap({ region, fixed, rows, selected, onSelect, query, scope, metric, onMetric }: {
  region:string; fixed?: [number,number]; rows: DistrictRow[]; selected: string | null; onSelect: (id: string) => void;
  query: string; scope: Scope; metric: MapMetric; onMetric: (metric: MapMetric) => void;
}) {
  const [openGroup, setOpenGroup] = useState<string | null>(null);
  const groups = groupCoordinates(rows);
  const domain = fixed ?? mapDomain(rows, metric);
  const colors = signedMetric(metric) ? differenceColors : sequentialColors;
  const currentGroup = groups.find((group) => group.some((row) => row.place.id === openGroup));
  function choose(id: string) { setOpenGroup(null); onSelect(id); }
  return <section className="card" aria-label="Карта муниципалитетов">
    <h2>Карта муниципалитетов</h2>
    {metric !== "actual" && <label className="control-label">Показатель карты
      <select value={metric} onChange={(event) => onMetric(event.target.value as MapMetric)}>
        {(Object.keys(labels) as MapMetric[]).filter(key => key !== "actual").map((key) => <option key={key} value={key}>{labels[key]}</option>)}
      </select>
    </label>}
    <p className="muted map-caption">{metric === "spread" ? "Стандартное отклонение урожайности за пять лет. Нужно минимум три наблюдения." : metric === "error" ? "Средняя абсолютная ошибка по доступным наблюдениям за два сезона." : metric === "change" ? "Прогноз 2026 года минус фактическая урожайность 2025 года." : "Нажмите на район, чтобы открыть его историю и прогноз."}</p>
    <GeoMap region={region} fixed={domain??undefined} rows={rows} metric={metric} scope={scope} selected={selected} query={query} onSelect={onSelect} onGroup={setOpenGroup} />
    {currentGroup && <div className="map-group" role="group" aria-label="Муниципалитеты в одной точке">
      <p>В этой точке несколько муниципалитетов. Выберите территорию:</p>
      {currentGroup.map((row) => <button className="button secondary" type="button" key={row.place.id} onClick={() => choose(row.place.id)}>
        {row.place.name} · {mapValue(row, metric) === null ? "Нет данных" : `${formatNumber(mapValue(row, metric))} т/га`}
      </button>)}
      <button type="button" className="button secondary" onClick={() => setOpenGroup(null)}>Закрыть список</button>
    </div>}
    <div className="map-legend" aria-label="Легенда карты">
      {fixed && <p>Единая шкала за 2012–2025 годы</p>}
      <strong>{metric === "difference" ? "Модель минус история, т/га" : `${labels[metric]}, т/га`}</strong>
      {!domain ? <p>Нет данных для шкалы</p> : domain[0] === domain[1]
        ? <p><span className="legend-swatch" style={{ background: signedMetric(metric) ? "#ecefe9" : colors[0] }} /> {signedMetric(metric) ? "Нет разницы" : formatNumber(domain[0])}</p>
        : <ul>{colors.map((color, index) => {
          const lo = domain[0] + (domain[1] - domain[0]) * index / 4;
          const hi = domain[0] + (domain[1] - domain[0]) * (index + 1) / 4;
          return <li key={color}><span className="legend-swatch" style={{ background: color }} /> {formatNumber(lo)} ≤ x {index === 3 ? "≤" : "<"} {formatNumber(hi)}</li>;
        })}</ul>}
      {signedMetric(metric) && domain && domain[0] !== domain[1] && <p><span className="legend-swatch" style={{ background: "#ecefe9" }} /> Ноль — нет разницы</p>}
      {groups.some((group) => group.length > 1) && <p><span className="legend-swatch" style={{ background: "#617368" }} /> Число внутри точки — количество муниципалитетов; значение группы не усредняется.</p>}
      <p><span className="legend-swatch legend-swatch--empty" /> Нет данных за выбранный год.</p>
    </div>
  </section>;
}

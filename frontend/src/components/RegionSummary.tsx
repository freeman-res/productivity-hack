import type { DistrictRow } from "../data/selectors";
import { mapValue } from "../utils/mapScale";
import { valid } from "../utils/metrics";
import { mean, shortName } from "../utils/regional";
import { formatNumber, formatSigned } from "../utils/formatters";

export default function RegionSummary({ rows, year, historical, select }: {
  rows: DistrictRow[]; year:number; historical:boolean; select:(id:string)=>void;
}) {
  const values = rows.flatMap(r => {
    const value = mapValue(r, historical ? "actual" : "prediction");
    return valid(value) ? [{place:r.place, value}] : [];
  }).sort((a,b) => b.value-a.value);
  const changes = rows.map(r => r.change).filter(valid);
  const delta = mean(changes);
  const label = (n:number|null) => n === null ? "—" : formatNumber(n);
  return <section className="region-summary" aria-label="Сводка по региону">
    <article><span>Среднее по территориям</span>
      <strong>{label(mean(values.map(r=>r.value)))} <small>т/га</small></strong>
      <small>Без весов по площади · {values.length} из {rows.length}</small></article>
    <article><span>Изменение к {year-1} году</span>
      <strong>{formatSigned(delta)} <small>т/га</small></strong>
      <small>Сопоставимых территорий · {changes.length}</small></article>
    {([["Максимум",values[0]],["Минимум",values.at(-1)]] as const).map(([title,item]) =>
      <article key={title}><span>{title} · т/га</span>
        <strong>{label(item?.value ?? null)}</strong>
        {item ? <button onClick={()=>select(item.place.id)}>{shortName(item.place.name)} →</button> : <small>Нет данных</small>}
      </article>)}
  </section>;
}

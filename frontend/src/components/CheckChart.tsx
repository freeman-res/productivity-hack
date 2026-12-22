import { useId } from "react";
import type { Check, Mode } from "../data/types";
import { absoluteError, historyValue, valid } from "../utils/metrics";
import { formatNumber } from "../utils/formatters";

export default function CheckChart({ rows, mode }: { rows: Check[]; mode: Mode }) {
  const id = useId();
  if (!rows.length) return null;
  const ordered = [...rows].sort((a, b) => a.year - b.year);
  const max = Math.max(1, ...ordered.flatMap((r) => [r.actual, historyValue(r, mode), r.prediction]).filter(valid));
  const errors = ordered.flatMap((r) => [absoluteError(historyValue(r, mode), r.actual), absoluteError(r.prediction, r.actual)]).filter(valid);
  const worst = errors.length ? Math.max(...errors) : null;
  return <section className="card">
    <h2>Факт и прогнозы: {ordered[0].name}</h2>
    <p className="muted">Средняя урожайность по муниципалитету, т/га. Наибольшее отклонение отмечено в подписи сезона.</p>
    <svg className="chart check-chart" viewBox={`0 0 720 ${ordered.length * 100 + 30}`} role="img" aria-labelledby={id}>
      <title id={id}>Факт, история и прогноз по сезонам выбранного муниципалитета; точные значения приведены в таблице ниже</title>
      {ordered.map((row, i) => {
        const e1 = absoluteError(historyValue(row, mode), row.actual), e2 = absoluteError(row.prediction, row.actual);
        const isWorst = worst !== null && worst > 0 && (e1 === worst || e2 === worst);
        return <g key={`${row.id}-${row.year}-${i}`} transform={`translate(0 ${i * 100})`}>
          <text x="5" y="23" fontSize="15">{row.year}{isWorst ? " ★" : ""}</text>
          {[row.actual, historyValue(row, mode), row.prediction].map((value, n) => <g key={n}>
            {valid(value) && <rect x="115" y={n * 26 + 5} width={Math.max(0, value / max * 480)} height="18" rx="3" fill={["#8a9e93", "#b9cf9b", "#326b53"][n]} />}
            <text x={120 + (valid(value) ? Math.max(0, value / max * 480) : 0)} y={n * 26 + 19} fontSize="12">{formatNumber(value)}</text>
          </g>)}
        </g>;
      })}
    </svg>
    <p className="legend">■ Факт · <span style={{ color: "#8da767" }}>■ История</span> · <span style={{ color: "#326b53" }}>■ Прогноз</span> · ★ наибольшее отклонение</p>
  </section>;
}

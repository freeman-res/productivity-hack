import { useId, useState } from "react";
import { formatNumber } from "../utils/formatters";
import { valid } from "../utils/metrics";
import type { Forecast } from "../data/types";

export interface YieldPoint {
  year: number;
  value: number | null;
}

export default function YieldChart({
  items,
  forecast,
}: {
  items: YieldPoint[];
  forecast?: Forecast;
}) {
  const title = useId();

  const [period, setPeriod] = useState(5);
  const start = period ? 2026-period : Math.min(2021,...items.map(i=>i.year));
  const years = Array.from({length:2027-start}, (_,i)=>start+i);
  const rows = years.slice(0,-1).map((year) => ({
    year,
    value: items.find((r) => r.year === year)?.value ?? null,
  }));

  const values = [
    ...rows.map((r) => r.value),
    forecast?.history,
    forecast?.prediction,
  ].filter(valid);

  const max = Math.max(1, ...values) * 1.1;

  const x = (year: number) => 65 + (year - start) * 565 / rows.length;
  const y = (v: number) => 218 - (v / max) * 190;

  let connected = false;
  let path = "";

  for (const row of rows) {
    if (!valid(row.value)) {
      connected = false;
      continue;
    }

    path += `${connected ? "L" : "M"} ${x(row.year)} ${y(row.value)} `;
    connected = true;
  }

  return (
    <div className="stack-small">
      <h3>Урожайность по годам</h3>
      <div className="periods">{[5,10,0].map(n=><button key={n} aria-pressed={period===n} onClick={()=>setPeriod(n)}>{n ? n+" лет" : "Вся история"}</button>)}</div>

      <svg
        viewBox="0 0 690 258"
        className="chart"
        role="img"
        aria-labelledby={title}
      >
        <title id={title}>
          Фактическая урожайность {start}–2025 и прогнозы 2026, т/га
        </title>

        <rect x={x(2025.5)} y="12" width={680-x(2025.5)} height="208" fill="#f0f5eb" />

        {[0, 0.25, 0.5, 0.75, 1].map((t) => (
          <g key={t}>
            <line
              x1="54"
              x2="676"
              y1={y(max * t)}
              y2={y(max * t)}
              stroke="#dce3d8"
            />

            <text x="48" y={y(max * t) + 4} textAnchor="end" fontSize="12">
              {formatNumber(max * t, 1)}
            </text>
          </g>
        ))}

        <line
          x1={x(2025.5)}
          x2={x(2025.5)}
          y1="12"
          y2="218"
          stroke="#617368"
          strokeDasharray="5 4"
        />

        <path d={path} fill="none" stroke="#326b53" strokeWidth="3" />

        {valid(forecast?.prediction) && valid(rows.at(-1)?.value) &&
          <line x1={x(2025)} y1={y(rows.at(-1)!.value!)} x2={x(2026)} y2={y(forecast.prediction)}
            stroke="#b1742b" strokeWidth="3" strokeDasharray="5 5" />}
        {rows.map(
          (r) =>
            valid(r.value) && (
              <circle
                key={r.year}
                cx={x(r.year)}
                cy={y(r.value)}
                r="5"
                fill="#326b53"
              ><title>{r.year} · {formatNumber(r.value)} т/га</title></circle>
            ),
        )}

        {valid(forecast?.history) && (
          <rect
            x={x(2026) - 12}
            y={y(forecast.history) - 5}
            width="10"
            height="10"
            fill="#6d8848"
          />
        )}

        {forecast?.model !== "history3" && valid(forecast?.prediction) && (
          <path
            d={`M ${x(2026) + 7} ${y(forecast.prediction) - 7}
                l 7 7 -7 7 -7 -7 Z`}
            fill="#326b53"
          />
        )}

        {years.filter((year,i)=>year===2026 || (i % Math.ceil(rows.length/10) === 0 && (year<2025 || rows.length<=10))).map((year) => (
          <text
            key={year}
            x={x(year)}
            y="240"
            textAnchor="middle"
            fontSize="13"
          >
            {year}
          </text>
        ))}
      </svg>

      <p className="legend">
        ● Факт <span style={{ color: "#6d8848" }}>■ История</span>
        {forecast?.model !== "history3" && " ◆ Прогноз"}
      </p>

      <div className="table-scroll">
        <table>
          <thead>
            <tr>
              <th>Год</th>
              <th>Факт, т/га</th>
              <th>История, т/га</th>
              <th>Прогноз, т/га</th>
            </tr>
          </thead>

          <tbody>
            {rows.map((r) => (
              <tr key={r.year}>
                <th>{r.year}</th>
                <td>{formatNumber(r.value)}</td>
                <td>—</td>
                <td>—</td>
              </tr>
            ))}

            <tr>
              <th>2026</th>
              <td>—</td>
              <td>{formatNumber(forecast?.history)}</td>
              <td>{formatNumber(forecast?.prediction)}</td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>
  );
}

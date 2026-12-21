import { useId } from "react";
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

  const rows = [2021, 2022, 2023, 2024, 2025].map((year) => ({
    year,
    value: items.find((r) => r.year === year)?.value ?? null,
  }));

  const values = [
    ...rows.map((r) => r.value),
    forecast?.history,
    forecast?.prediction,
  ].filter(valid);

  const max = Math.max(1, ...values) * 1.1;

  const x = (year: number) => 56 + (year - 2021) * 112;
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

      <svg
        viewBox="0 0 690 258"
        className="chart"
        role="img"
        aria-labelledby={title}
      >
        <title id={title}>
          Фактическая урожайность 2021–2025 и прогнозы 2026, т/га
        </title>

        <rect x="560" y="12" width="120" height="208" fill="#f0f5eb" />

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
          x1="560"
          x2="560"
          y1="12"
          y2="218"
          stroke="#617368"
          strokeDasharray="5 4"
        />

        <path d={path} fill="none" stroke="#326b53" strokeWidth="3" />

        {rows.map(
          (r) =>
            valid(r.value) && (
              <circle
                key={r.year}
                cx={x(r.year)}
                cy={y(r.value)}
                r="5"
                fill="#326b53"
              />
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

        {[2021, 2022, 2023, 2024, 2025, 2026].map((year) => (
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

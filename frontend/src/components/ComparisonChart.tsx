import { useId } from "react";
import { formatNumber } from "../utils/formatters";
import { valid } from "../utils/metrics";

export interface ComparisonItem {
  id: string;
  name: string;
  history: number | null;
  prediction: number | null;
}

export default function ComparisonChart({
  items,
}: {
  items: ComparisonItem[];
}) {
  const id = useId();

  if (items.length < 2) {
    return (
      <p className="muted">Добавьте ещё один район для построения графика.</p>
    );
  }

  const max =
    Math.max(
      1,
      ...items.flatMap((i) => [i.history, i.prediction]).filter(valid),
    ) * 1.12;

  const width = (v: number) => Math.max(0, (v / max) * 440);

  const height = items.length * 74 + 42;

  return (
    <div>
      <svg
        className="chart"
        viewBox={`0 0 700 ${height}`}
        role="img"
        aria-labelledby={id}
      >
        <title id={id}>Парные прогнозы в единой шкале от нуля, т/га</title>

        {[0, 0.25, 0.5, 0.75, 1].map((t) => (
          <g key={t}>
            <line
              x1={190 + t * 440}
              x2={190 + t * 440}
              y1="4"
              y2={height - 30}
              stroke="#dce3d8"
            />

            <text
              x={190 + t * 440}
              y={height - 10}
              textAnchor="middle"
              fontSize="12"
            >
              {formatNumber(max * t, 1)}
            </text>
          </g>
        ))}

        {items.map((item, i) => (
          <g key={item.id}>
            <text x="8" y={i * 74 + 28} fontSize="13">
              {item.name.length > 24 ? item.name.slice(0, 23) + "…" : item.name}

              <title>{item.name}</title>
            </text>

            {[item.history, item.prediction].map((value, j) => (
              <g key={j}>
                {valid(value) && (
                  <rect
                    x="190"
                    y={i * 74 + 8 + j * 25}
                    width={width(value)}
                    height="20"
                    fill={j ? "#326b53" : "#b9cf9b"}
                    rx="3"
                  />
                )}

                <text
                  x={195 + (valid(value) ? width(value) : 0)}
                  y={i * 74 + 23 + j * 25}
                  fontSize="12"
                >
                  {formatNumber(value)}
                </text>
              </g>
            ))}
          </g>
        ))}
      </svg>

      <p className="legend">
        <span style={{ color: "#72986e" }}>■</span> История района{" "}
        <span style={{ color: "#326b53" }}>■</span> Прогноз
      </p>
    </div>
  );
}

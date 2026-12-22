import { useEffect, useState } from "react";
import type { Place } from "../data/types";
import { formatSigned } from "../utils/formatters";

type Archive = {
  march?: Record<string, Record<string, Record<string, number>>>;
  points?: Record<string, number[]>;
};

export default function Drought({
  place,
  year,
}: {
  place: Place;
  year: number;
}) {
  const [data, setData] = useState<Archive>({});
  useEffect(() => {
    const controller = new AbortController();
    fetch("/data/spei.json", { signal: controller.signal })
      .then((r) => (r.ok ? r.json() : {}))
      .then(setData)
      .catch(() => {});
    return () => controller.abort();
  }, []);
  const point = data.points?.[place.id];
  const series = data.march?.[place.id];
  if (!point || !series || point[0] !== place.lat || point[1] !== place.lon)
    return null;
  const years = Object.keys(series)
    .map(Number)
    .filter((y) => y <= year)
    .sort((a, b) => b - a);
  return (
    <details className="drought">
      <summary>Засуха · SPEI · март {years[0] ?? year}</summary>
      {!series[year] && <p>За март {year} года нет данных.</p>}
      {years.length > 0 && (
        <table>
          <thead>
            <tr>
              <th>Март</th>
              {[1, 3, 6, 12].map((w) => (
                <th key={w}>{w} мес.</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {years.slice(0, 5).map((y) => (
              <tr key={y}>
                <th scope="row">{y}</th>
                {[1, 3, 6, 12].map((w) => (
                  <td key={w}>{formatSigned(series[y][w])}</td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      )}
      <p className="muted">
        Каждый период заканчивается в марте. Минус означает более сухие условия,
        плюс — более влажные. Прочерк означает пропуск. Показаны последние
        доступные годы.
      </p>
      <p className="muted">
        SPEIbase · ближайшая ячейка к опорной точке муниципалитета. Справочные
        данные не участвуют в прогнозе.
      </p>
    </details>
  );
}

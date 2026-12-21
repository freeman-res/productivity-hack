import type { DistrictRow } from "../data/selectors";
import type { Actual } from "../data/types";

import { formatNumber, formatSigned } from "../utils/formatters";

import { difference } from "../utils/metrics";
import YieldChart from "./YieldChart";

export default function DistrictDetails({
  row,
  actuals,
  onBack,
  onAdd,
  onCheck,
}: {
  row: DistrictRow;
  actuals: Actual[];
  onBack: () => void;
  onAdd: () => void;
  onCheck: () => void;
}) {
  const f = row.forecast;

  return (
    <section className="card stack-small">
      <button className="button secondary" onClick={onBack}>
        ← К списку
      </button>

      <h2>{row.place.name}</h2>

      <p className="muted">Средняя урожайность по муниципалитету, т/га</p>

      {!f ? (
        <p className="notice">Прогноз для выбранной категории отсутствует.</p>
      ) : (
        <>
          <p>Прогноз на {f.year} год</p>

          {f.model === "history3" ? (
            <>
              <div className="big-number">
                {formatNumber(f.history ?? f.prediction)} <small>т/га</small>
              </div>

              <p>Расчёт по истории урожайности</p>
            </>
          ) : (
            <div className="forecast-pair">
              <div>
                <span>История района</span>
                <div className="big-number">{formatNumber(f.history)}</div>
              </div>

              <div>
                <span>Прогноз</span>
                <div className="big-number">{formatNumber(f.prediction)}</div>
              </div>

              <p>
                {formatSigned(difference(f.prediction, f.history))} т/га —
                разница методов (модель минус история)
              </p>
            </div>
          )}

          <div className="completeness">
            <span>
              {f.history_n == null
                ? "История: нет данных"
                : f.history_n < 3
                  ? `Неполная история — ${f.history_n} из 3 лет`
                  : `История: ${f.history_n} из 3 лет`}
            </span>

            <span>Погода: {f.weather_n ?? "—"} из 4 показателей</span>
          </div>

          {f.lag2_history != null && <p className="muted">Если данные за 2025 год задержатся — {formatNumber(f.lag2_history)} т/га по резервному расчёту.</p>}
          <details>
            <summary>Как получен прогноз</summary>

            <p>
              {f.model === "history3"
                ? "Среднее за три прошлых сезона при наличии минимум двух наблюдений. При нехватке истории используются прошлогоднее значение или медиана."
                : f.model === "delta_winter"
                  ? "Историческая основа дополнена оценкой влияния осенне-зимней погоды."
                  : "Метод указан в данных модели."}{" "}
              <code>{f.model}</code>
            </p>
          </details>
        </>
      )}

      <div className="actions">
        <button className="button" onClick={onAdd}>
          В сравнение
        </button>

        <button className="button secondary" onClick={onCheck}>
          Проверить на прошлых годах
        </button>
      </div>

      <YieldChart
        items={actuals.map((a) => ({
          year: a.year,
          value: a.actual,
        }))}
        forecast={f}
      />
    </section>
  );
}

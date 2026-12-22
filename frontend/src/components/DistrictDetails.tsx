import {Basis,Weather} from "./Weather";
import Drought from "./Drought";
import type { DistrictRow } from "../data/selectors";
import { useEffect, useState } from "react";
import type { Forecast, Actual } from "../data/types";

import { formatNumber, formatSigned } from "../utils/formatters";

import { difference } from "../utils/metrics";
import YieldChart from "./YieldChart";

function ForecastRange({ forecast }: { forecast: Forecast }) {
  const [message, setMessage] = useState("Рассчитываем диапазон…");
  const { id, crop, category } = forecast;
  useEffect(() => {
    const controller = new AbortController();
    fetch("/api/calculators", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ district: id, crop, category, area_ha: "1" }),
      signal: controller.signal,
    }).then(async response => {
      if (!response.ok) throw Error();
      const { interval } = await response.json();
      if (controller.signal.aborted) return;
      if (!interval) return setMessage("Недостаточно наблюдений для оценки диапазона.");
      const [low,,high] = interval.scenarios;
      setMessage(`Ориентировочный диапазон · ${formatNumber(low.yield_t_ha)}–${formatNumber(high.yield_t_ha)} т/га. По области в 2024–2025 годах в диапазон попали ${interval.covered} из ${interval.check_n} наблюдений. Это ориентир для муниципалитета.`);
    }).catch(() => {
      if (!controller.signal.aborted) setMessage("Диапазон недоступен. Проверьте подключение к серверу расчётов.");
    });
    return () => controller.abort();
  }, [id, crop, category]);
  return <p className="notice" role="status">{message}</p>;
}

export default function DistrictDetails({
  task,year,
  row,
  actuals,
  onCalculate,
  onBack,
  onAdd,
  onCheck,
}: {
  task:string; year: number;
  row: DistrictRow;
  actuals: Actual[];
  onCalculate: () => void;
  onBack: () => void;
  onAdd: () => void;
  onCheck: () => void;
}) {
  const f = row.forecast;
  const previous = actuals.find(a=>a.year===2025)?.actual;
  const shift = difference(f?.prediction, previous);

  return (
    <section className="card stack-small">
      <button className="button secondary" onClick={onBack}>
        ← К списку
      </button>

      <h2>{row.place.name}</h2>

      <p className="muted">Средняя урожайность по муниципалитету, т/га</p>

      {year !== 2026 && <p className="notice">Факт за {year} год · {row.actual === null ? "Нет данных" : formatNumber(row.actual) + " т/га"}</p>}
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

              <p>Использован прогноз по истории района</p>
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

          {shift !== null && <p className="insight">В 2025 году собрали {formatNumber(previous)} т/га.
            {" "}{Math.abs(shift)<0.005 ? "Прогноз совпадает с прошлогодним результатом до сотых." :
              `В 2026 году ожидается на ${formatNumber(Math.abs(shift))} т/га ${shift>0 ? "больше" : "меньше"}${previous && previous>0 ? " ("+formatSigned(100*shift/previous)+" %)" : ""}.`}
          </p>}
          {(row.spread != null || row.error != null) && year === 2026 &&
            <p className="muted">Стандартное отклонение за 2021–2025 годы · {formatNumber(row.spread)} т/га. Средняя абсолютная ошибка за 2024–2025 годы · {formatNumber(row.error)} т/га.</p>}
          <div className="completeness">
            <span>
              {f.history_n == null
                ? "История: нет данных"
                : f.history_n < 3
                  ? `Неполная история — ${f.history_n} из 3 лет`
                  : `История: ${f.history_n} из 3 лет`}
            </span>

            <span>Доступно погодных показателей: {f.weather_n ?? "—"} из 4</span>
          </div>

          {!f.id.startsWith("demo-") && f.prediction != null &&
            <ForecastRange key={[f.id, f.crop, f.category].join("-")} forecast={f} />}
          <details>
            <summary>Как получен прогноз</summary>
            <p>Урожайность за три предыдущих сезона, т/га</p>
            <p>{[3,2,1].map(n => {
              const y = f.year - n;
              return String(y) + " · " + formatNumber(actuals.find(a => a.year === y)?.actual);
            }).join("  /  ")}</p>

            <Basis f={f} actuals={actuals}/>
          </details>
        </>
      )}

      {!row.place.id.startsWith("demo-")&&<Weather task={task} id={row.place.id} year={year} f={f}/>}
      <Drought place={row.place} year={year} />
      <div className="actions">
        {f && !f.id.startsWith("demo-") && <button className="button" onClick={onCalculate}>Рассчитать сбор и доход</button>}
        <button className="button secondary" onClick={onAdd}>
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

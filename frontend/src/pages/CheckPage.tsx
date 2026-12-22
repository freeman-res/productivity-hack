import {WeatherCheck} from "../components/Weather";
import type { Check, Mode } from "../data/types";

import {
  calculateMetrics,
  absoluteError,
  historyValue,
  valid,
} from "../utils/metrics";

import { formatNumber } from "../utils/formatters";
import DistrictSearch from "../components/DistrictSearch";
import CheckChart from "../components/CheckChart";

export type Period = "both" | "2024" | "2025";

export default function CheckPage({
  scope, real, region,
  rows,
  detail,
  selectedId,
  selectedName,
  onClearDistrict,
  period,
  onPeriod,
  mode,
  onMode,
  lagAvailable,
  query,
  onQuery,
  sort,
  onSort,
  onExport,
}: {
  scope: { crop: string; category: string };
  real: boolean;
  region: string;
  rows: Check[];
  detail: Check[];
  selectedId: string | null;
  selectedName: string | null;
  onClearDistrict: () => void;
  period: Period;
  onPeriod: (v: Period) => void;
  mode: Mode;
  onMode: (v: Mode) => void;
  lagAvailable: boolean;
  query: string;
  onQuery: (v: string) => void;
  sort: string;
  onSort: (v: string) => void;
  onExport: () => void;
}) {
  const scores: Record<string, string>[] = real ? JSON.parse(document.querySelector<HTMLMetaElement>('meta[name="regional-scores"]')?.content ?? "[]") : [];
  const models = scores.filter(r => r.category === scope.category && r.crop === scope.crop && r.year === period);
  const m = calculateMetrics(rows, mode);

  return (
    <>
      <div className="page-heading">
        <div>
          <h1>Проверка прогноза</h1>
          <p>Ретроспективная проверка 2024–2025</p>
        </div>

        <button className="button secondary" disabled={!detail.length} onClick={onExport}>
          Экспорт CSV
        </button>
      </div>

      <div className="toolbar">
        <label className="control-label">
          Период
          <select
            value={period}
            onChange={(e) => onPeriod(e.target.value as Period)}
          >
            <option value="both">2024–2025</option>
            <option value="2024">2024</option>
            <option value="2025">2025</option>
          </select>
        </label>

        <label className="control-label">
          Режим
          <select value={mode} onChange={(e) => onMode(e.target.value as Mode)}>
            <option value="normal">Основной</option>

            <option value="lag2" disabled={!lagAvailable}>
              Lag-2
            </option>
          </select>
        </label>

        {!lagAvailable && (
          <p className="muted">Lag-2 недоступен: нет значений lag2_history.</p>
        )}
        {mode === "lag2" && (
          <p className="notice">В этом представлении история Lag-2 сопоставляется с прогнозом из обычного режима. Резервный прогноз модели не пересчитывается; контракт данных Lag-2 требует подтверждения.</p>
        )}
      </div>

      <div className="stack">
        <section className="card">
          <h2>Результаты · {region}</h2>

          <p className="muted">
            Для MAE и WAPE лучше меньшее значение. Чем ближе R² к единице, тем точнее прогноз. При постоянном факте R² не определён. Прогноз ({[...new Set(rows.map(r => r.model))].join(", ") || "нет данных"}) и история сопоставлены на общих
            наблюдениях.
          </p>

          <div className="metric-grid">
            {(["history", "prediction"] as const).map((key) => (
              <div className={"metric-panel" + (m.history.mae !== null && m.prediction.mae !== null && m[key].mae! < m[key === "history" ? "prediction" : "history"].mae! ? " metric-panel--best" : "")} key={key}>
                <h3>
                  {key === "history"
                    ? mode === "lag2"
                      ? "История Lag-2"
                      : "История района"
                    : "Прогноз"}
                </h3>
                {m.history.mae !== null && m.prediction.mae !== null && m[key].mae! < m[key === "history" ? "prediction" : "history"].mae! && <span className="metric-badge">Меньше MAE</span>}

                <dl>
                  <div>
                    <dt>MAE, т/га</dt>
                    <dd>{formatNumber(m[key].mae, 3)}</dd>
                  </div>

                  <div>
                    <dt>WAPE, %</dt>
                    <dd>{formatNumber(m[key].wape)}</dd>
                  </div>

                  <div>
                    <dt>R²</dt>
                    <dd>{formatNumber(m[key].r2, 3)}</dd>
                  </div>
                  <div>
                    <dt>MAE по площади, т/га</dt>
                    <dd>{formatNumber(m[key].areaMAE, 3)}</dd>
                  </div>

                  <div>
                    <dt>Наблюдений</dt>
                    <dd>{m[key].count}</dd>
                  </div>
                </dl>

                <p className="muted">
                  С положительной площадью: {m[key].areaCount}
                </p>
              </div>
            ))}
          </div>

          <p>
            Исключено без факта: {m.excludedActual}. Без пары прогнозов:{" "}
            {m.excludedPrediction}.
          </p>
        </section>

        {!!models.length && mode === "normal" && <section className="card">
          <h2>Сравнение моделей по региону</h2>
          <div className="table-scroll"><table>
            <thead><tr><th>Метод</th><th>MAE, т/га</th><th>WAPE, %</th><th>Наблюдений</th></tr></thead>
            <tbody>{models.map(r => <tr key={r.model}>
              <th>{r.model === "history3" ? "История района" : r.model === "direct_winter" ? "Прямая регрессия" : "Поправка по погоде"}{r.selected === "True" && " · выбран"}</th>
              <td>{formatNumber(Number(r.MAE), 3)}</td><td>{formatNumber(Number(r.WAPE_pct))}</td><td>{r.n}</td>
            </tr>)}</tbody>
          </table></div>
          <p className="muted">Метод выбран по данным 2016–2023 годов до проверки на сезонах 2024–2025.</p>
        </section>}
        {real && mode==="normal" && <WeatherCheck task={scope.category+"_"+scope.crop} period={period}/>}
        <CheckChart rows={detail.filter((row) => row.id === selectedId)} mode={mode} />

        <section className="card">
          <h2>Детализация по муниципалитетам</h2>
          {selectedId && <p className="notice">Выбран район: {selectedName ?? selectedId}. Сводка выше относится ко всему региону. <button className="button secondary" type="button" onClick={onClearDistrict}>Показать все районы</button></p>}

          <div className="toolbar">
            <DistrictSearch value={query} onChange={onQuery} />

            <label className="control-label">
              Сортировка
              <select value={sort} onChange={(e) => onSort(e.target.value)}>
                <option value="year">Год, название</option>
                <option value="name">Название, год</option>
                <option value="error-history">Ошибка истории (убывание)</option>
                <option value="error-prediction">Ошибка прогноза (убывание)</option>
              </select>
            </label>
          </div>

          <div className="table-scroll">
            <table>
              <thead>
                <tr>
                  {[
                    "Год",
                    "Муниципалитет",
                    "Факт, т/га",
                    "История, т/га",
                    "Прогноз, т/га",
                    "Ошибка истории, т/га",
                    "Ошибка прогноза, т/га",
                    "Ближе к факту",
                  ].map((h) => (
                    <th key={h}>{h}</th>
                  ))}
                </tr>
              </thead>

              <tbody>
                {detail
                  .filter((r) => valid(r.actual))
                  .map((r, i) => {
                    const a = absoluteError(historyValue(r, mode), r.actual);

                    const b = absoluteError(r.prediction, r.actual);
                    const tie = a !== null && b !== null && formatNumber(a) === formatNumber(b);

                    return (
                      <tr key={r.id + ":" + r.year + ":" + i}>
                        <td>{r.year}</td>
                        <th>{r.name}</th>

                        <td>{formatNumber(r.actual)}</td>

                        <td>{formatNumber(historyValue(r, mode))}</td>

                        <td>{formatNumber(r.prediction)}</td>

                        <td
                          className={
                            !tie && a !== null && b !== null && a < b ? "best" : ""
                          }
                        >
                          {formatNumber(a)}
                        </td>

                        <td
                          className={
                            !tie && a !== null && b !== null && b < a ? "best" : ""
                          }
                        >
                          {formatNumber(b)}
                        </td>
                        <td>{a === null || b === null ? "Нет данных" : tie ? "Одинаково с указанной точностью" : a < b ? "История района" : "Прогноз"}</td>
                      </tr>
                    );
                  })}
              </tbody>
            </table>
          </div>

          {!detail.length && (
            <p className="empty">Нет наблюдений по выбранным параметрам.</p>
          )}
        </section>
      </div>
    </>
  );
}

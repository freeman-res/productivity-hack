import { useState } from "react";

import type { DistrictRow } from "../data/selectors";
import DistrictSearch from "../components/DistrictSearch";
import ComparisonChart from "../components/ComparisonChart";

import { matchesSearch } from "../utils/search";

import { formatNumber, formatSigned } from "../utils/formatters";

import { difference } from "../utils/metrics";

export default function ComparisonPage({
  all,
  rows,
  onAdd,
  onRemove,
  onClear,
  onExport,
}: {
  all: DistrictRow[];
  rows: DistrictRow[];
  onAdd: (id: string) => void;
  onRemove: (id: string) => void;
  onClear: () => void;
  onExport: () => void;
}) {
  const [query, setQuery] = useState("");

  const options = all.filter(
    (r) =>
      !rows.some((s) => s.place.id === r.place.id) &&
      matchesSearch(r.place.name, query),
  );

  return (
    <>
      <div className="page-heading">
        <div>
          <h1>Сравнение муниципалитетов</h1>
          <p>Прогноз на 2026 год по муниципалитетам, т/га</p>
        </div>

        <button className="button secondary" disabled={!rows.length} onClick={onExport}>
          Экспорт CSV
        </button>
      </div>

      <div className="stack">
        <section className="card">
          <div className="section-header">
            <h2>Выбрано: {rows.length} из 4</h2>

            <button
              className="button secondary"
              onClick={onClear}
              disabled={!rows.length}
            >
              Очистить всё
            </button>
          </div>

          {rows.length > 0 && <div className="compare-cards" aria-label="Выбранные территории">
            {rows.map((row) => <article className="compare-card" key={row.place.id}>
              <div className="compare-card__top"><strong>{row.place.name}</strong>
                <button type="button" className="compare-card__remove" aria-label={"Убрать из карточек " + row.place.name} onClick={() => onRemove(row.place.id)}>×</button></div>
              <span>Прогноз, т/га</span><b>{formatNumber(row.forecast?.prediction)}</b>
              <small>История {formatNumber(row.forecast?.history)} · Разница {formatSigned(difference(row.forecast?.prediction, row.forecast?.history))}</small>
            </article>)}
          </div>}
          <DistrictSearch value={query} onChange={setQuery} />

          <div className="options">
            {options.map((r) => (
              <button
                className="button secondary"
                key={r.place.id}
                onClick={() => onAdd(r.place.id)}
              >
                + {r.place.name}
              </button>
            ))}
          </div>

          {rows.length < 2 && (
            <p className="notice">
              {rows.length
                ? "Добавьте ещё один район"
                : "Добавьте от двух до четырёх районов"}
            </p>
          )}

          <ComparisonChart
            items={rows.map((r) => ({
              id: r.place.id,
              name: r.place.name,
              history: r.forecast?.history ?? null,
              prediction: r.forecast?.prediction ?? null,
            }))}
          />
        </section>

        <section className="card">
          <h2>Сравнительная таблица</h2>

          <div className="table-scroll">
            <table>
              <thead>
                <tr>
                  {[
                    "Район",
                    "История, т/га",
                    "Прогноз, т/га",
                    "Разница, т/га",
                    "Факт 2025, т/га",
                    "Лет истории",
                    "",
                  ].map((h, i) => (
                    <th key={i}>{h}</th>
                  ))}
                </tr>
              </thead>

              <tbody>
                {rows.map((r) => (
                  <tr key={r.place.id}>
                    <th>{r.place.name}</th>

                    <td>{formatNumber(r.forecast?.history)}</td>

                    <td>{formatNumber(r.forecast?.prediction)}</td>

                    <td>
                      {formatSigned(
                        difference(r.forecast?.prediction, r.forecast?.history),
                      )}
                    </td>

                    <td>{formatNumber(r.actual)}</td>

                    <td>{r.forecast?.history_n ?? "—"}</td>

                    <td>
                      <button
                        className="button secondary"
                        onClick={() => onRemove(r.place.id)}
                        aria-label={"Удалить " + r.place.name}
                      >
                        Удалить
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      </div>
    </>
  );
}

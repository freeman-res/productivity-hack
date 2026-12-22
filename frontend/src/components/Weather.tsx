import { useEffect, useState } from "react";
import type { Forecast, Actual, WeatherRecord } from "../data/types";
import { formatNumber as n } from "../utils/formatters";

type Explanation = { prediction: number; terms: Record<string, number> };
interface Task {
  archive: Record<string, Record<string, WeatherRecord>>;
  forecast: Record<string, Explanation>;
  metrics: Record<string, Record<string, number>>;
  spei: Record<string, number>;
}
interface Audit {
  tasks?: Record<string, Task>;
  points?: Record<
    string,
    {
      name: string;
      code: string;
      km: number;
      cell: number[];
      years: Record<string, WeatherRecord>;
    }
  >;
}
let cache: Promise<Audit> | undefined;
function useAudit() {
  const [data, setData] = useState<Audit>({});
  useEffect(() => {
    cache ??= fetch("/data/audit.json")
      .then((r) => (r.ok ? r.json() : {}))
      .catch(() => ({}));
    cache.then(setData);
  }, []);
  return data;
}
const names: Record<string, string> = {
  history3: "История района",
  anchor: "История относительно среднего",
  intercept: "Свободный член",
  autumn_mm: "Осадки осенью",
  winter_mm: "Осадки зимой",
  march_anomaly_c: "Отклонение температуры марта",
  frost_days: "Морозные дни",
  clamp: "Ограничение снизу",
  correction: "Суммарная поправка",
};
function Terms({ prediction, terms }: Explanation) {
  return (
    <div className="effects">
      {Object.entries(terms).map(([k, v]) => (
        <div key={k}>
          <span>{names[k] ?? k}</span>
          <b className={v < 0 ? "negative" : ""}>
            {v > 0 ? "+" : ""}
            {n(v, 4)}
          </b>
        </div>
      ))}
      <div>
        <strong>Итого, т/га</strong>
        <strong>{n(prediction, 4)}</strong>
      </div>
    </div>
  );
}
export function Basis({ f, actuals }: { f: Forecast; actuals: Actual[] }) {
  const years = actuals.filter(
    (a) => a.year >= f.year - 3 && a.year < f.year && a.actual !== null,
  );
  const local =
    years.length >= 2 || (years.length === 1 && years[0].year === f.year - 1);
  if (f.prediction === null || f.history === null) return null;
  const terms: Record<string, number> = {};
  if (f.model === "history3" && local) {
    for (const a of years)
      terms[String(a.year) + " год"] = (a.actual ?? 0) / years.length;
  } else if (f.terms) Object.assign(terms, f.terms);
  else {
    terms.history3 = f.history;
    if (f.model !== "history3") terms.correction = f.prediction - f.history;
  }
  return (
    <>
      <p>
        {local
          ? "Окно истории — три предыдущих сезона."
          : "Недостаточно местных наблюдений. Взята резервная медиана."}{" "}
        {f.model === "history3"
          ? "Погодной поправки нет."
          : f.terms
            ? "Вклад каждого признака равен коэффициенту, умноженному на стандартизованное значение."
            : "В архиве сохранена только итоговая поправка. Для разбивки нужен исходный запуск с коэффициентами."}
      </p>
      <Terms terms={terms} prediction={f.prediction} />
      <p className="muted">
        Метод {f.model} · вклады показаны в т/га с округлением.
      </p>
    </>
  );
}
function Observations({ w, y }: { w: WeatherRecord; y: number }) {
  return (
    <>
      <div className="weather-values">
        <span>
          Осень, мм<b>{n(w.autumn_mm, 1)}</b>
        </span>
        <span>
          Зима, мм<b>{n(w.winter_mm, 1)}</b>
        </span>
        <span>
          Морозных дней<b>{n(w.frost_days, 0)}</b>
        </span>
        <span>
          Март, Δ °C<b>{n(w.march_anomaly_c, 2)}</b>
        </span>
      </div>
      <p className="muted">
        Сентябрь {y - 1} — март {y}. Морозные дни считаются за зиму. Март
        сравнивается с мартом за {y - 5}–{y - 1} годы. Полных сезонов для нормы
        — {w.march_years ?? "—"} из 5.
      </p>
    </>
  );
}
export function Weather({
  year,
  id,
  task,
  f,
}: {
  year: number;
  id: string;
  task: string;
  f?: Forecast;
}) {
  const data = useAudit();
  const point = data.points?.[id];
  const series = data.tasks?.[task];
  const ref = point?.years[year];
  const exp = series?.forecast[id];
  const original = year === 2026 ? f?.weather : series?.archive[id]?.[year];
  if (!original && !ref)
    return <p className="muted">За {year} год метеоданные не приложены.</p>;
  const prior = point?.years[year - 1];
  return (
    <section className="weather">
      <h3>Погода к 31 марта {year} года</h3>
      {original?.station && (
        <>
          <p>
            Точка Серии IV · {original.station} · {original.provider} ·{" "}
            {n(original.distance_km, 1)} км
          </p>
          <Observations w={original} y={year} />
        </>
      )}
      {point && ref && (
        <>
          <p>
            <b>Опорная станция · {point.name}</b> ({point.code}) ·{" "}
            {n(point.km, 1)} км
          </p>
          <p className="muted">
            Ближайшая из 11 точек GHCN. Для отдельного расчёта взята сетка ERA5
            у станции ({n(point.cell[0])}°, {n(point.cell[1])}°).
          </p>
          {!original?.station && year === 2026 && (
            <p className="muted">
              Исходная станция прогноза 2026 года в выгрузке не указана.
            </p>
          )}
          <Observations w={ref} y={year} />
          {prior && (
            <p>
              За осень и зиму выпало {n(ref.autumn_mm + ref.winter_mm, 1)} мм
              осадков. Сезоном ранее — {n(prior.autumn_mm + prior.winter_mm, 1)}{" "}
              мм.
            </p>
          )}
          {year === 2026 && exp && (
            <details>
              <summary>
                Отдельный расчёт ERA5 · {n(exp.prediction)} т/га
              </summary>
              <p>
                К истории района добавлена поправка по погоде. Ниже показан
                вклад каждого признака в т/га. Расчёт не меняет прогноз и
                калькуляторы.
              </p>
              <Terms {...exp} />
              <p className="muted">
                Вклад зависит от коэффициента и отклонения от среднего по
                обучающей выборке. Он не доказывает причинную связь.
              </p>
            </details>
          )}
        </>
      )}
    </section>
  );
}
export function WeatherCheck({
  task,
  period,
}: {
  task: string;
  period: string;
}) {
  const q = useAudit().tasks?.[task];
  if (!q) return null;
  const m = q.metrics[period],
    s = q.spei;
  const methods: [string, number, number][] = [
    ["История района", m.history3, m.history3],
    ["Серия IV · без погоды", m.delta_no_weather, m.history3],
    ["Серия IV · с погодой", m.delta_winter, m.delta_no_weather],
    ["Тульская область · без погоды", m.bias, m.history3],
    ["Тульская область · ERA5", m.reference, m.bias],
  ];
  return (
    <section className="card weather-check">
      <h2>Как погода меняет ошибку</h2>
      <p>
        Период {period === "both" ? "2024–2025" : period} · {m.n} наблюдений.
        Сравнение на одних и тех же муниципалитетах и годах. Чем меньше MAE, тем
        лучше.
      </p>
      <div className="table-scroll">
        <table>
          <thead>
            <tr>
              <th>Метод</th>
              <th>MAE, т/га</th>
              <th>Δ к истории</th>
              <th>Δ от погоды</th>
            </tr>
          </thead>
          <tbody>
            {methods.map(([name, v, b], i) => (
              <tr key={name}>
                <th>{name}</th>
                <td>{n(v, 4)}</td>
                <td>{i ? n(v - m.history3, 4) : "—"}</td>
                <td>{i === 2 || i === 4 ? n(v - b, 4) : "—"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="muted">
        Отрицательная разница означает снижение ошибки. Вариант без погоды
        добавляет к истории среднюю поправку. Для ERA5 модель обучена только по
        области, для Серии IV использован архивный расчёт. Обучение для этой
        проверки ограничено 2023 годом. Оценка ретроспективная.
      </p>
      <h3>Добавление индекса засухи · 2020–2023</h3>
      <p>
        По {s.n} наблюдениям MAE истории — {n(s.history3, 4)}, с ERA5 —{" "}
        {n(s.weather, 4)}, с ERA5 и SPEI — {n(s.extended, 4)} т/га. Изменение от
        SPEI составляет {n(s.extended - s.weather, 4)} т/га.
      </p>
      <p className="muted">
        Обучение на предыдущих годах, отдельный прогноз для каждого сезона.
        Взята версия SPEIbase 2.10. Это ретроспективный опыт. Доступность
        мартовских индексов на дату посевной не подтверждена.
      </p>
    </section>
  );
}

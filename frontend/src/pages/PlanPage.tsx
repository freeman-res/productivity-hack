import { useEffect, useState } from "react";
import type { Category, Crop, DataBundle } from "../data/types";
import { cropLabels, categoryLabels } from "../data/types";
import { formatNumber as fmt } from "../utils/formatters";
import { downloadCsv } from "../utils/exportCsv";

const crops: Crop[] = ["potato", "wheat"];
type Params = { area: string; price: string; cost: string };
export type PlanForm = {
  district: string;
  category: Category;
  total: string;
  fixed: string;
  crops: Record<Crop, Params>;
};
type Form = PlanForm;
type Part = {
  tons: number;
  yield_t_ha: number;
  revenue: number;
  cost: number;
  profit: number;
  profit_ha: number;
  roi: number | null;
  price_min: number | null;
  yield_min: number | null;
  scenarios: number[] | null;
};
type Result = {
  run_id: string;
  crops: Record<Crop, Part | null>;
  free: number;
  used: number;
  revenue: number;
  profit: number;
  costs: number;
  roi: number | null;
  profit_ha: number;
  scenarios: number[] | null;
};
type Saved = { name: string; form: Form; result: Result };
const metrics: [string, keyof Omit<Part, "scenarios">, number][] = [
  ["Урожайность, т/га", "yield_t_ha", 2],
  ["Сбор, т", "tons", 2],
  ["Выручка, ₽", "revenue", 0],
  ["Прямые затраты, ₽", "cost", 0],
  ["Прибыль, ₽", "profit", 0],
  ["Прибыль на гектар, ₽", "profit_ha", 0],
  ["Рентабельность, %", "roi", 1],
  ["Порог цены, ₽/т", "price_min", 2],
  ["Порог урожайности, т/га", "yield_min", 2],
];
function input(label: string, value: string, set: (v: string) => void) {
  return (
    <label className="control-label">
      {label}
      <input
        inputMode="decimal"
        maxLength={24}
        value={value}
        onChange={(e) => set(e.target.value)}
      />
    </label>
  );
}
const number = (s: string) => Number(s.replace(",", "."));
function restore(key: string): Saved[] {
  try {
    const a = JSON.parse(localStorage.getItem(key) ?? "[]");
    return Array.isArray(a)
      ? a.filter(
          (s) =>
            s?.result?.crops &&
            s.form?.crops?.potato &&
            s.form?.crops?.wheat &&
            typeof s.name === "string",
        )
      : [];
  } catch {
    return [];
  }
}
function csvName(s: string) {
  return /^[=+@\-\s]/.test(s) ? "'" + s : s;
}
export default function PlanPage({
  data,
  district,
  initialForm,
  category,
}: {
  data: DataBundle;
  district: string | null;
  initialForm?: PlanForm;
  category: Category;
}) {
  const available = (id: string, cat: Category, c: Crop) =>
    data.forecast.some(
      (f) =>
        f.id === id &&
        f.category === cat &&
        f.crop === c &&
        f.prediction != null,
    );
  const [form, setForm] = useState<Form>(() => {
    if (initialForm) return initialForm;
    const initial =
      data.places.find((p) => p.id === district) ??
      data.places.find((p) =>
        crops.every((c) => available(p.id, category, c)),
      ) ??
      data.places[0];
    return {
      district: initial.id,
      category,
      total: "100",
      fixed: "0",
      crops: {
        potato: {
          area: available(initial.id, category, "potato") ? "40" : "0",
          price: "15000",
          cost: "220000",
        },
        wheat: {
          area: available(initial.id, category, "wheat") ? "60" : "0",
          price: "14000",
          cost: "35000",
        },
      },
    };
  });
  const [response, setResponse] = useState<{
    form: Form;
    value?: Result;
    error?: string;
  }>();
  const key = "agro.plans.v1" + (data.manifest.region==="Тульская область" ? "" : "."+data.manifest.region);
  const [plans, setPlans] = useState<Saved[]>(()=>restore(key));
  const [name, setName] = useState("");
  const [message, setMessage] = useState("");
  const result = response?.form === form ? response.value : undefined;
  const place = (id: string) =>
    data.places.find((p) => p.id === id)?.name ?? id;
  const current = {
    name: name.trim() || "Вариант " + (plans.length + 1),
    form,
    result,
  };
  useEffect(() => {
    const controller = new AbortController();
    const timer = setTimeout(async () => {
      try {
        const r = await fetch("/api/plan", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(form),
          signal: controller.signal,
        });
        const v = await r.json();
        if (!r.ok) throw Error(v.error || "Ошибка расчёта");
        if (v.run_id !== data.manifest.run_id)
          throw Error("Версия изменилась. Обновите страницу.");
        if (!controller.signal.aborted) setResponse({ form, value: v });
      } catch (e) {
        if (!controller.signal.aborted)
          setResponse({
            form,
            error:
              e instanceof Error ? e.message : "Не удалось получить расчёт",
          });
      }
    }, 160);
    return () => {
      clearTimeout(timer);
      controller.abort();
    };
  }, [form, data.manifest.run_id]);
  function save(next: Saved[]) {
    setPlans(next);
    try {
      localStorage.setItem(key, JSON.stringify(next));
      setMessage("Список обновлён в этом браузере.");
    } catch {
      setMessage(
        "Память браузера недоступна. Скачайте CSV до закрытия страницы.",
      );
    }
  }
  function change(item: Partial<Form>) {
    setMessage("");
    setForm({ ...form, ...item });
  }
  function switchPlace(id: string, cat: Category) {
    const next = { ...form.crops };
    for (const c of crops)
      if (!available(id, cat, c)) next[c] = { ...next[c], area: "0" };
    change({ district: id, category: cat, crops: next });
  }
  function set(c: Crop, k: keyof Params, v: string) {
    change({ crops: { ...form.crops, [c]: { ...form.crops[c], [k]: v } } });
  }
  function exportPlans() {
    const rows = [
      ...plans,
      ...(result ? [{ ...current, name: "Текущий", result }] : []),
    ].map(({ name, form: f, result: r }) => ({
      Вариант: csvName(name),
      Запуск: r.run_id,
      Район: place(f.district),
      Категория: categoryLabels[f.category],
      Всего_га: number(f.total),
      Картофель_га: number(f.crops.potato.area),
      Пшеница_га: number(f.crops.wheat.area),
      Свободно_га: r.free,
      Картофель_цена: number(f.crops.potato.price),
      Картофель_затраты_га: number(f.crops.potato.cost),
      Пшеница_цена: number(f.crops.wheat.price),
      Пшеница_затраты_га: number(f.crops.wheat.cost),
      Картофель_т: r.crops.potato?.tons,
      Пшеница_т: r.crops.wheat?.tons,
      Общие_расходы: number(f.fixed),
      Выручка: r.revenue,
      Расходы: r.costs,
      Прибыль: r.profit,
      Рентабельность: r.roi,
    }));
    if (rows.length) downloadCsv("plans_2026.csv", Object.keys(rows[0]), rows);
  }
  const areas = crops.map((c) => number(form.crops[c].area));
  const total = number(form.total);
  const left = total - areas[0] - areas[1];
  const ok =
    Number.isFinite(left) &&
    total > 0 &&
    areas.every((v) => v >= 0) &&
    left >= -1e-8;
  return (
    <div className="plan stack">
      <div className="page-heading">
        <div>
          <h1>План хозяйства</h1>
          <p>Сезон 2026 · расчёт по прогнозу муниципалитета</p>
        </div>
        <div className="actions">
          <button
            className="button secondary"
            disabled={!result && !plans.length}
            onClick={exportPlans}
          >
            Экспорт CSV
          </button>
          <button
            className="button secondary"
            disabled={!result}
            onClick={() => window.print()}
          >
            Печать / PDF
          </button>
        </div>
      </div>
      <section className="plan-print">
        <strong>
          {place(form.district)} · {categoryLabels[form.category]}
        </strong>
        <p>
          Площадь {form.total} га · свободно {fmt(result?.free)} га · общие
          расходы {form.fixed} ₽ · запуск {data.manifest.run_id}
        </p>
        {crops.map((c) => (
          <p key={c}>
            {cropLabels[c]} · {form.crops[c].area} га · {form.crops[c].price}{" "}
            ₽/т · прямые затраты {form.crops[c].cost} ₽/га
          </p>
        ))}
        <p>
          Цены и затраты заданы пользователем или взяты из учебного примера.
        </p>
      </section>
      <div className="plan-grid">
        <section className="card plan-fields">
          <h2>Площадь и затраты</h2>
          <label className="control-label">
            Муниципалитет
            <select
              value={form.district}
              onChange={(e) => switchPlace(e.target.value, form.category)}
            >
              {data.places.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.name}
                </option>
              ))}
            </select>
          </label>
          <label className="control-label">
            Категория хозяйств
            <select
              value={form.category}
              onChange={(e) =>
                switchPlace(form.district, e.target.value as Category)
              }
            >
              {Object.entries(categoryLabels).map(([v, t]) => (
                <option key={v} value={v}>
                  {t}
                </option>
              ))}
            </select>
          </label>
          <div className="plan-line">
            {input("Всего, га", form.total, (v) => change({ total: v }))}
            {input("Общие расходы, ₽", form.fixed, (v) => change({ fixed: v }))}
          </div>
          {ok && (
            <>
              <div className="land-bar">
                {areas.map((a, i) => (
                  <span key={i} style={{ width: (100 * a) / total + "%" }} />
                ))}
              </div>
              <p className="muted">
                Занято {fmt(total - left)} га · свободно{" "}
                {fmt(Math.max(0, left))} га
              </p>
            </>
          )}
          {crops.map((c) => (
            <fieldset key={c} className={c}>
              <legend>{cropLabels[c]}</legend>
              {available(form.district, form.category, c) ? (
                <div className="plan-line">
                  {input("Площадь, га", form.crops[c].area, (v) =>
                    set(c, "area", v),
                  )}
                  {input("Цена, ₽/т", form.crops[c].price, (v) =>
                    set(c, "price", v),
                  )}
                  {input("Затраты, ₽/га", form.crops[c].cost, (v) =>
                    set(c, "cost", v),
                  )}
                </div>
              ) : (
                <p>Прогноза нет. Площадь этой культуры равна нулю.</p>
              )}
            </fieldset>
          ))}
          <p className="muted">
            Стартовые цены и расходы — учебный пример. Введите свои значения.
            Для каждой культуры укажите уборочную площадь.
          </p>
        </section>
        <div className="stack">
          {!result ? (
            <div className="notice" role="status">
              {response?.form === form ? response.error : "Расчёт…"}
            </div>
          ) : (
            <>
              <section className="totals">
                <div>
                  <span>Прибыль хозяйства</span>
                  <strong>{fmt(result.profit, 0)} ₽</strong>
                </div>
                <div>
                  <span>Рентабельность</span>
                  <strong>{fmt(result.roi, 1)} %</strong>
                </div>
                <div>
                  <span>Выручка</span>
                  <b>{fmt(result.revenue, 0)} ₽</b>
                </div>
                <div>
                  <span>Расходы</span>
                  <b>{fmt(result.costs, 0)} ₽</b>
                </div>
              </section>
              <section className="card">
                <h2>Сравнение культур</h2>
                <div className="table-scroll">
                  <table>
                    <thead>
                      <tr>
                        <th>Показатель</th>
                        <th>Картофель</th>
                        <th>Яровая пшеница</th>
                      </tr>
                    </thead>
                    <tbody>
                      {metrics.map(([label, field, digits]) => (
                        <tr key={field}>
                          <th>{label}</th>
                          {crops.map((c) => (
                            <td key={c}>
                              {fmt(result.crops[c]?.[field], digits)}
                            </td>
                          ))}
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
                <p className="muted">
                  Прибыль на гектар и пороги рассчитаны без общих затрат, в том
                  числе при нулевой площади. Общие расходы вычитаются один раз
                  из результата хозяйства. Прочерк означает отсутствие оценки.
                </p>
                {result.scenarios && (
                  <>
                    <h3>Сценарии прибыли, ₽</h3>
                    <div className="table-scroll">
                      <table>
                        <thead>
                          <tr>
                            <th>Расчёт</th>
                            <th>Нижний</th>
                            <th>Основной</th>
                            <th>Верхний</th>
                          </tr>
                        </thead>
                        <tbody>
                          {crops.map((c) => (
                            <tr key={c}>
                              <th>{cropLabels[c]}, ₽/га</th>
                              {[0, 1, 2].map((i) => (
                                <td key={i}>
                                  {fmt(result.crops[c]?.scenarios?.[i], 0)}
                                </td>
                              ))}
                            </tr>
                          ))}
                          <tr>
                            <th>Хозяйство, ₽</th>
                            {result.scenarios.map((v, i) => (
                              <td key={i}>{fmt(v, 0)}</td>
                            ))}
                          </tr>
                        </tbody>
                      </table>
                    </div>
                    <p className="muted">
                      Для обеих культур одновременно взяты нижняя или верхняя
                      границы из калькулятора. Это сценарии, вероятность
                      совместного исхода не оценивалась.
                    </p>
                  </>
                )}
              </section>
            </>
          )}
        </div>
      </div>
      <section
        className={"card saved-plans" + (!plans.length ? " no-plans" : "")}
      >
        <h2>Сравнение планов</h2>
        <div className="actions">
          <input
            placeholder={current.name}
            maxLength={50}
            aria-label="Название плана"
            value={name}
            onChange={(e) => setName(e.target.value)}
          />
          <button
            className="button"
            disabled={!result}
            onClick={() => {
              if (result) {
                save([...plans, { ...current, result }]);
                setName("");
              }
            }}
          >
            Сохранить вариант
          </button>
        </div>
        <p role="status" className="muted">
          {message ||
            "Варианты сохраняются в этом браузере по адресу приложения."}
        </p>
        {!!plans.length && (
          <div className="table-scroll">
            <table>
              <thead>
                <tr>
                  {[
                    "План",
                    "Картофель, га / т",
                    "Пшеница, га / т",
                    "Выручка, ₽",
                    "Расходы, ₽",
                    "Прибыль, ₽",
                    "Действия",
                  ].map((v) => (
                    <th key={v}>{v}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {plans.map((s, i) => (
                  <tr key={i}>
                    <th>
                      {s.name}
                      <small>
                        {place(s.form.district)} ·{" "}
                        {categoryLabels[s.form.category]}
                        {s.result.run_id !== data.manifest.run_id
                          ? " · другой запуск"
                          : ""}
                      </small>
                    </th>
                    {crops.map((c) => (
                      <td key={c}>
                        {s.form.crops[c].area} / {fmt(s.result.crops[c]?.tons)}
                      </td>
                    ))}
                    <td>{fmt(s.result.revenue, 0)}</td>
                    <td>{fmt(s.result.costs, 0)}</td>
                    <td>{fmt(s.result.profit, 0)}</td>
                    <td>
                      <button
                        className="button secondary"
                        onClick={() => {
                          setForm(s.form);
                          setName(s.name);
                          setMessage(
                            "Параметры восстановлены. Расчёт по текущей версии.",
                          );
                        }}
                      >
                        Открыть
                      </button>
                      <button
                        className="button secondary"
                        onClick={() => save(plans.filter((_, j) => j !== i))}
                      >
                        Удалить
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  );
}

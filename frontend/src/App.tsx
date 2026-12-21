import { useEffect, useRef, useState } from "react";

import Layout from "./components/Layout";

import { loadData } from "./data/loadData";
import { demoData } from "./data/demo";
import { rowsFor, sortRows } from "./data/selectors";

import type { SortKey, DistrictRow } from "./data/selectors";

import type { DataBundle, Category, Crop, Mode } from "./data/types";

import { cropLabels, categoryLabels } from "./data/types";

import { sections } from "./sections";
import type { Section } from "./sections";

import OverviewPage from "./pages/OverviewPage";
import ComparisonPage from "./pages/ComparisonPage";
import CheckPage from "./pages/CheckPage";
import type { Period } from "./pages/CheckPage";
import type { MapMetric } from "./utils/mapScale";
import AboutPage from "./pages/AboutPage";

import { addDistrict } from "./utils/comparison";

import {
  difference,
  absoluteError,
  historyValue,
  valid,
} from "./utils/metrics";

import { matchesSearch } from "./utils/search";
import { downloadCsv } from "./utils/exportCsv";

import "./App.css";

const demo = demoData();

function initial() {
  const p = new URLSearchParams(location.search);
  const tab = p.get("tab");

  return {
    section: sections.find((s) => s.id === tab)?.id ?? "overview",

    crop: p.get("crop") === "wheat" ? ("wheat" as const) : ("potato" as const),

    category:
      p.get("category") === "org"
        ? ("org" as const)
        : p.get("category") === "farm"
          ? ("farm" as const)
          : ("all" as const),

    selected: p.get("district"),
    checkDistrict: p.get("check_district"),

    ids: [
      ...new Set((p.get("compare") ?? "").split(",").filter(Boolean)),
    ].slice(0, 4),

    demo: p.get("demo") === "1",
    period: p.get("period") === "2024" ? ("2024" as const) : p.get("period") === "2025" ? ("2025" as const) : ("both" as const),
    mode: p.get("mode") === "lag2" ? ("lag2" as const) : ("normal" as const),
    metric: p.get("metric") === "prediction" ? ("prediction" as const) : p.get("metric") === "difference" ? ("difference" as const) : ("history" as const),
  };
}

export default function App() {
  const [start] = useState(initial);

  const [section, setSection] = useState<Section>(start.section);
  const [crop, setCrop] = useState<Crop>(start.crop);
  const [category, setCategory] = useState<Category>(start.category);

  const [selected, setSelected] = useState<string | null>(start.selected);

  const [ids, setIds] = useState<string[]>(start.ids);
  const [isDemo, setDemo] = useState(start.demo);

  const [query, setQuery] = useState("");
  const [sort, setSort] = useState<SortKey>("name");
  const [descending, setDescending] = useState(false);

  const [period, setPeriod] = useState<Period>(start.period);
  const [mode, setMode] = useState<Mode>(start.mode);
  const [metric, setMetric] = useState<MapMetric>(start.metric);
  const historyReady = useRef(false);
  const restoring = useRef(false);

  const [checkQuery, setCheckQuery] = useState("");
  const [checkDistrict, setCheckDistrict] = useState<string | null>(start.checkDistrict);
  const [checkSort, setCheckSort] = useState("year");

  const [message, setMessage] = useState("");

  const [real, setReal] = useState<DataBundle | null>(null);
  const [error, setError] = useState("");
  const [attempt, setAttempt] = useState(0);

  // Загрузка локальных JSON-файлов
  useEffect(() => {
    const controller = new AbortController();

    loadData(controller.signal)
      .then((result) => {
        if (!controller.signal.aborted) {
          setReal(result);
          setError("");
        }
      })
      .catch((reason: unknown) => {
        if (!controller.signal.aborted) {
          setError(
            reason instanceof Error ? reason.message : "Ошибка загрузки",
          );
        }
      });

    return () => controller.abort();
  }, [attempt]);

  // Сохранение состояния приложения в URL
  useEffect(() => {
    const p = new URLSearchParams({
      tab: section,
      crop,
      category,
      period,
      mode,
      metric,
    });

    if (selected) p.set("district", selected);
    if (checkDistrict) p.set("check_district", checkDistrict);
    if (ids.length) p.set("compare", ids.join(","));
    if (isDemo) p.set("demo", "1");

    const url = location.pathname + "?" + p.toString() + location.hash;
    if (restoring.current) {
      restoring.current = false;
    } else if (!historyReady.current) {
      history.replaceState(null, "", url);
    } else if (url !== location.pathname + location.search + location.hash) {
      history.pushState(null, "", url);
    }
    historyReady.current = true;
  }, [section, crop, category, selected, checkDistrict, ids, isDemo, period, mode, metric]);

  useEffect(() => {
    function restore() {
      const next = initial();
      restoring.current = true;
      setSection(next.section); setCrop(next.crop); setCategory(next.category);
      setSelected(next.selected); setIds(next.ids); setDemo(next.demo);
      setPeriod(next.period); setMode(next.mode); setMetric(next.metric);
      setCheckDistrict(next.checkDistrict);
    }
    window.addEventListener("popstate", restore);
    return () => window.removeEventListener("popstate", restore);
  }, []);

  const data = isDemo ? demo : real;
  const scope = { crop, category };

  const all = data ? rowsFor(data, scope) : [];

  const overview = sortRows(all, sort, descending, query);

  const compared = ids
    .map((id) => all.find((r) => r.place.id === id))
    .filter((r): r is DistrictRow => r !== undefined);

  const checkRows =
    data?.check.filter(
      (r) =>
        r.crop === crop &&
        r.category === category &&
        (period === "both"
          ? r.year === 2024 || r.year === 2025
          : r.year === Number(period)),
    ) ?? [];

  const lagAvailable = checkRows.some((r) => valid(r.lag2_history));

  const activeMode = lagAvailable ? mode : "normal";

  const detail = checkRows
    .filter((r) => valid(r.actual) && (!checkDistrict || r.id === checkDistrict) && matchesSearch(r.name, checkQuery))
    .sort((a, b) => {
      if (checkSort === "name") {
        return a.name.localeCompare(b.name, "ru") || a.year - b.year;
      }

      if (checkSort === "error-prediction" || checkSort === "error-history") {
        const value = (row: typeof a) => absoluteError(
          checkSort === "error-history" ? historyValue(row, activeMode) : row.prediction,
          row.actual,
        );
        return (
          (value(b) ?? -1) - (value(a) ?? -1)
        );
      }

      return a.year - b.year || a.name.localeCompare(b.name, "ru");
    });

  // Добавление района в сравнение
  function add(id: string, navigate = false) {
    if (ids.includes(id)) {
      setMessage("Район уже в сравнении.");

      if (navigate) {
        setSection("comparison");
      }

      return;
    }

    if (ids.length >= 4) {
      setMessage("Можно сравнить не более четырёх районов.");
      return;
    }

    setIds(addDistrict(ids, id));
    setMessage("");

    if (navigate) {
      setSection("comparison");
    }
  }

  // Сброс фильтров
  function reset() {
    setCrop("potato");
    setCategory("all");
    setSelected(null);
    setIds([]);
    setQuery("");
    setSort("name");
    setDescending(false);
    setPeriod("both");
    setMode("normal");
    setMetric("history");
    setCheckQuery("");
    setCheckDistrict(null);
    setCheckSort("year");
    setMessage("");
    setSection("overview");
  }

  // Экспорт CSV
  function exportData() {
    if (!data) return;

    const meta = (
      id: string,
      year: number,
      model: string | null,
      exportMode: Mode,
    ) => ({
      oktmo_stable: id,
      Категория: category,
      Культура: crop,
      Год: year,
      Режим: exportMode,
      model,
      run_id: data.manifest.run_id,
    });

    const common = [
      "oktmo_stable",
      "Категория",
      "Культура",
      "Год",
      "Режим",
      "model",
      "run_id",
      "Муниципалитет",
      "История, т/га",
      "Прогноз, т/га",
    ];

    const prefix = isDemo ? "demo_" : "";

    if (section === "check") {
      const rows = detail.map((r) => ({
        ...meta(r.id, r.year, r.model, activeMode),

        Муниципалитет: r.name,

        "История, т/га": historyValue(r, activeMode),

        "Прогноз, т/га": r.prediction,

        "Факт, т/га": r.actual,

        "Ошибка истории, т/га": absoluteError(
          historyValue(r, activeMode),
          r.actual,
        ),

        "Ошибка прогноза, т/га": absoluteError(r.prediction, r.actual),
      }));

      downloadCsv(
        prefix +
          `tula_${crop}_${category}_check_${period === "both" ? "2024-2025" : period}.csv`,
        [
          ...common,
          "Факт, т/га",
          "Ошибка истории, т/га",
          "Ошибка прогноза, т/га",
        ],
        rows,
      );
    } else {
      const rows = (section === "comparison" ? compared : overview).map(
        (r) => ({
          ...meta(
            r.place.id,
            data.manifest.forecast_year,
            r.forecast?.model ?? null,
            "normal",
          ),

          Муниципалитет: r.place.name,
          "История, т/га": r.forecast?.history,
          "Прогноз, т/га": r.forecast?.prediction,

          "Разница, т/га": difference(
            r.forecast?.prediction,
            r.forecast?.history,
          ),

          "Факт 2025, т/га": r.actual,
          "Лет истории": r.forecast?.history_n,
          "Сезонов погоды": r.forecast?.weather_n,
        }),
      );

      downloadCsv(
        prefix +
          `tula_${crop}_${category}_${data.manifest.forecast_year}${section === "comparison" ? "_compare" : ""}.csv`,
        [
          ...common,
          "Разница, т/га",
          "Факт 2025, т/га",
          "Лет истории",
          "Сезонов погоды",
        ],
        rows,
      );
    }
  }

  return (
    <Layout
      active={section}
      onChange={(s) => {
        setSection(s);
        setMessage("");
      }}
    >
      <div className="toolbar global-toolbar">
        <label className="control-label">
          Культура
          <select
            value={crop}
            onChange={(e) => setCrop(e.target.value as Crop)}
          >
            {Object.entries(cropLabels).map(([k, v]) => (
              <option key={k} value={k}>
                {v}
              </option>
            ))}
          </select>
        </label>

        <label className="control-label">
          Категория хозяйств
          <select
            value={category}
            onChange={(e) => setCategory(e.target.value as Category)}
          >
            {Object.entries(categoryLabels).map(([k, v]) => (
              <option key={k} value={k}>
                {v}
              </option>
            ))}
          </select>
        </label>

        <button className="button secondary" onClick={reset}>
          Сбросить
        </button>

        <button
          className="button secondary demo-switch"
          onClick={() => {
            setDemo(!isDemo);
            setSelected(null);
            setIds([]);
            setMessage("");
          }}
        >
          {isDemo ? "Вернуться к реальным данным" : "Открыть демо"}
        </button>
      </div>

      {isDemo && (
        <div className="notice demo-banner" role="status">
          <strong>ДЕМО · Синтетические данные.</strong> Не являются прогнозами
          Тульской области.
        </div>
      )}

      {!isDemo && real && !real.forecast.length && (
        <div className="notice">
          Реальные прогнозы ещё не подключены. Замените JSON в public/data или
          откройте демо.
        </div>
      )}

      {!data && !error && <p role="status">Загрузка данных…</p>}

      {!isDemo && error && (
        <div className="notice" role="alert">
          {error}{" "}
          <button
            className="button secondary"
            onClick={() => {
              setError("");
              setAttempt((n) => n + 1);
            }}
          >
            Повторить
          </button>
        </div>
      )}

      {message && (
        <div className="notice" role="alert">
          {message}{" "}
          <button className="button secondary" onClick={() => setMessage("")}>
            Закрыть
          </button>
        </div>
      )}

      {data && section === "overview" && (
        <OverviewPage
          data={data}
          scope={scope}
          rows={overview}
          mapRows={all}
          metric={metric}
          onMetric={setMetric}
          selected={selected}
          onSelect={setSelected}
          query={query}
          onQuery={setQuery}
          sort={sort}
          descending={descending}
          onSort={(value) => {
            if (value === sort) setDescending((current) => !current);
            else { setSort(value); setDescending(value !== "name"); }
          }}
          onAdd={(id) => add(id, true)}
          onAddDirect={(id) => add(id)}
          onCheck={() => {
            setCheckQuery("");
            setCheckDistrict(selected);
            setPeriod("both");
            setSection("check");
          }}
          onExport={exportData}
        />
      )}

      {data && section === "comparison" && (
        <ComparisonPage
          all={sortRows(all, "name", false)}
          rows={compared}
          onAdd={(id) => add(id)}
          onRemove={(id) => {
            setIds(ids.filter((x) => x !== id));
            setMessage("");
          }}
          onClear={() => {
            setIds([]);
            setMessage("");
          }}
          onExport={exportData}
        />
      )}

      {data && section === "check" && (
        <CheckPage
          rows={checkRows}
          detail={detail}
          selectedId={checkDistrict}
          selectedName={data.places.find((place) => place.id === checkDistrict)?.name ?? null}
          onClearDistrict={() => { setCheckDistrict(null); setCheckQuery(""); }}
          period={period}
          onPeriod={setPeriod}
          mode={activeMode}
          onMode={setMode}
          lagAvailable={lagAvailable}
          query={checkQuery}
          onQuery={setCheckQuery}
          sort={checkSort}
          onSort={setCheckSort}
          onExport={exportData}
        />
      )}

      {data && section === "about" && <AboutPage manifest={data.manifest} />}
    </Layout>
  );
}

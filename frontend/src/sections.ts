export const sections = [
  { id: "overview", label: "Обзор" },
  { id: "decisions", label: "Центр решений" },
  { id: "comparison", label: "Сравнение" },
  { id: "check", label: "Проверка прогноза" },
  { id: "calculators", label: "Калькуляторы" },
  { id: "about", label: "О методике" },
] as const;
export type Section = (typeof sections)[number]["id"];

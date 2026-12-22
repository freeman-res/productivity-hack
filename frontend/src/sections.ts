export const sections = [
  { id: "overview", label: "Обзор" },
  { id: "comparison", label: "Сравнение" },
  { id: "check", label: "Проверка прогноза" },
  { id: "calculators", label: "Калькуляторы" },
  { id: "decisions", label: "Центр решений" },
  { id: "plan", label: "План хозяйства" },
  { id: "about", label: "О методике" },
] as const;
export type Section = (typeof sections)[number]["id"];

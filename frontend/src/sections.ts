export const sections = [
  { id: "overview", label: "Обзор" },
  { id: "comparison", label: "Сравнение" },
  { id: "check", label: "Проверка прогноза" },
  { id: "about", label: "О данных" },
] as const;
export type Section = (typeof sections)[number]["id"];

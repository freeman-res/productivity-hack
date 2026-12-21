export function normalizeSearch(value: string): string {
  return value.normalize("NFKC").trim().toLocaleLowerCase("ru-RU").replaceAll("ё", "е");
}
export function matchesSearch(name: string, query: string): boolean {
  return normalizeSearch(name).includes(normalizeSearch(query));
}

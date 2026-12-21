export const MAX_COMPARISON = 4;
export function addDistrict(ids: string[], id: string): string[] {
  if (ids.includes(id) || ids.length >= MAX_COMPARISON) return ids;
  return [...ids, id];
}

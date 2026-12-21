export function formatNumber(
  value: number | null | undefined,
  digits = 2,
): string {
  if (value == null || !Number.isFinite(value)) {
    return "—";
  }

  const rounded = Number(value.toFixed(digits));

  return (Object.is(rounded, -0) ? 0 : rounded).toLocaleString("ru-RU", {
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
  });
}

export function formatSigned(value: number | null | undefined): string {
  if (value == null || !Number.isFinite(value)) {
    return "—";
  }

  return Number(value.toFixed(2)) > 0
    ? "+" + formatNumber(value)
    : formatNumber(value);
}

export type CsvCell = string | number | null | undefined;

export type CsvRow = Record<string, CsvCell>;

function cell(value: CsvCell): string {
  if (value == null) return "";

  const text =
    typeof value === "number"
      ? Number.isFinite(value)
        ? String(Object.is(value, -0) ? 0 : Number(value.toPrecision(15))).replace(".", ",")
        : ""
      : value;

  return /[;"\r\n]/.test(text) ? '"' + text.replaceAll('"', '""') + '"' : text;
}

export function makeCsv(headers: string[], rows: CsvRow[]): string {
  return (
    "\uFEFF" +
    [
      headers.map(cell).join(";"),
      ...rows.map((row) => headers.map((h) => cell(row[h])).join(";")),
    ].join("\r\n") +
    "\r\n"
  );
}

export function downloadCsv(
  filename: string,
  headers: string[],
  rows: CsvRow[],
) {
  const url = URL.createObjectURL(
    new Blob([makeCsv(headers, rows)], {
      type: "text/csv;charset=utf-8",
    }),
  );

  const link = document.createElement("a");

  link.href = url;
  link.download = filename;

  document.body.append(link);

  link.click();
  link.remove();

  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

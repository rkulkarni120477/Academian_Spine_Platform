import { triggerBrowserDownload } from "@/lib/export-download";
import { XLSX_CELL_LIMIT, XLSX_MIME, buildXlsx } from "@/lib/xlsx-writer";
import type { InputGeneratorResult } from "@/types/api";

export type InputGeneratorExportFormat = "csv" | "xlsx";

const FORMULA_PREFIXES = new Set(["=", "+", "-", "@"]);

export const INPUT_GENERATOR_HEADERS = ["Field", "Value", "Description"];

export function inputGeneratorRows(result: InputGeneratorResult): string[][] {
  return [
    INPUT_GENERATOR_HEADERS,
    ...Object.entries(result.input).map(([field, value]) => [
      field,
      value ?? "",
      result.field_descriptions[field] ?? "",
    ]),
  ];
}

export function csvCell(value: string | null | undefined): string {
  const text = value ?? "";
  const safe = text && FORMULA_PREFIXES.has(text[0]) ? `'${text}` : text;
  return /[",\r\n]/.test(safe) ? `"${safe.replace(/"/g, '""')}"` : safe;
}

export function inputGeneratorCsv(result: InputGeneratorResult): string {
  const rows = inputGeneratorRows(result);
  return `\uFEFF${rows.map((row) => row.map(csvCell).join(",")).join("\r\n")}\r\n`;
}

function splitForExcel(text: string): string[] {
  const parts: string[] = [];
  let start = 0;
  do {
    let end = Math.min(start + XLSX_CELL_LIMIT, text.length);
    const last = text.charCodeAt(end - 1);
    if (end < text.length && last >= 0xd800 && last <= 0xdbff) end -= 1;
    parts.push(text.slice(start, end));
    start = end;
  } while (start < text.length);
  return parts;
}

export function inputGeneratorXlsxRows(
  result: InputGeneratorResult,
): string[][] {
  return inputGeneratorRows(result).flatMap(([field, value, description]) => {
    const values = splitForExcel(value);
    const descriptions = splitForExcel(description);
    const parts = Math.max(values.length, descriptions.length);
    return Array.from({ length: parts }, (_, i) => [
      i === 0 ? field : `${field} (continued, part ${i + 1} of ${parts})`,
      values[i] ?? "",
      descriptions[i] ?? "",
    ]);
  });
}

export function inputGeneratorXlsx(
  result: InputGeneratorResult,
): Uint8Array<ArrayBuffer> {
  return buildXlsx({
    name: "Input",
    rows: inputGeneratorXlsxRows(result),
    columnWidths: [36, 70, 60],
  });
}

export function inputGeneratorFilename(
  sourceName: string | null | undefined,
  format: InputGeneratorExportFormat = "csv",
): string {
  const base = (sourceName ?? "")
    .replace(/\.[^.]*$/, "")
    .replace(/[^A-Za-z0-9_-]+/g, "-")
    .replace(/^-+|-+$/g, "")
    .slice(0, 80);
  return `${base || "spine"}-input.${format}`;
}

export function downloadInputGeneratorExport(
  result: InputGeneratorResult,
  sourceName: string | null | undefined,
  format: InputGeneratorExportFormat,
): void {
  const blob =
    format === "xlsx"
      ? new Blob([inputGeneratorXlsx(result)], { type: XLSX_MIME })
      : new Blob([inputGeneratorCsv(result)], {
          type: "text/csv;charset=utf-8",
        });
  triggerBrowserDownload(blob, inputGeneratorFilename(sourceName, format));
}

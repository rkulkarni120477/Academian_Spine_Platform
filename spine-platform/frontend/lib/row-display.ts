import {
  CANONICAL_ROW_FIELDS,
  MUTABLE_ROW_FIELDS,
  type CertificateColumn,
  type SpineRow,
} from "@/types/api";
import { COURSE_LEVELS as COURSE_LEVEL_OPTIONS } from "@/lib/taxonomy";

/** D30 human labels for the canonical 14-column grid. */
export const ROW_FIELD_LABELS: Record<
  (typeof CANONICAL_ROW_FIELDS)[number],
  string
> = {
  course_id_national: "Course ID",
  national_cluster: "National Cluster",
  national_pathway: "National Pathway",
  course_level: "Course Level",
  competency_domain: "Competency Domain",
  national_skill_statement: "National Skill Statement",
  target_credential: "Target Credential",
  exam_objective_id: "Objective ID (exam)",
  workplace_skill_code: "Workplace Skill",
  required_tool_category: "Tool Category",
  foundation_standard_ref: "Foundation Std Ref",
  blooms_level: "Bloom Level",
  suggested_instr_hours: "Hours",
  assessment_method: "Assessment Method",
};

export const SPINE_TABLE_PAGE_SIZE = 8;

export const BLOOM_LEVELS = [
  "Remember",
  "Understand",
  "Apply",
  "Analyze",
  "Evaluate",
  "Create",
] as const;

export function formatRowField(
  row: SpineRow,
  field: (typeof CANONICAL_ROW_FIELDS)[number],
): string {
  const value = row[field];
  if (value === null || value === undefined) return "";
  return String(value);
}

export interface RowColumn {
  key: string;
  label: string;
  editable: boolean;
  mono?: boolean;
  wide?: boolean;
  uri?: boolean;
}

const LEGACY_MONO = new Set([
  "course_id_national",
  "exam_objective_id",
  "workplace_skill_code",
  "foundation_standard_ref",
]);
const LEGACY_EDITABLE = new Set<string>(MUTABLE_ROW_FIELDS);

const LEGACY_ROW_COLUMNS: RowColumn[] = CANONICAL_ROW_FIELDS.map((key) => ({
  key,
  label: ROW_FIELD_LABELS[key],
  editable: LEGACY_EDITABLE.has(key),
  mono: LEGACY_MONO.has(key),
  wide: key === "national_skill_statement",
}));

/** [k12_fields prefix, label, URI label], matching backend app.generation.k12. */
const K12_STANDARD_SOURCES = [
  ["advance_cte", "Advance CTE", "Advance CTE URI"],
  ["ca", "CA", "CA Standard URI"],
  ["co", "CO", "CO Standard URI"],
  ["fl", "FL", "FL Standard URI"],
  ["in", "IN", "IN Standard URI"],
  ["oh", "OH", "OH Standard URI"],
  ["tx", "TX", "TX Standard URI"],
] as const;

/** K12 USMO spine columns before the certificate columns. Cluster, pathway, subject, and USMO
 *  reuse the legacy row columns. */
export const K12_ROW_COLUMNS: RowColumn[] = [
  { key: "national_cluster", label: "K12 Cluster", editable: false },
  { key: "national_pathway", label: "K12 Pathway", editable: false },
  { key: "competency_domain", label: "K12 Subject", editable: true },
  { key: "usmo_id", label: "USMO ID", editable: true, mono: true },
  {
    key: "national_skill_statement",
    label: "USMO",
    editable: true,
    wide: true,
  },
  ...K12_STANDARD_SOURCES.flatMap(([prefix, label, uriLabel]) => [
    { key: `${prefix}_id`, label: `${label} ID`, editable: true, mono: true },
    {
      key: `${prefix}_text`,
      label: `${label} Standard Text`,
      editable: true,
      wide: true,
    },
    { key: `${prefix}_uri`, label: uriLabel, editable: true, uri: true },
    {
      key: `${prefix}_relationship`,
      label: `${label} Relationship`,
      editable: true,
    },
  ]),
];

/** Prefix of a credential set's values in k12_fields: cert__<key>_id / _text / _uri. */
export const CERTIFICATE_FIELD_PREFIX = "cert__";

/** Three columns per credential set, named from the user's input: "NCCER ID", "NCCER Standard Text", "NCCER URI". */
export function certificateRowColumns(
  certificates: readonly CertificateColumn[],
): RowColumn[] {
  return certificates.flatMap(({ key, label }) => [
    {
      key: `${CERTIFICATE_FIELD_PREFIX}${key}_id`,
      label: `${label} ID`,
      editable: true,
      mono: true,
    },
    {
      key: `${CERTIFICATE_FIELD_PREFIX}${key}_text`,
      label: `${label} Standard Text`,
      editable: true,
      wide: true,
    },
    {
      key: `${CERTIFICATE_FIELD_PREFIX}${key}_uri`,
      label: `${label} URI`,
      editable: true,
      uri: true,
    },
  ]);
}

/** The spine's credential sets, as sent on each K12 row. */
export function certificateColumnsOf(
  rows: readonly SpineRow[],
): CertificateColumn[] {
  return (
    rows.find((row) => row.certificate_columns?.length)?.certificate_columns ??
    []
  );
}

export interface ColumnGroup {
  id: string;
  label: string;
  keys: string[];
}

export const K12_SOURCE_GROUPS: ColumnGroup[] = K12_STANDARD_SOURCES.map(
  ([prefix, label]) => ({
    id: prefix,
    label,
    keys: [
      `${prefix}_id`,
      `${prefix}_text`,
      `${prefix}_uri`,
      `${prefix}_relationship`,
    ],
  }),
);

/** Column groups for the column menu: each standards source, then each credential set. */
export function k12SourceGroups(
  certificates: readonly CertificateColumn[] = [],
): ColumnGroup[] {
  return [
    ...K12_SOURCE_GROUPS,
    ...certificates.map(({ key, label }) => ({
      id: `${CERTIFICATE_FIELD_PREFIX}${key}`,
      label,
      keys: ["id", "text", "uri"].map(
        (part) => `${CERTIFICATE_FIELD_PREFIX}${key}_${part}`,
      ),
    })),
  ];
}

export function anchorColumnKey(k12: boolean): string {
  return k12 ? "usmo_id" : "course_id_national";
}

export function pinnableColumnKeys(k12: boolean): string[] {
  return k12
    ? ["national_cluster", "national_pathway", "usmo_id", "advance_cte_id"]
    : ["course_id_national", "national_cluster", "national_pathway"];
}

const K12_FIELD_KEYS = new Set(
  K12_ROW_COLUMNS.map((c) => c.key).filter((key) => !(key in ROW_FIELD_LABELS)),
);

/** Every row field label, for edit history across both spine formats. */
export const ALL_ROW_FIELD_LABELS: Record<string, string> = {
  ...ROW_FIELD_LABELS,
  ...Object.fromEntries(
    K12_ROW_COLUMNS.filter((c) => K12_FIELD_KEYS.has(c.key)).map((c) => [
      c.key,
      c.label,
    ]),
  ),
};

export function isK12Row(row: SpineRow): boolean {
  return row.k12_fields != null;
}

export function isK12Field(key: string): boolean {
  return K12_FIELD_KEYS.has(key) || key.startsWith(CERTIFICATE_FIELD_PREFIX);
}

/** Label of a row field for edit history; a certificate field reads as "<set> ID" etc. */
export function rowFieldLabel(
  field: string,
  certificates: readonly CertificateColumn[] = [],
): string {
  const known = ALL_ROW_FIELD_LABELS[field];
  if (known) return known;
  const column = certificateRowColumns(certificates).find(
    (c) => c.key === field,
  );
  if (column) return column.label;
  const match = field.match(/^cert__(.+)_(id|text|uri)$/);
  if (match)
    return `${match[1].replace(/_/g, " ")} ${match[2] === "id" ? "ID" : match[2] === "text" ? "Standard Text" : "URI"}`;
  return field.replace(/_/g, " ");
}

export function columnWidth(column: RowColumn): number {
  if (column.wide) return 280;
  if (column.uri) return 220;
  if (column.mono) return 150;
  return 180;
}

export function rowColumns(
  k12: boolean,
  certificates: readonly CertificateColumn[] = [],
): RowColumn[] {
  return k12
    ? [...K12_ROW_COLUMNS, ...certificateRowColumns(certificates)]
    : LEGACY_ROW_COLUMNS;
}

export function rowValue(row: SpineRow, key: string): string {
  if (isK12Field(key)) return row.k12_fields?.[key] ?? "";
  return formatRowField(row, key as (typeof CANONICAL_ROW_FIELDS)[number]);
}

/** Deduped Select options, preserving first-seen order. */
export function uniqueSelectOptions(
  ...groups: Array<string | readonly string[] | null | undefined>
): string[] {
  const seen = new Set<string>();
  const out: string[] = [];
  for (const group of groups) {
    const values = typeof group === "string" ? [group] : (group ?? []);
    for (const value of values) {
      const trimmed = value.trim();
      if (!trimmed || seen.has(trimmed)) continue;
      seen.add(trimmed);
      out.push(trimmed);
    }
  }
  return out;
}

export interface RowFieldOptionSources {
  courseLevelOptions?: readonly string[];
  competencyDomainOptions?: readonly string[];
  toolCategoryOptions?: readonly string[];
}

export function rowFieldSelectOptions(
  row: SpineRow,
  field: string,
  sources: RowFieldOptionSources = {},
): string[] {
  if (isK12Row(row)) return [];
  if (field === "course_level") {
    return uniqueSelectOptions(
      COURSE_LEVEL_OPTIONS,
      sources.courseLevelOptions,
      row.course_level,
    );
  }
  if (field === "blooms_level")
    return uniqueSelectOptions(BLOOM_LEVELS, row.blooms_level);
  if (field === "competency_domain") {
    return uniqueSelectOptions(
      sources.competencyDomainOptions,
      row.competency_domain,
    );
  }
  if (field === "required_tool_category") {
    return uniqueSelectOptions(
      sources.toolCategoryOptions,
      row.required_tool_category,
    );
  }
  return [];
}

export function rowFieldUsesSelect(
  row: SpineRow,
  field: string,
  options: readonly string[],
): boolean {
  if (isK12Row(row)) return false;
  if (field === "course_level" || field === "blooms_level") return true;
  return (
    (field === "competency_domain" || field === "required_tool_category") &&
    options.length > 1
  );
}

export const ROW_FIELD_MAX_LENGTH: Record<string, number> = {
  course_level: 64,
  competency_domain: 255,
  exam_objective_id: 255,
  workplace_skill_code: 64,
  required_tool_category: 255,
  foundation_standard_ref: 255,
  blooms_level: 64,
  assessment_method: 128,
  usmo_id: 64,
};

export function validateRowFieldValue(
  row: SpineRow,
  field: string,
  value: string,
  allRows: readonly SpineRow[] = [],
): string | null {
  const trimmed = value.trim();
  if (field === "suggested_instr_hours") {
    if (!/^\d+$/.test(trimmed)) return "Enter a whole number of hours.";
    return null;
  }
  if (!isK12Row(row) && !trimmed) return "This field cannot be empty.";
  const max = ROW_FIELD_MAX_LENGTH[field];
  if (max && trimmed.length > max) return `Keep this under ${max} characters.`;
  if (field === "usmo_id" && trimmed) {
    const wanted = trimmed.toLowerCase();
    const taken = allRows.some(
      (other) =>
        other.id !== row.id &&
        rowValue(other, "usmo_id").trim().toLowerCase() === wanted,
    );
    if (taken) return "This USMO ID is already used on another row.";
  }
  return null;
}

export function rowFieldPatch(
  field: string,
  value: string,
): Record<string, string | number | Record<string, string>> {
  if (isK12Field(field)) return { k12_fields: { [field]: value.trim() } };
  if (field === "suggested_instr_hours")
    return { [field]: Number(value.trim()) };
  return { [field]: value.trim() };
}

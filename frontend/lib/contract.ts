/**
 * The 14-column national Spine schema. Order and spelling must match
 * backend/app/services/spine/contract.py (CSV_HEADER). Never reorder or rename.
 */
export const CSV_HEADER = [
  "Course_ID_National",
  "National_Cluster",
  "National_Pathway",
  "Course_Level",
  "Competency_Domain",
  "National_Skill_Statement",
  "Target_Credential",
  "Exam_Objective_ID",
  "Workplace_Skill_Code (CES)",
  "Required_Tool_Category",
  "Foundation_Standard_Ref",
  "Blooms_Level",
  "Suggested_Instr_Hours",
  "Assessment_Method",
] as const;

export type SpineFieldName = (typeof CSV_HEADER)[number];

export type RowFields = Record<SpineFieldName, string>;

/** Field names that the backend requires to be non-empty on a row. */
export const REQUIRED_FIELDS: readonly SpineFieldName[] = ["Course_ID_National"];

export function emptyRowFields(): RowFields {
  const fields = {} as RowFields;
  for (const name of CSV_HEADER) {
    fields[name] = "";
  }
  return fields;
}

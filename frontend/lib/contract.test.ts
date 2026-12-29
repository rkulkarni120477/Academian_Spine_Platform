import { describe, expect, it } from "vitest";

import { CSV_HEADER, emptyRowFields } from "@/lib/contract";

describe("national Spine contract", () => {
  it("has exactly 14 columns in the backend order", () => {
    expect(CSV_HEADER).toHaveLength(14);
    expect(CSV_HEADER[0]).toBe("Course_ID_National");
    expect(CSV_HEADER[8]).toBe("Workplace_Skill_Code (CES)");
    expect(CSV_HEADER[13]).toBe("Assessment_Method");
  });

  it("builds an empty row with every column present", () => {
    const fields = emptyRowFields();
    expect(Object.keys(fields)).toEqual([...CSV_HEADER]);
    expect(Object.values(fields).every((v) => v === "")).toBe(true);
  });
});

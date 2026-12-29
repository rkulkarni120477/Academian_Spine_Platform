import { describe, expect, it } from "vitest";

import {
  canApprove,
  canAssignSme,
  canEditRows,
  canExport,
  canPublish,
  canRequestChanges,
  canSubmitForReview,
  canViewValidation,
  isWriter,
} from "@/lib/permissions";

describe("role capabilities (UI visibility)", () => {
  it("treats only CREATOR and ADMIN as writers", () => {
    expect(isWriter("CREATOR")).toBe(true);
    expect(isWriter("ADMIN")).toBe(true);
    expect(isWriter("SME_REVIEWER")).toBe(false);
    expect(isWriter("VIEWER")).toBe(false);
    expect(isWriter(undefined)).toBe(false);
  });

  it("lets only SME reviewers approve or request changes, and only while in review", () => {
    expect(canApprove("SME_REVIEWER", "IN_REVIEW")).toBe(true);
    expect(canRequestChanges("SME_REVIEWER", "IN_REVIEW")).toBe(true);
    expect(canApprove("CREATOR", "IN_REVIEW")).toBe(false);
    expect(canApprove("SME_REVIEWER", "DRAFT")).toBe(false);
  });

  it("lets writers publish only approved versions", () => {
    expect(canPublish("ADMIN", "APPROVED")).toBe(true);
    expect(canPublish("ADMIN", "IN_REVIEW")).toBe(false);
    expect(canPublish("SME_REVIEWER", "APPROVED")).toBe(false);
  });

  it("allows row edits only for writers in editable statuses", () => {
    expect(canEditRows("CREATOR", "DRAFT")).toBe(true);
    expect(canEditRows("CREATOR", "CHANGES_REQUESTED")).toBe(true);
    expect(canEditRows("CREATOR", "APPROVED")).toBe(false);
    expect(canEditRows("VIEWER", "DRAFT")).toBe(false);
  });

  it("hides validation from viewers", () => {
    expect(canViewValidation("VIEWER")).toBe(false);
    expect(canViewValidation("CREATOR")).toBe(true);
  });

  it("offers SME assignment and submission to writers only", () => {
    expect(canAssignSme("CREATOR", "DRAFT")).toBe(true);
    expect(canAssignSme("CREATOR", "APPROVED")).toBe(false);
    expect(canSubmitForReview("CREATOR", "DRAFT")).toBe(true);
    expect(canSubmitForReview("SME_REVIEWER", "DRAFT")).toBe(false);
  });

  it("allows export only for approved or published versions", () => {
    expect(canExport("APPROVED")).toBe(true);
    expect(canExport("PUBLISHED")).toBe(true);
    expect(canExport("DRAFT")).toBe(false);
  });
});

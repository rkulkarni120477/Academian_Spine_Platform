/** Map Input Generator field/value rows onto CreateSpineRequest for K12 USMO jobs. */

import {
  CLUSTER_TAXONOMY,
  PATHWAY_CODES,
  deriveSpineName,
} from "@/lib/taxonomy";
import type {
  CreateSpineRequest,
  CredentialSetInput,
  SourceLinkKey,
} from "@/types/api";
import { SOURCE_LINK_KEYS } from "@/types/api";

export type InputToSpineFieldErrors = Record<string, string>;

export interface InputToSpineResult {
  ok: boolean;
  body: CreateSpineRequest | null;
  fieldErrors: InputToSpineFieldErrors;
  /** Original field names with a value that will not be sent to create/generate. */
  unusedFilled: string[];
  preview: {
    name: string;
    cluster: string;
    pathway: string;
    clusterCode: string;
    pathwayCode: string;
    subCluster: string | null;
    sourceLinks: Partial<Record<SourceLinkKey, string>>;
    credentialSets: CredentialSetInput[];
  };
}

type MappedRole =
  | "cluster"
  | "pathway"
  | "cluster_code"
  | "pathway_code"
  | "sub_cluster"
  | SourceLinkKey
  | "foundation_standards"
  | "target_credentials"
  | "credential_blueprint"
  | "course_level";

/** Normalized aliases (lowercase, punctuation → spaces) for each create-spine role. */
const ROLE_ALIASES: Record<MappedRole, readonly string[]> = {
  cluster: ["national cluster", "k12 cluster", "cluster"],
  pathway: ["national pathway", "k12 pathway", "pathway"],
  cluster_code: ["cluster code"],
  pathway_code: ["pathway code"],
  sub_cluster: ["sub cluster"],
  advance_cte: [
    "advanced cte link",
    "advance cte uri",
    "advance cte link",
    "advanced cte uri",
    "advance cte",
    "advanced cte",
  ],
  california: ["california link", "ca california standards uri", "california"],
  colorado: ["colorado link", "co colorado standards uri", "colorado"],
  florida: ["florida link", "fl florida standards uri", "florida"],
  indiana: ["indiana link", "in indiana standards uri", "indiana"],
  ohio: ["ohio link", "oh ohio standards uri", "ohio"],
  texas: ["texas link", "tx texas standards uri", "texas"],
  foundation_standards: ["foundation standards"],
  target_credentials: [
    "certification credential name",
    "target credentials",
    "target credential s",
    "target credential",
    "credential name",
  ],
  credential_blueprint: [
    "credential blueprint",
    "credential blueprints",
    "credential blueprint s",
  ],
  course_level: ["course level", "course levels"],
};

export function normalizeFieldName(name: string): string {
  return name
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, " ")
    .trim()
    .replace(/\s+/g, " ");
}

function isHttpUrl(value: string): boolean {
  try {
    const url = new URL(value);
    return url.protocol === "http:" || url.protocol === "https:";
  } catch {
    return false;
  }
}

function lookupClusterCode(cluster: string): string {
  return CLUSTER_TAXONOMY.find((c) => c.cluster === cluster)?.clusterCode ?? "";
}

function lookupPathwayCode(pathway: string): string {
  return PATHWAY_CODES[pathway] ?? "";
}

/** Prefer the first matching alias; returns original field name + trimmed value. */
function pick(
  byNorm: Map<string, { field: string; value: string }>,
  role: MappedRole,
): { field: string; value: string } | null {
  for (const alias of ROLE_ALIASES[role]) {
    const hit = byNorm.get(alias);
    if (hit) return hit;
  }
  return null;
}

export function mapInputToSpine(
  input: Record<string, string>,
): InputToSpineResult {
  const byNorm = new Map<string, { field: string; value: string }>();
  for (const [field, raw] of Object.entries(input)) {
    const norm = normalizeFieldName(field);
    if (!norm || byNorm.has(norm)) continue;
    byNorm.set(norm, { field, value: (raw ?? "").trim() });
  }

  const consumed = new Set<string>();
  const take = (role: MappedRole) => {
    const hit = pick(byNorm, role);
    if (hit) consumed.add(hit.field);
    return hit;
  };

  const clusterHit = take("cluster");
  const pathwayHit = take("pathway");
  const clusterCodeHit = take("cluster_code");
  const pathwayCodeHit = take("pathway_code");
  const subClusterHit = take("sub_cluster");
  const foundationHit = take("foundation_standards");
  const credentialsHit = take("target_credentials");
  const blueprintHit = take("credential_blueprint");
  const courseLevelHit = take("course_level");

  const sourceHits: Partial<
    Record<SourceLinkKey, { field: string; value: string }>
  > = {};
  for (const key of SOURCE_LINK_KEYS) {
    const hit = take(key);
    if (hit) sourceHits[key] = hit;
  }

  const cluster = clusterHit?.value ?? "";
  const pathway = pathwayHit?.value ?? "";
  let clusterCode = clusterCodeHit?.value ?? "";
  let pathwayCode = pathwayCodeHit?.value ?? "";
  if (!clusterCode && cluster) clusterCode = lookupClusterCode(cluster);
  if (!pathwayCode && pathway) pathwayCode = lookupPathwayCode(pathway);
  if (!clusterCode) clusterCode = "NA";
  if (!pathwayCode) pathwayCode = "NA";

  const subCluster = subClusterHit?.value || null;
  const sourceLinks: Partial<Record<SourceLinkKey, string>> = {};
  for (const key of SOURCE_LINK_KEYS) {
    const value = sourceHits[key]?.value;
    if (value) sourceLinks[key] = value;
  }

  const credentialSets: CredentialSetInput[] = [];
  const foundation = foundationHit?.value || null;
  const targetCredentials = credentialsHit?.value || null;
  const blueprint = blueprintHit?.value || null;
  if (foundation || targetCredentials || blueprint) {
    credentialSets.push({
      foundation_standards: foundation,
      target_credentials: targetCredentials,
      credential_blueprint: blueprint,
    });
  }

  const fieldErrors: InputToSpineFieldErrors = {};
  if (!cluster && clusterHit) {
    fieldErrors[clusterHit.field] = "K12 Cluster is required.";
  } else if (!cluster) {
    // No cluster field at all — surface on a synthetic key only if we have no row; page shows toast.
    fieldErrors.__cluster = "K12 Cluster is required.";
  }
  if (!pathway && pathwayHit) {
    fieldErrors[pathwayHit.field] = "K12 Pathway is required.";
  } else if (!pathway) {
    fieldErrors.__pathway = "K12 Pathway is required.";
  }

  if (clusterCodeHit && clusterCodeHit.value.length > 16) {
    fieldErrors[clusterCodeHit.field] =
      "Cluster code must be at most 16 characters.";
  } else if (!clusterCodeHit && clusterCode.length > 16) {
    fieldErrors[clusterHit?.field ?? "__cluster_code"] =
      "Cluster code must be at most 16 characters.";
  }
  if (pathwayCodeHit && pathwayCodeHit.value.length > 32) {
    fieldErrors[pathwayCodeHit.field] =
      "Pathway code must be at most 32 characters.";
  } else if (!pathwayCodeHit && pathwayCode.length > 32) {
    fieldErrors[pathwayHit?.field ?? "__pathway_code"] =
      "Pathway code must be at most 32 characters.";
  }

  for (const key of SOURCE_LINK_KEYS) {
    const hit = sourceHits[key];
    if (hit?.value && !isHttpUrl(hit.value)) {
      fieldErrors[hit.field] = "Must be an http or https URL.";
    }
  }

  const unusedFilled: string[] = [];
  for (const [field, raw] of Object.entries(input)) {
    if (!(raw ?? "").trim()) continue;
    if (consumed.has(field)) {
      // course_level is consumed for recognition but not sent
      if (courseLevelHit && field === courseLevelHit.field) {
        unusedFilled.push(field);
      }
      continue;
    }
    unusedFilled.push(field);
  }

  const preview = {
    name: deriveSpineName(cluster, pathway),
    cluster,
    pathway,
    clusterCode,
    pathwayCode,
    subCluster,
    sourceLinks,
    credentialSets,
  };

  const ok = Object.keys(fieldErrors).length === 0 && !!cluster && !!pathway;
  const body: CreateSpineRequest | null = ok
    ? {
        name: preview.name,
        cluster,
        cluster_code: clusterCode,
        pathway,
        pathway_code: pathwayCode,
        sub_cluster: subCluster,
        credential_sets: credentialSets.length ? credentialSets : undefined,
        output_profile: "k12-usmo-v2",
        source_links: sourceLinks,
      }
    : null;

  return { ok, body, fieldErrors, unusedFilled, preview };
}

/** Map a saved Spine into the existing Create form for same-ID editing.
 */
import { SOURCE_LINK_KEYS } from "@/types/api";
import type {
  SpineEditInputsResponse,
  SourceInputFileRef,
  SourceLinkKey,
} from "@/types/api";

type StateLinkKey = Exclude<SourceLinkKey, "advance_cte">;
type CredentialSet = {
  foundationStandards: string;
  targetCredentials: string;
  credentialBlueprint: string;
};

export type EditPrefill = {
  form: {
    cluster: string;
    clusterCode: string;
    subCluster: string;
    pathway: string;
    pathwayCode: string;
    credentialSets: CredentialSet[];
    sourceLinks: Record<SourceLinkKey, string>;
    urlLists: Partial<Record<SourceLinkKey, string[]>>;
    states: StateLinkKey[];
    libraryCredentialIds: string[];
    libraryAdvanceIds: string[];
    libraryStateIds: Partial<Record<StateLinkKey, string[]>>;
  };
  sourceFiles: Partial<Record<SourceLinkKey, SourceInputFileRef[]>>;
  pinnedRevisionIds: Record<string, string>;
};

/** A persisted source_inputs URL entry is {original,normalized}, while the
 * Create request supports string URLs. Accept both representations here. */
function getUrls(
  snapshot: SpineEditInputsResponse,
  key: SourceLinkKey,
): string[] {
  const raw = snapshot.spine.source_inputs?.[key]?.urls as unknown;
  const values = Array.isArray(raw)
    ? raw.map((item) =>
        typeof item === "string"
          ? item
          : item && typeof item === "object" && "original" in item
            ? String(item.original)
            : "",
      )
    : [];
  const primary = snapshot.spine.source_links?.[key] || "";
  const urls = values.length ? values : [primary];
  return [...new Set(urls.filter((url) => /^https?:\/\//i.test(url)))];
}

export function buildEditPrefill(
  snapshot: SpineEditInputsResponse,
): EditPrefill {
  const spine = snapshot.spine;
  // This form is K12-only; a legacy 14-column Spine needs a different editor.
  if (spine.output_profile !== "k12-usmo-v2") {
    throw new Error(
      "This Spine uses a legacy output profile that the Create Spine form cannot safely reproduce.",
    );
  }
  const sets: CredentialSet[] = (spine.credential_sets || []).map((item) => ({
    foundationStandards: item.foundation_standards || "",
    targetCredentials: item.target_credentials || "",
    credentialBlueprint: item.credential_blueprint || "",
  }));
  if (!sets.length) {
    sets.push({
      foundationStandards: spine.foundation_standards || "",
      targetCredentials: spine.target_credentials || "",
      credentialBlueprint: spine.credential_blueprint || "",
    });
  }
  const libraryCredentialIds = sets.map(() => "");
  const libraryAdvanceIds: string[] = [];
  const libraryStateIds: Partial<Record<StateLinkKey, string[]>> = {};
  const pinnedRevisionIds: Record<string, string> = {};
  const states = new Set<StateLinkKey>();
  const urlLists: Partial<Record<SourceLinkKey, string[]>> = {};
  const sourceLinks = Object.fromEntries(
    SOURCE_LINK_KEYS.map((key) => [key, ""]),
  ) as Record<SourceLinkKey, string>;
  for (const key of SOURCE_LINK_KEYS) {
    const urls = getUrls(snapshot, key);
    if (urls.length) urlLists[key] = urls;
    if (
      key !== "advance_cte" &&
      (urls.length || snapshot.source_files[key]?.length)
    )
      states.add(key);
  }
  for (const selected of snapshot.library_selections) {
    const id = selected.library_source_id;
    pinnedRevisionIds[id] = selected.revision_id;
    if (selected.category === "CERTIFICATE") {
      const match = /^CERT([A-Z])$/.exec(selected.generation_key);
      if (match) {
        const index = match[1].charCodeAt(0) - 65;
        if (index >= 0 && index < libraryCredentialIds.length)
          libraryCredentialIds[index] = id;
      }
    } else if (selected.category === "ADVANCE_CTE") {
      libraryAdvanceIds.push(id);
    } else if (
      selected.category === "STATE_STANDARD" &&
      selected.source_key !== "advance_cte" &&
      SOURCE_LINK_KEYS.includes(selected.source_key as SourceLinkKey)
    ) {
      const key = selected.source_key as StateLinkKey;
      states.add(key);
      libraryStateIds[key] = [...(libraryStateIds[key] || []), id];
    }
  }
  // URLs written by a pinned Library Source are managed by that selection,
  // not a user-entered URL. Otherwise unchecking the Library Source would
  // silently turn its persisted URL into a manual source again.
  for (const selected of snapshot.library_selections) {
    const key = selected.source_key as SourceLinkKey;
    if (selected.category !== "CERTIFICATE" && SOURCE_LINK_KEYS.includes(key)) {
      delete urlLists[key];
    }
  }
  return {
    form: {
      cluster: spine.cluster,
      clusterCode: spine.cluster_code,
      subCluster: spine.sub_cluster || "",
      pathway: spine.pathway,
      pathwayCode: spine.pathway_code,
      credentialSets: sets,
      sourceLinks,
      urlLists,
      states: [...states],
      libraryCredentialIds,
      libraryAdvanceIds,
      libraryStateIds,
    },
    sourceFiles: snapshot.source_files,
    pinnedRevisionIds,
  };
}

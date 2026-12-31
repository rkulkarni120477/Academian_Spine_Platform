from pathlib import Path
from collections import Counter
from docx import Document
from docx.shared import Inches, Pt, RGBColor
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
import json

OUT = Path(__file__).parent
doc = Document()
sec = doc.sections[0]
sec.top_margin = sec.bottom_margin = Inches(.65)
sec.left_margin = sec.right_margin = Inches(.7)
sec.page_width, sec.page_height = Inches(8.5), Inches(11)
normal = doc.styles['Normal']
normal.font.name = 'Calibri'
normal.font.size = Pt(10)
normal.paragraph_format.space_after = Pt(6)
for name in ['Heading 1','Heading 2','Heading 3']:
    doc.styles[name].font.color.rgb = RGBColor.from_string('17365D')
header = sec.header.paragraphs[0]
header.text = 'ACADEMIAN  |  SOLUTION ARCHITECTURE REVIEW'
header.style = 'Caption'
footer = sec.footer.paragraphs[0]
footer.text = 'Planning estimate • 30 December 2026                                           Page '
field = OxmlElement('w:fldSimple'); field.set(qn('w:instr'), 'PAGE'); footer._p.append(field)

def p(s, style=None): return doc.add_paragraph(s, style)
def h(s, level=1): doc.add_heading(s, level)
def page(): doc.add_page_break()
def table(headers, rows, widths=None):
    t=doc.add_table(rows=1, cols=len(headers)); t.style='Light Shading Accent 1'
    t.autofit=False
    if widths:
        for col,w in zip(t.columns,widths): col.width=Inches(w)
    for i,(c,s) in enumerate(zip(t.rows[0].cells,headers)):
        c.text=s
        if widths: c.width=Inches(widths[i])
    repeat=OxmlElement('w:tblHeader'); t.rows[0]._tr.get_or_add_trPr().append(repeat)
    for row in rows:
        cells=t.add_row().cells
        for i,(c,s) in enumerate(zip(cells,row)):
            c.text=str(s)
            if widths: c.width=Inches(widths[i])
            for pp in c.paragraphs:
                pp.paragraph_format.space_after=Pt(4)
                for r in pp.runs: r.font.size=Pt(9)
        trpr=t.rows[-1]._tr.get_or_add_trPr(); trpr.append(OxmlElement('w:cantSplit'))
    p('')
    return t

doc.add_heading('Skills Spine Managed & Enterprise',0)
p('PRD implementation assessment, gap analysis and development plan','Subtitle')
p('Review date: 30 December 2026 | Audience: Product, Engineering and Delivery')
p('Input: Academian Skills Spine Tool Managed_and_Enterprise_PRD.docx')
p('Repository: Academian_Spine_Platform | Baseline commit: 42f313d1d601258a865317bffc3f9d2df466a653')
p('Status: Completed architecture assessment; estimates are provisional planning ranges, not a delivery commitment.')
h('Executive assessment')
p('The complete Managed and Enterprise PRD is not implemented. The current application provides a reusable spine engine and a basic human review workflow. The project delivery layer and subscription product layer require substantial new work. Existing code also needs integration and release hardening before a controlled client pilot.')
table(['Area','Assessment'],[
('Reusable now, subject to verification','Tenant-aware login and four roles; national spine authoring; row concurrency checks; queued national generation; K-12/USMO helpers; catalog and registry imports; SME review; human publication; national and CRE export builders; audited MCP proposals.'),
('Largest product gaps','Project hierarchy and assignments, organization administration, versioned configurable templates, source approval/snapshots, project dashboard, delivery/acceptance, service mode and usage allowance.'),
('Enterprise gaps','Invitations, customer onboarding, plans and server-side entitlements, reliable metering, billing/renewal, hybrid service delegation, governance, analytics and enterprise security/resilience.'),
('Release risks','Draft visibility checks, preservation of mapping/K-12 data across revisions, K-12 route integration, QA release gates, interrupted job/write recovery, and unverified database isolation.'),
('Recommended direction','Extend the existing modular application and PostgreSQL model. Keep one tenant through Managed-to-Enterprise conversion. Do not rebuild the generation engine or create a second product.')],[1.35,5.65])
table(['Increment','Base effort','Budget with contingency','Elapsed time¹'],[
('P0 controlled Managed pilot','78–116 person-days','94–140 person-days (+20%)','6–8 weeks'),
('P1 enterprise foundation, additional','110–165 person-days','132–198 person-days (+20%)','8–11 weeks'),
('P2 self-service / advanced expansion, additional','160–240 person-days','200–300 person-days (+25%)','12–16 weeks'),
('Full roadmap, cumulative','348–521 person-days','426–638 person-days','26–35 weeks')],[2.5,1.45,1.65,1.4])
p('¹ Relative to a staffed start with access, pilot inputs and decisions ready. Assumes four engineers, one QA engineer and fractional architecture/operations/product support; phases run sequentially with some internal overlap. Person-days include all delivery roles. See Section 7 for capacity, scope and exclusions.')
p('The PRD’s 3–4 weeks should be treated as a conditional demonstration target. Four weeks is below the contingency-backed P0 range at the assumed staffing level. A full P0 release needs more time unless discovery proves materially less integration work; security, project isolation and human approval gates remain mandatory.')
h('Contents')
for s in ['1. Scope, method and evidence confidence','2. Requirement coverage: F01–F26','3. Critical gaps and engineering findings','4. Proposed solution and data flows','5. Development plan and dependencies','6. Acceptance and release gates','7. Estimates, staffing and cost model','8. Assumptions, decisions and risks','Appendix A. Repository evidence register','Appendix B. Verification record']:
    p(s)

page(); h('1. Scope, method and evidence confidence')
p('The attached PRD is the target functional baseline, including its P0/P1/P2 distinctions, journeys, non-functional requirements and acceptance criteria. Its recommendations and instructions were analyzed as requirements, not executed as commands. This review made no application-code changes, database migrations, cloud changes, commits or deployments.')
p('Assessment covers the active backend/, frontend/, migrations, tests, Compose configuration and repository documentation. Reference Code/ was excluded from the implementation assessment and was not edited. The older repository PRD describes the legacy reference application and is not proof of functionality in the active implementation. Historical changelog test counts and infrastructure claims were not treated as current verification.')
p('The current executable design is FastAPI, Next.js, SQLAlchemy/PostgreSQL and Bedrock, with an optional Ollama provider restricted to the admin input generator. The repository introduction mentions SQLite, but PostgreSQL JSONB/UUID, row-level security and Compose are the actual implementation evidence. Continue with PostgreSQL; resolve the documentation discrepancy rather than budgeting a database replacement. [E01, E02, E13]')
p('Scope conflict requiring a recorded decision: accepted ADR-007 explicitly excludes HA and DR, while the attached PRD requests tested recovery and later enterprise resilience. This assessment identifies that new gap and includes proposed recovery work; it does not supersede the ADR or authorize infrastructure changes. Confirm the new recovery scope and revise the ADR before implementing it. The pilot can retain its single-instance topology while recovery requirements are settled. [E13]')
table(['Classification','Meaning'],[
('Implemented component','Code exists for the named component; this does not imply the complete PRD feature or production readiness.'),
('Partial','Useful implementation exists, but integration, control, UI or verification gaps prevent a complete match.'),
('Not found','No corresponding active model/service/route/UI implementation was found in the inspected repository. External systems could change this conclusion.'),
('Unverified','Needs database, deployment, real-source, live-model, load or recovery evidence that was unavailable in this review.')],[1.4,5.6])
p('No top-level F01–F26 feature is certified end-to-end complete by this review. This reflects the breadth of each PRD feature and the missing integration/verification evidence; it does not mean the existing engine must be rebuilt. No percentage-complete score is used because the features differ significantly in size.')

h('2. Requirement coverage: F01–F26')
features = [
('F01','Organization / tenant management','Partial','Tenant and membership models, tenant selection, RLS migrations, seed utility.','P0: admin setup/reuse flow, managed mode, settings and scoped staff grants; prove isolation. P1/P2: settings and registration.','E01/E02/E14'),
('F02','Identity and roles','Partial','Session-backed login and CREATOR, SME_REVIEWER, ADMIN, VIEWER.','P0: project grants and publisher permissions. P1/P2: invitations, SSO/MFA policies and access reviews.','E01/E02/E03'),
('F03','Project management','Not found','Spines belong directly to tenants; no project model/UI found.','P0: scope, owner, deadline, team, statuses, agreement, allowance and acceptance. P1: milestones/change requests.','E01/E11'),
('F04','Template management','Not found','Static national schema, prompt files and export profile are reusable assets, not a template product.','P0: published versioned presets, assignments, allowed overrides and preview. P1/P2: richer schema/builder.','E04/E07/E10'),
('F05','Taxonomy','Partial','Tenant taxonomy import and active-name lookup.','P0: verify pilot clusters/pathways/skills/credentials are loaded and selectable. P1: complete administration, occupations and versions.','E07'),
('F06','Source library','Partial','Tenant text/URL library, bindings, crawl and evidence services; catalog import.','P0: eligible approved source snapshots, extraction/coverage view and needed upload support. P1/P2: lifecycle, connectors and sync.','E06/E07/E11'),
('F07','Entitlements and usage','Not found','No service-mode, allowance or consumption ledger found. Job row limits are technical settings.','P0: manual service mode, project allowance and usage record. P1/P2: enforce and reconcile limits/credits.','E01/E05/E12'),
('F08','Dashboard','Partial','Tenant spine list/status and assigned SME queue.','P0: project owner/progress/review/errors. P1/P2: notifications, organization and platform reporting.','E11'),
('F09','Spine workspace','Partial','Create, version select, row add/edit, clone, validation and exports.','P0: expose K-12 extras/mappings and practical search/filter. P1: diff, bulk edit, saved filters.','E03/E11'),
('F10','AI orchestration / RAG','Partial','LangGraph generation and enrichment; source text supplied to national generation.','P0: pin approved inputs/job scope and lineage; integrate K-12 source resolution. P1: version prompts and evaluate retrieval. No complete evaluated RAG pipeline demonstrated.','E05/E06/E08'),
('F11','USMO unpacking','Partial','K-12 writing prompts, assessability, fill/repair helpers and MCP row proposals.','P0: connect sources and registry candidates; persist/display findings; validate single action, Bloom demand and conserved scope end-to-end.','E08/E09'),
('F12','Alignment','Partial','Catalog-linked concepts/alignments, human decisions, enrichment candidate controls.','P0: preserve mappings/metadata across clone/regeneration and gate unsupported links; expose coverage. P1: evidence-based suggestions.','E03/E07/E10'),
('F13','AI QA / corrections','Partial','National mechanical checks; richer K-12 assessability/quality helpers.','P0: persist severity/HOLD findings and enforce one shared release gate; targeted manual corrections. P1/P2: AI findings/regeneration/feedback.','E04/E08/E11'),
('F14','MCP / job reliability','Partial','Scoped stdio MCP; durable human proposals with hashes/revisions; national queue, raw reply checkpoint and retry.','P0: batch accounting, readback, crash reconciliation and no duplicate writes. P1/P2: leases/monitoring and external transport/client integration.','E05/E09'),
('F15','Review workflow','Partial','Assign SME, submit, request changes, resubmit, approve version; locked review/approved rows.','P0: project-aware assignment, release permission, QA/source gate and mapping-aware invalidation. P1: routing, due dates, notifications.','E03/E07'),
('F16','Publish / export','Partial','National CSV/XLSX and profile-driven CRE workbook; approved/published status gates.','P0: consistent viewer visibility, complete immutable release snapshot, K-12-to-CRE bridge and required reference data. P1/P2: packs, retirement/integrations.','E03/E10'),
('F17','Audit / governance','Partial','Lifecycle/source/job and MCP decision events; CRE hashes returned.','P0: project/config/source/model/prompt lineage, row-write outcomes, export/delivery/usage attribution. P1/P2: reporting and notifications.','E01/E05/E06/E09/E10'),
('F18','Customer self-service','Not found','Login exists; no customer onboarding product found.','P2: tenant reuse, terms evidence, admin onboarding and identity verification.','E02/E11'),
('F19','Plan management','Not found','No plan catalog, seat/feature allowances or entitlement enforcement found.','P1: plan/entitlement foundation. P2: customer subscription administration.','E01/E12'),
('F20','Usage monitoring','Not found','Job states exist; provider adapter returns text without a persisted usage ledger.','P1: attributable consumption and warnings/limits. P2: credits and authorized overrides.','E05/E12'),
('F21','Billing / renewals','Not found','No recurring billing, payment/webhook or renewal workflow found.','P2: billing adapter, invoices, renewals, expiry, upgrades and reconciliation; manual agreement first.','E01/E11'),
('F22','Hybrid managed services','Not found','Multi-tenant identity is reusable; no service request/delegation model found.','P2: scoped service request, agreement, temporary grants and responsibility transfer in the same tenant.','E01/E02'),
('F23','Customer data governance','Not found','Tenant boundaries are useful foundations, but no lifecycle governance workflow found.','P1: retention/export/delete policy and audit. P2: customer workflows, legal holds and retirement as agreed.','E01/E13'),
('F24','Integrations','Partial','REST services, catalog parsers, URL crawl and local stdio MCP.','P2: prioritized connectors/export channels, supported external MCP transport/auth and integration operations.','E06/E07/E09'),
('F25','Enterprise analytics','Not found','Basic spine/review lists are not enterprise analytics.','P2: quality, utilization, cost, trends and tenant-scoped reporting.','E11/E12'),
('F26','Security / resilience','Partial','Revocable sessions, tenant context/RLS design, safe configuration, URL checks, container stack.','P0: close visibility/recovery/isolation risks. P1/P2: customer policies, SSO/MFA, measured capacity, tested restore and availability targets.','E02/E13/E14'),
]
for title, subset in [('2.1 Platform and projects',features[:8]),('2.2 Spine workflow and AI',features[8:17]),('2.3 Subscription expansion',features[17:])]:
    h(title,2)
    table(['Feature / status','Existing implementation','Gap and planned priority'],[(f'{i} {n}\n{s}',f'{e} [{ref}]',g) for i,n,s,e,g,ref in subset],[1.5,2.35,3.15])
p('Coverage classification: '+', '.join(f'{v} {k.lower()}' for k,v in Counter(f[2] for f in features).items())+'. Each feature appears once above. New plans, billing and enterprise scope are not prerequisites for the controlled P0 pilot.')

page(); h('3. Critical gaps and engineering findings')
p('These are static findings from the inspected paths, not claims of a successful exploit or a deployed-system incident. The first P0 work package includes targeted reproductions and regression tests. Existing broad test success cannot close tests that were skipped or scenarios that are not asserted.')
findings=[
('G01 • Access boundaries','P0 blocker','get_version() checks spine/version membership but does not apply the viewer published-only rule; list_rows() accepts the resulting version. The rows route reaches both. A viewer who can open a spine with one published version may request another version by ID. National export reuses that lookup and allows APPROVED status; CRE export adds its own viewer check. Project grants are also absent. [E03/E10]','Centralize tenant/project/version visibility in all REST, export, job, retrieval and MCP paths. Test mixed published/draft/approved revisions and unassigned same-tenant users.'),
('G02 • Revision preservation','P0 blocker','clone_version() copies only the national fields; it omits k12_fields and does not clone concepts/alignments. General generation creates a new version without a mapping carry-forward guard; enrichment has an explicit approved-mapping guard, showing inconsistent protection. [E03/E05/E07]','Use a shared revision-copy/regeneration policy with explicit lineage, preserved source mappings and conflict reporting. Carry prior approval evidence as history; require re-review for changed content. Never mutate approved source releases.'),
('G03 • K-12 integration','P0 blocker if used by pilot','The route passes inputs only; it does not resolve/pass source_extracts, certificate_extracts, evidence or registry candidates. It runs synchronously. Persistence fills only five national columns; national validation requires all fourteen. The editor exposes national fields and CRE export resolves concepts/alignments rather than k12_fields. [E04/E08/E10/E11]','Resolve eligible snapshots/candidates server-side; queue long generation; retain findings and extras; provide schema-aware validation/editor/export adapters. Prove one representative K-12 draft reaches approved delivery.'),
('G04 • QA / release contract','P0 blocker','National mechanical validation covers empty fields, enums, duplicates and hours; it is not a persisted severity/HOLD system. approve() uses national checks; publish() checks approved status/actor record only. No common source/mapping/HOLD gate is invoked. Concept/alignment review functions do not check protected-version status. [E03/E04/E07]','Persist QA findings against a content/source/config fingerprint. Require zero blocking findings and exact-revision approval at publication/export. Freeze all release dependencies, including mappings; corrections create a new draft.'),
('G05 • Crash recovery','P0 blocker','National jobs commit RUNNING before model execution and have no observed lease/stale-RUNNING recovery path. MCP approval commits first; authoring commits the row write before proposal EXECUTED is committed. A crash can leave an ambiguous approved or applied proposal, with no resume/readback reconciliation entrypoint. [E05/E09]','Add attempt/lease recovery and a write operation ledger, deterministic idempotency keys, expected/readback payloads, and reconciliation. Preserve human approval requirements on retry; record applied/failed/ambiguous states accurately.'),
('G06 • Configuration mismatch','P0 scope decision','The attached PRD requires two templates with different input/output structures without code changes. The national fourteen-column contract is fixed by repository policy; current prompts and export assets are static. [E04/E10]','Keep the national projection fixed. Add versioned input definitions and optional extension/output profiles outside it. Demonstrate two configured templates without changing national headers. If arbitrary national columns are intended, obtain a scope decision before estimating that incompatible change.'),
('G07 • Generation feedback','P0 integration fix','generation_graph._check() converts normalized field names back to CSV headers before calling mechanical_check(), which expects internal field names. The runner persists nonempty rows without persisting the full dropped-row/validation report. [E04/E05]','Correct the validation boundary, persist row disposition and findings, and show partial-generation/coverage failures. A succeeded model job must never imply approved content.'),
('G08 • Source / operations readiness','P0 blocker for release','The URL guard validates DNS but HTTP fetching resolves/connects separately; the known DNS-rebinding gap remains. Source entries have content hashes but no approval/version eligibility lifecycle. RLS and migration execution need database evidence. [E06/E13/E14]','Use a guarded connection/egress path, approved source snapshots and authoritative pilot data. Run isolation, migration, backup/restore and model smoke tests before release. Verify transport/storage controls in the actual hosting environment.'),
]
for name,priority,evidence,fix in findings:
    h(name+' — '+priority,2); p(evidence); p('Required work: '+fix)
p('Additional reachability gap: input_generator.py defines admin endpoints but is not included in main.py. Its unit-level code should not be counted as an available application feature until it is intentionally registered and tested. Crosswalk is an explicit HTTP 501 placeholder and must not be presented as a completed standards-crosswalk feature. [E15]')

page(); h('4. Proposed solution and data flows')
h('4.1 Options and recommendation',2)
table(['Option','Strengths','Costs / risks','Assessment'],[
('Use current application with manual delivery tracking','Fastest internal demonstration; minimal new UI.','Cannot meet project-scope authorization, configurable templates or integrated acceptance. Manual work does not close a P0 requirement.','Useful only as a bounded demo, not a compliant P0 release.'),
('Extend the existing modular application','Reuses generation, review, RLS and export work; keeps one tenant and audit history.','Requires cross-cutting authorization, revision and QA contracts before feature teams proceed.','Recommended; estimates in this report use this option.'),
('Build a separate SaaS product or rewrite','Could design subscriptions and templates from a clean starting point.','Duplicates engine/review/export controls and introduces customer migration; contradicts the single-foundation goal.','Not justified by this PRD. Not included in estimates.')],[1.4,1.85,2.3,1.45])
h('4.2 Component and ownership model',2)
table(['Boundary','Responsibilities / additions'],[
('Platform control plane','Organization creation/reuse, plan definitions, published template distribution and explicit scoped staff grants. Platform administration does not imply automatic tenant-content access.'),
('Tenant delivery plane','Projects, project members/permission bundles, sources/snapshots, spines/revisions, findings, exact-revision review, release exports and delivery/acceptance.'),
('Configuration service','Immutable published TemplateVersion; allowed organization/project overrides; resolved configuration snapshot. Precedence: platform → published template → permitted organization settings → approved project override.'),
('Generation and MCP services','Existing provider/graphs and proposal services behind shared authorization. Persist project/revision/config/source scope on jobs; candidates remain application supplied. Source content is untrusted data.'),
('Release service','One readiness policy for submit/approve/publish/export. Pin rows, mappings, source versions, prompt/model/config/export profile references and content fingerprints. Release facts are immutable.'),
('Commercial services','P0: service mode, agreement reference and manual allowance/usage. P1: plan/seat/feature entitlements and reservation/reconciliation ledger. P2: billing adapter and hybrid service requests.')],[1.45,5.55])
p('Logical ownership: Organization → Project → Spine → Revision → Rows + Mappings + Findings. Reference snapshots/configuration versions are linked to a revision; jobs and usage link to tenant, project and actor. Keep national rows at fourteen columns; optional template fields belong in governed extensions and output adapters. This is a proposed logical model, not a finalized migration or API schema.')
h('4.3 Managed delivery and failure flow',2)
table(['Step','Required state / transaction behavior'],[
('1. Intake / provision','Admin creates or reuses tenant; PM records scope/agreement, owner, due date, service mode, allowance and project assignments. Authorization validates tenant and project grants.'),
('2. Resolve configuration','Choose published template and approved source snapshots. Persist effective configuration and candidate references before generation; reject invalid overrides.'),
('3. Execute job','Create scoped job; reserve allowance when applicable; worker checkpoints attempts and produces a new DRAFT. Persist source-row disposition, findings and model/prompt lineage; never auto-approve.'),
('4. Correct / unpack','Creator reviews evidence; approved MCP proposals use operation IDs, row revision checks and normalized readback. On interruption, reconcile committed writes before resuming.'),
('5. Review / release','QA checks schema/mappings/HOLD; assigned independent SME reviews exact content fingerprint. Publisher rechecks readiness and publishes an immutable release. Changed content needs a new draft and review.'),
('6. Deliver / accept','Export the approved release snapshot, record artifact hash and recipient/delivery reference, then record client feedback/acceptance or a scoped change request.'),
('7. Failure / rollback','Failed operations stay failed or explicitly ambiguous until reconciled. Expired worker leases recover safely. Stop rollout on isolation, mapping-loss or release-gate failure; disable new features and restore verified backups if needed.')],[1.45,5.55])
p('Enterprise transition uses the same tenant: activate an agreed plan/service mode, invite customer administrators, assign project responsibilities and expire unnecessary Academian grants. Preserve tenant ID, projects, source versions, approvals and releases. Enable hybrid grants per agreed project/service request. No automatic charge or conversion is part of P0.')

page(); h('5. Development plan and dependencies')
p('Start with shared access, revision and configuration contracts. Projects determine scope for jobs, sources, audit and usage; implement them before dashboard and commercial features. Template/source pinning and mapping preservation must precede the final review/export integration.')
table(['Window¹','Deliverable and lead roles','Exit evidence'],[
('Week 1','Architecture + backend + QA: reproduce G01–G08; confirm pilot data/templates; verify disposable PostgreSQL migrations and RLS; settle project permission and release contracts.','Two tenants and two projects with denied cross-scope reads/writes; tested fixes prioritized; pilot scope and re-estimated backlog.'),
('Weeks 2–3','Backend/frontend: tenant setup, project CRUD/team/status, service mode and allowance; versioned presets and configuration preview; source snapshot eligibility.','PM creates a scoped project; two presets differ without code changes; disallowed overrides rejected; sources pinned.'),
('Weeks 3–4','Backend/full stack: queued generation/K-12 wiring, registry/source candidates, mapping-aware revision copy, findings/editor and MCP operation recovery.','Representative source rows accounted for; interrupted job/proposal reconciles without duplicates; mapping/K-12 metadata preserved.'),
('Weeks 4–5','Frontend/backend/QA: shared QA gate, SME queue/review, publish/export consistency, project progress, delivery/acceptance.','One complete representative spine approved by SME and exported from the same locked release; acceptance recorded.'),
('Weeks 6–8','QA/operations/engineering: failure/isolation regression, accessibility/error handling, backup/restore rehearsal, UAT corrections and runbooks.','All P0 acceptance gates pass; delivery lead accepts workflow and operations owner accepts recovery evidence.'),
('Next 8–11 weeks: P1','Organization administration/invitations; richer templates/sources/taxonomy; plan/seat/feature controls; metering/reconciliation; governance and notifications; operational hardening.','Tenant-scoped self-administration and enforced limits; reconciliation and restore evidence; same-tenant commercial conversion demonstrated.'),
('Next 12–16 weeks: P2','Self-service onboarding, billing/renewals, advanced builder/workflows, selected integrations, hybrid services, analytics and advanced security/resilience.','Customer journey passes onboarding-to-renewal/exit; billing webhooks and credits reconcile; approved SLO/DR tests pass.')],[1.15,3.25,2.6])
p('¹ Relative scheduling proposal, not dated commitments. P0 assumes partial overlap between work streams after the Week 1 contracts. The PRD Week 3 demo can be an interim milestone using a bounded national-spine path; it must not be labeled a full release if K-12, templates, project security or recovery remain open.')
p('Rollout: use controlled presets and a feature-flagged pilot tenant first; then a second tenant to validate independence. Apply additive migrations, backfill existing spines into explicit projects, verify membership and counts, then enforce required project links. Keep previous app/config versions available. Do not roll back by deleting customer revisions or audit records. Product/delivery, security and operations sign-off are proposed future human responsibilities; none is granted by this report.')

page(); h('6. Acceptance and release gates')
table(['Gate / PRD link','Required demonstration','Evidence owner¹'],[
('Isolation — F01/F02/F14; PRD §11','Two tenants plus assigned/unassigned projects: direct-ID access denied for rows, versions, sources, jobs, exports, retrieval and MCP. Test viewer access to draft/approved versions on a spine that also has a published version. Run with the non-owner runtime DB role.','Backend + QA'),
('Configuration — F04; PRD §11','Two published template versions produce distinct allowed inputs/extensions/output profiles without code changes; national fourteen headers remain fixed. Changing a template does not change an existing revision.','Architecture + QA'),
('Source and mapping — F06/F10/F11/F12','Approved snapshot-only selection; IDs/text/URIs copied from authorized candidates; missing IDs flagged. Account for all scoped source rows. Clone/regenerate retains approved mapping lineage and K-12 metadata.','AI/backend + SME'),
('USMO quality — F11/F13','Representative golden set checks one measurable action, correct Bloom demand and conserved source scope; vague verbs, duplicate rows and unsupported mappings surface as findings/HOLD. SME resolves ambiguous quality judgments.','SME + QA'),
('Recovery — F14; PRD §11','Interrupt before/after checkpoint, human approval, row commit and proposal outcome commit. Resume/readback produces no duplicate write and no false completed state; stale revisions conflict.','Backend + QA'),
('Review / release — F15/F16','Creator corrections invalidate affected review; changed mappings/source dependencies require re-review. Blocking findings prevent publication/export. Authorized human SME and publisher actions apply to exact revision/fingerprint.','QA + SME'),
('Delivery / acceptance — F03/F08/F17','PM records agreement, due date, team, allowance, delivery artifact/hash, feedback and acceptance; status and ownership visible. Usage attribution stays scoped.','Delivery lead'),
('Operations — F17/F26','Migrate clean DB and upgrade fixture; real provider/source smoke test; backup/restore and rollback rehearsal; error and usage observation; accessible labels and actionable failure states.','Operations + QA'),
('Enterprise conversion — F18–F23','Existing tenant converted without copying data; customer grants added, obsolete staff access revoked, plans enforced server-side, usage and billing reconciled, exit/retention rules tested. P1/P2 gate, not P0.','Product + QA')],[1.5,4.4,.9])
p('¹ Proposed accountable roles; named owners and acceptance targets must be assigned before delivery. Pilot latency, job volume, cost, first-pass approval, coverage, rework and on-time delivery targets are not specified numerically in the PRD. Capture a baseline during discovery and agree limits before release; do not invent enterprise SLOs.')

page(); h('7. Estimates, staffing and cost model')
p('All estimates are incremental work on the inspected repository, in person-days (one person-day = eight working hours). Ranges include design, implementation, review, integration and routine testing. Separate release/UAT packages cover cross-feature regression, recovery and handover; they do not repeat routine feature testing. Contingency covers integration/rework uncertainty and is applied once per phase. Calendar estimates already include reduced effective capacity; do not add a second productivity multiplier to effort.')
h('7.1 P0 Managed pilot — detailed work packages',2)
p0=[
('P0-01','Discovery, risk reproductions and access/security fixes','F01/F02/F26; G01/G08',8,12,'Start'),
('P0-02','Tenant/project administration, assignments, scope/status/agreement','F01/F02/F03',12,18,'P0-01 contracts'),
('P0-03','Versioned controlled presets, override rules and preview','F04; G06',8,12,'P0-01 contracts'),
('P0-04','Source eligibility/snapshots, K-12 inputs/candidates and job wiring','F05/F06/F10/F11; G03/G07',8,12,'P0-02/03'),
('P0-05','Revision/mapping/K-12 preservation and export bridge','F09/F12/F16; G02/G03',8,12,'P0-03/04 contracts'),
('P0-06','Persisted QA/HOLD, correction, review and release gates','F13/F15/F16; G04',10,14,'P0-03/05'),
('P0-07','MCP operation ledger/readback; interrupted-job recovery','F14; G05',8,12,'P0-01/02'),
('P0-08','Project dashboard, delivery/acceptance, allowance/basic usage/audit','F03/F07/F08/F17',6,10,'P0-02; P0-04 events'),
('P0-09','Integrated isolation/recovery regression, UAT, restore and handover','Cross-cutting P0 release gates',10,14,'P0-04 through P0-08'),
]
table(['Package / scope','Traceability','Days','Dependency'],[(i+' '+n,f,f'{a}–{b}',d) for i,n,f,a,b,d in p0],[3.05,1.65,.65,1.65])
p('P0 base: 78–116 person-days (624–928 hours). Add 20% contingency: budget 94–140 person-days (752–1,120 hours), rounded up at phase level. Includes one representative project and two controlled presets, not an advanced builder, broad catalog population or a full subscription product.')
h('7.2 P1 enterprise foundation — additional effort',2)
p1=[('Organization admin, invitations, scoped delegation and notifications',20,30,'F01/F02/F03/F08/F15'),('Richer template/schema assignments, source/taxonomy version controls',14,22,'F04/F05/F06'),('Plan catalog and server-side seats/features/allowances',18,26,'F07/F19'),('Usage reservations, actual consumption, warnings and reconciliation',16,24,'F17/F20'),('Retention/export/delete policy implementation and audit reporting',12,18,'F17/F23'),('Retrieval/USMO evaluations, targeted correction and review enhancements',14,21,'F09–F13/F15'),('Queue/monitoring, security, backup/restore and foundation release tests',16,24,'F14/F26')]
table(['Workstream','Days','PRD coverage'],[(n,f'{a}–{b}',f) for n,a,b,f in p1],[4.3,.8,1.9])
p('P1 base: 110–165 person-days. With 20% contingency: 132–198 person-days. Planned duration: an additional 8–11 weeks. Depends on P0’s project/config/release contracts; metering and entitlements must precede billable self-service.')
h('7.3 P2 self-service and advanced expansion — additional effort',2)
p2=[('Customer registration/onboarding, terms and in-place conversion',12,18,'F18'),('Billing/invoicing, renewal/expiry, upgrades, credits and reconciliation',28,42,'F19/F20/F21'),('No-code template builder, conditional workflows and advanced review',28,42,'F04/F09/F13/F15'),('Selected source/export connectors and external MCP integration',26,40,'F06/F16/F24'),('Hybrid service request, agreement and scoped staff responsibility',16,24,'F22'),('Enterprise quality/cost/utilization analytics and reports',18,26,'F25'),('SSO/MFA expansion, customer governance, DR/availability and release testing',32,48,'F02/F23/F26')]
table(['Workstream','Days','PRD coverage'],[(n,f'{a}–{b}',f) for n,a,b,f in p2],[4.3,.8,1.9])
p('P2 base: 160–240 person-days. With 25% contingency: 200–300 person-days. Planned duration: an additional 12–16 weeks. P2 is lower-confidence because integration count, billing policy, template-builder breadth and resilience targets remain unspecified.')
h('7.4 Staffing, schedule and budget interpretation',2)
table(['Role','Planning allocation','Main responsibility'],[
('Backend engineers','2.0 FTE','Projects/authz, revision/source contracts, commercial services and APIs.'),('Frontend engineer','1.0 FTE','Project/configuration/editor/review/delivery workflows.'),('Full-stack / AI engineer','1.0 FTE','Generation/K-12/MCP integration and evaluations.'),('QA engineer','1.0 FTE','Risk-based regression, isolation, recovery and UAT evidence.'),('Solution architect','0.4 FTE','Shared contracts, security/release decisions and technical review.'),('DevOps / operations','0.2 FTE','Disposable environments, pipeline gates, backup/restore and monitoring.'),('Product / delivery coordination','0.2 FTE','Scope decisions, acceptance criteria and pilot coordination.')],[2.05,1.1,3.85])
p('Total assumed allocation: 5.8 FTE. At five working days/week and 75% effective capacity, approximately 21.75 person-days/week are available. Budgeted P0 effort implies approximately 4.3–6.4 capacity weeks; dependencies, UAT and stabilization make 6–8 elapsed weeks a safer plan. Four calendar weeks provide about 87 effective person-days, below the contingency-backed P0 minimum. With only two engineers and shared QA, expect materially longer delivery; do not scale dates by headcount alone.')
p('SME and customer decision time is an additional dependency, outside the engineering budget: assume access to a named SME for approximately 3–5 person-days during P0 and prompt product decisions. Formal security certification, specialist external penetration testing and legal/commercial work are excluded. Engineers remain responsible for ordinary application security testing.')
p('No rate card or hosting volume was supplied, so a currency total would imply unsupported precision. Labor cost = phase budgeted person-days × agreed blended daily rate, or sum each role’s person-days × that role’s rate. Ongoing cost = model consumption + hosting/database/storage + observability/backups + support + any payment/integration fees. Measure real model tokens/cost per project before pricing subscription credits; job count alone is not AI-cost metering.')
p('Estimate exclusions: legacy production-data remediation beyond a bounded project backfill, large-scale licensed-source acquisition/catalog cleansing, broad OCR/document ingestion, unspecified connector proliferation, bespoke customer migrations, multi-region active-active architecture, formal compliance certification, localization, tax/legal design and customer content-authoring labor. These are change-controlled additions if required. P2 assumes one billing provider, up to two prioritized connectors and one initial enterprise identity integration; materially larger scope requires re-estimation.')

page(); h('8. Assumptions, decisions and risks')
table(['Decision / assumption','Proposed owner¹','Needed by / effect'],[
('Pilot dataset and schema: one bounded client spine; confirm national/K-12 delivery path and two required templates.','Product + SME','Discovery. All P0 ranges assume one representative scenario; broad parity is excluded.'),
('Configurable output must preserve the national fourteen-column export. Additional schemas use extensions/output profiles.','Product + architecture','Before template work. Arbitrary replacement of national schema conflicts with repository policy.'),
('Project membership and publisher/reviewer separation rules; treatment of organization/platform staff.','Product + security','Before project/authz contracts. Default to explicit grants and no implicit cross-project content access.'),
('Authorized PostgreSQL test/runtime access, disposable DB and AWS model access available.','Operations','Discovery. Missing access prevents isolation/live readiness evidence and can extend elapsed time.'),
('Pilot sources, authoritative IDs/URIs, rights and approved reference catalogs supplied promptly.','Content owner + SME','Before generation integration. Engineering cannot invent IDs or certify source licenses.'),
('Existing customer data / migration volume unknown; baseline runtime deployment not verified.','Operations + product','Discovery. Verify actual data, hosting and historical usage before planning production cutover.'),
('Subscription allowances, seats, overage/credit policy, billing provider and renewal/exit rules unresolved.','Product + commercial','Before P1 entitlement design / P2 billing. No automatic billing in pilot.'),
('Retention/legal holds, SSO policies, SLO/RPO/RTO and support hours unspecified.','Security + operations + product','Before corresponding P1/P2 design. Estimates assume modest single-region resilience, not an unstated regulatory obligation.'),
('Four engineers and QA available together; source/SME/product responses timely.','Engineering + delivery','Before committing dates. Re-estimate after the initial technical spike.')],[3.7,1.2,2.1])
p('¹ Proposed roles, not confirmed named owners. These are planning assumptions and open decisions, not accepted product requirements.')
table(['Risk','Mitigation / decision trigger'],[
('Reuse proves shallower than expected','Week 1 end-to-end spike and risk reproductions; extend timeline or reduce pilot volume/customization if blockers remain. Do not remove security or approval gates.'),
('Late discovery of mapping loss or release drift','Pin release dependencies; test clone/regenerate/export on approved CRE mappings and K-12 metadata before UAT.'),
('Duplicate or ambiguous writes after interruption','Operation ledger, idempotency keys, readback/reconciliation and deliberate crash-window tests.'),
('Schedule compressed to four weeks','Treat as a limited demonstration until all P0 gates pass; agree reduced scope explicitly and re-estimate after discovery.'),
('Usage/billing cannot be reconciled','Persist reserved and actual consumption with unique operation keys before enabling paid self-service. Expose authorized manual reconciliation.'),
('External source/model access is unavailable','Use clearly synthetic fixtures for development; require real-source/live-provider evidence before client delivery.')],[2.3,4.7])
p('Planning recommendation: fund the discovery and P0 increment first, then re-baseline P1/P2 with measured pilot job sizes, quality, cost and operator effort. This report supplies the reviewable plan; implementation and production publication remain separate work.')

page(); h('Appendix A. Repository evidence register')
p('Paths are relative to repository root. Symbols provide stable search points; line numbers are baseline navigation aids and may shift after edits. Evidence is from active code unless explicitly labeled historical.')
evidence=[
('E01','backend/app/db/models.py:32,41,69,118,137,179,226','MembershipRole, Tenant, TenantMembership, Spine, SpineVersion, SpineRow, AuditEvent. Tenant/spine hierarchy and four-role model; no Project, template or subscription entities found in active model/service searches.'),
('E02','backend/app/api/deps.py; backend/app/services/identity.py; backend/app/core/security.py; backend/app/db/session.py','authenticated_principal, require_roles, resolve_principal, session-bound JWTs and transaction-scoped app.tenant_id.'),
('E03','backend/app/services/spine/authoring.py:180,193,300; backend/app/services/spine/review.py:157,174; backend/app/api/routes/spines.py:177','Version lookup/row reads; clone fields; assigned SME approval and writer publication; REST row path. Protected-status authoring checks exist, but revision visibility/copy gaps remain.'),
('E04','backend/app/services/spine/contract.py:126; backend/app/agents/generation_graph.py:120','CSV_HEADER, mechanical_check, validate_field_write and graph _check field-name mismatch.'),
('E05','backend/app/services/generation/models.py; jobs.py:29; runner.py:56; backend/app/workers/generation_worker.py','GenerationJob/JobStatus, enqueue/read/retry, raw-output checkpoint, run_job and per-tenant polling worker.'),
('E06','backend/app/services/sources/library.py; backend/app/services/crawl/; backend/app/services/evidence/; backend/app/core/url_guard.py:130','Tenant text/URL sources, hashes/bindings, crawl records, verbatim evidence and validation-then-fetch URL path.'),
('E07','backend/app/services/usmo/models.py; concepts.py; backend/app/services/catalog/; backend/app/services/taxonomy/; backend/app/services/enrichment/service.py','Tenant catalog/registry authority, concept/alignment proposals and human decisions; enrichment assert_no_approved_mappings guard.'),
('E08','backend/app/api/routes/k12.py:87; backend/app/services/k12/service.py:61,137; backend/app/agents/k12_graph.py; backend/app/services/k12/{assessment,build,fill}.py','K-12 request wiring and five-column national projection; USMO quality/build/fill/repair helpers; source extracts/candidates optional at service boundary but not supplied by route.'),
('E09','backend/app/mcp/{server,tools}.py; backend/app/services/mcp/{models,proposals,reads,tokens,audit}.py','Stdio transport, read/write credentials, stored human proposals, issuer/approver separation; approval and write/result commits are separate.'),
('E10','backend/app/services/export/{national,cre}.py; backend/app/export/cre/{profile,resolve,builder}.py; assets/cre_usmo_v1.json','Approved/published export gates, CRE-specific viewer check, catalog/USMO resolution and versioned workbook profile. Current data loading and end-to-end export remain unverified.'),
('E11','frontend/app/{page,library/page,reviews/page,spines/new/page}.tsx; frontend/app/spines/[spineId]/page.tsx; frontend/components/{GenerationPanel,SpineRowsEditor,ExportButtons}.tsx','Actual navigation, spine list, editor and national generation UI; SME review pages. AI-assisted review has a placeholder; project/template/commercial screens not found.'),
('E12','backend/app/services/llm/bedrock.py; backend/app/services/llm/provider.py; backend/app/core/config.py','Provider returns text, not a persisted metering ledger. Configured limits/model selection are useful controls but do not implement customer plans.'),
('E13','docker-compose.yml; backend/pyproject.toml; backend/app/core/config.py; docs/adr/ADR-007-single-instance-envelope.md','PostgreSQL/API/worker/frontend stack and current single-instance boundary. Compose is local infrastructure, not evidence of a tested production deployment.'),
('E14','backend/alembic/versions/0001_foundation.py through 0012_k12.py; backend/tests/conftest.py; backend/tests/test_tenant_isolation_db.py','RLS migrations and opt-in owner/runtime DB fixtures. Current migration file chain reaches 0012_k12; historical changelog mentions only 0011.'),
('E15','backend/app/main.py; backend/app/api/routes/input_generator.py; backend/app/api/routes/crosswalk.py','Input generator endpoints exist but are not registered in the application factory; crosswalk route is a 501 placeholder.'),
('E16','docs/Spine-Platform-PRD.md; docs/CHANGELOG.md; docs/phase-1-decisions.md; AGENTS.md','Context and invariants only. Legacy/reference implementation claims and historical test totals do not substitute for inspection/testing of active code.'),
]
table(['Ref','Repository location','Evidence / limitation'],evidence,[.45,3.2,3.35])

page(); h('Appendix B. Verification record')
verification_path=OUT/'verification.json'
v=json.loads(verification_path.read_text(encoding='utf-8-sig')) if verification_path.exists() else {}
table(['Check','Result / interpretation'],[
('Frontend unit/component tests','npm test -- --reporter=dot: 7 files passed, 33 tests passed. This verifies existing test assertions, not complete PRD workflows.'),
('Backend test run',v.get('backend','Full suite attempted. Completion not established at report generation; do not use historical counts as current results.')),
('Database / RLS tests','Require ACADEMIAN_TEST_DATABASE_URL and ACADEMIAN_TEST_OWNER_URL. No migration or destructive fixture operation was run against an independently supplied database during this review. Skipped database tests are not passing isolation evidence.'),
('Live Bedrock','Opt-in ACADEMIAN_LIVE_BEDROCK test was not intentionally enabled. No new live model call was authorized/performed as part of this review.'),
('Production / performance','No deployed system inspection, load test, SSO verification, security certification or backup/restore execution. Deployment, encryption and recovery claims remain unverified.'),
('Static inspection','Reviewed active models/services/routes, frontend screens, migration files and tests. Targeted source findings are documented in Section 3 with evidence references.'),
('Document validation','DOCX package/text structure and F01–F26 coverage checked after generation; estimate arithmetic checked by the generator. Visual rendering could not be completed: LibreOffice is unavailable and Microsoft Word automation failed because this execution session has no usable Office logon session. Page layout has not been visually verified.')],[1.6,5.4])
p('Review limitation: static code evidence can identify omissions and likely defects, but cannot certify production correctness. Before committing the delivery plan, close Week 1 access/data decisions and rerun the blocked verification with a disposable authorized database and representative source data.')

assert len(features)==26 and len(set(f[0] for f in features))==26
assert (sum(x[3] for x in p0),sum(x[4] for x in p0))==(78,116)
assert (sum(x[1] for x in p1),sum(x[2] for x in p1))==(110,165)
assert (sum(x[1] for x in p2),sum(x[2] for x in p2))==(160,240)
doc.core_properties.title='Skills Spine Managed & Enterprise — PRD Implementation Review'
doc.core_properties.subject='Gap analysis, development plan and estimates'
doc.core_properties.author='Academian Solution Architecture'
doc.core_properties.keywords='Managed, Enterprise, PRD, gap assessment, estimates'
path=OUT/'Academian_Skills_Spine_PRD_Review_Development_Plan_Estimates.docx'
doc.save(path)
print(path.resolve())
print(dict(Counter(f[2] for f in features)))

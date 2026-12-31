# Local identities to Cognito migration

Status: implementation and synthetic tests only. No authorized roster, user pool,
app client or live migration was supplied. No real account was read, created,
invited, reset, linked or migrated. This runbook is for a separately authorized
operator migration after deployment prerequisites in
[IDENTITY-AND-ACCESS.md](IDENTITY-AND-ACCESS.md) are satisfied.

## Preparation

1. Obtain an authorized **password-free** export of existing application UUIDs,
   active tenant memberships, system roles, custom-role assignments and contact
   addresses for invitations. Keep this roster outside the repository. Review
   duplicate emails, inactive accounts, shared accounts and role conflicts with
   tenant administrators. Preserve existing application IDs and content ownership.
2. Reconcile source schema and Phase C default-tenant backfill before loading
   identities. Do not stamp an unknown production schema or infer tenants from
   an email domain. Review tenant allocation and custom grants explicitly.
3. Configure the single pool/public client, access-token tenant claim, scope,
   revocation and approved JWKS egress. Existing active application memberships
   remain authoritative; pool attributes do not grant roles.
4. Use a designated least-privilege Cognito identity administrator to create or
   invite approved accounts. Use user-specific password setup/reset or an
   approved federated identity flow. Never copy password hashes, import shared
   bootstrap passwords or enable the legacy identity bridge. No user-migration
   password-validation Lambda is introduced by this plan.
5. Retrieve each subject from the configured pool through an authenticated
   administrator lookup after verifying the intended identity and account state.
   Never infer a subject from email or accept a browser-supplied subject mapping.
   Complete required invitation/verification steps. Tenant administrators review
   the application-ID-to-subject mapping and expected memberships.

## Subject binding interface

`spine_platform.auth.onboarding` binds **existing** application users to externally
verified Cognito subjects. It does not create users, memberships, roles, Cognito
accounts or governed IDs. A manifest contains exactly:

```json
[
  {
    "user_id": "20000000-0000-4000-8000-000000000001",
    "cognito_sub": "synthetic-example-only-obtain-real-subject-from-configured-pool",
    "memberships": [
      {"tenant_id": "10000000-0000-4000-8000-000000000001", "role": "CREATOR"}
    ]
  }
]
```

The IDs above are synthetic format examples, not account or tenant creation
instructions. No password, hash, token, client secret or email field is accepted.
The manifest is identity data and belongs in controlled operator storage, not git.
It lists the approved memberships being reconciled; the tool validates those
entries and does not delete or modify additional memberships.

From the repository root, with target `PYTHONPATH` and the separate migration
Secrets Manager ARN/CA configured for that command:

```powershell
.\backend\.venv\Scripts\python.exe -B -m spine_platform.auth.onboarding C:\secure\reviewed-identities.json
```

This is a **dry run**. The database login must have `spine_migrator` membership;
runtime API/worker credentials cannot perform this operation. The tool assumes
`spine_schema_owner` only inside its transaction, checks each active user and
expected active tenant membership/role, and refuses an existing different
subject link or a subject already bound elsewhere. It locks identities and
memberships while reconciling and validates all mappings before writing any.
On any drift, the transaction aborts. Output reports counts without subjects,
tokens or user records. Record the operator, manifest digest, authorization and
result in the organization's controlled migration record.

After reviewing the dry-run result and receiving migration authorization, the
operator can repeat the command with `--apply`. The update changes only
`users.cognito_sub`; repeat application of the same mapping is idempotent.
It preserves passwords as inaccessible legacy storage pending separately
authorized retention cleanup; the new application never authenticates with them.
It preserves application IDs, email, roles, memberships, content, approvals and
audit history. New application-user/membership provisioning remains a separate
administrative process; this tool intentionally does not infer or auto-grant it.

## Validation and cutover

Stage synthetic CREATOR, SME_REVIEWER, ADMIN, VIEWER and restricted custom-role
accounts before the real roster. Validate:

- code/PKCE sign-in, access scope, refresh rotation, key refresh and fixed issuer;
- tenant hostname/header agreement and denial of another tenant's resources;
- exact application identity and tenant role, without global-role/claim escalation;
- inactive user/tenant/membership rejection and next-request permission changes;
- creator ownership, assigned SME decisions, viewer publication boundaries and
  custom-role narrowing after Phase E wires business routes;
- local API family revocation across tenants, fresh-session success, browser
  token removal and hosted logout after Phase H;
- unchanged approved content, national/CRE export parity and retained ownership.

Freeze legacy identity administration during the reviewed binding/cutover window;
reconcile a final delta, apply the approved mapping atomically, switch the browser
to Cognito and monitor sanitized authentication failures. The old local login and
password-change endpoints are absent in the target. Require successful staging
evidence and operator approval before any production cutover. Neither this
document nor phase approval authorizes that deployment.

## Recovery and retention

Before binding, record the existing subject-link state in controlled storage.
If validation fails, stop rollout and retain the existing deployment under the
approved operational plan; do not enable a development bypass. Reversing subject
links or disabling pool accounts needs a reviewed operator action with identity
reverification. Do not silently relink an existing subject, resurrect an inactive
membership or weaken FORCE RLS. No automated destructive downgrade is supplied.
Retire legacy credential storage only after the approved retention/recovery
window, and never copy those credentials into migration artifacts or traces.

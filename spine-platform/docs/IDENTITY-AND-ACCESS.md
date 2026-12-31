# Identity and access

Phase D implements API authentication for one Cognito user pool. Deployment,
real user migration, browser login and application-route porting are separate
gates. No pool, client, trigger, user or AWS resource was created in this phase.

## Token and tenant contract

The API accepts an OAuth **access token** in one `Authorization: Bearer` header.
It does not accept ID tokens, legacy session cookies, development identity
headers, passwords or token-supplied application roles. `GET /health` is the only
public route. Other routes need the global authorization dependency and an
explicit `@protected()` or catalogue capability marker. Unmarked routes deny
access even when the token is valid. `GET /api/v1/me` preserves its reference
response fields; its role comes from the selected tenant membership.

The configured issuer is derived from `SPINE_COGNITO_REGION` and
`SPINE_COGNITO_POOL_ID`; no token field can choose a key URL. PyJWT validates RS256,
signature, issuer, expiry and issued-at time. The API also requires:

- `token_use=access`, the configured public `client_id`, and the
  `spine-api/access` resource-server scope;
- integer `exp`, `iat`, `auth_time`, with authentication no later than issuance;
- nonempty opaque `sub` and `origin_jti` strings, at most 256 characters;
- signed `custom:tenant_ids`, a list of application tenant UUID strings or a
  JSON-encoded list, containing 1–64 unique IDs;
- if an access-token `aud` is present, exactly `https://` plus `SPINE_API_HOST`.

Tokens over 16 KiB, alternative algorithms and header-supplied key instructions
are rejected. Cognito subjects are opaque: migration `0003_identity` widens the
legacy `cognito_sub` column to text instead of assuming its format is a UUID.
The unique constraint is preserved.

Tenant selection is a separate authorization check:

| Request host | Required selection |
|---|---|
| Exact `SPINE_API_HOST` | One `X-Tenant-Id` UUID in the signed allowlist |
| `<slug>.SPINE_TENANT_DOMAIN` | Slug resolved against active memberships in the signed allowlist |
| Tenant hostname plus header | Both must resolve to the same tenant |
| Anything else, nested slug or repeated host/tenant header | Denied |

The API ignores `X-Forwarded-Host` and development identity headers. Configure the
front door to preserve the verified application hostname and strip untrusted
forwarding headers. Tenant hostname/header knowledge alone grants no access.
Every lookup uses a non-owner `TenantSession` and FORCE RLS under one candidate
tenant UUID. The API database role must be `spine_api`, not worker, human writer,
reference importer, migrator or schema owner. No global membership-reader role
or broad RLS exception was introduced.

Only an existing, active user with the exact verified subject, active membership
and active tenant can authenticate. There is no email linking or automatic
account creation. Removing/deactivating memberships or changing roles takes
effect at the next request. Signed tenant claims are a ceiling, never a grant.

## Authorization

The bundled 30-capability catalogue is frozen from Phase A and parity-tested.
`users.role` remains legacy migration data and is not read by runtime code.
`tenant_memberships.role` selects CREATOR, SME_REVIEWER, ADMIN or VIEWER behavior.
Custom-role assignments and permissions are read from the selected tenant on
every request. An assignment narrows its matching base role; an inactive,
mismatched or invalid assignment yields no capabilities rather than falling back
to the system role. ADMIN bases, `admin.*`, SME-directory access, SME assignment,
publish and delete are never grantable through custom roles.

Resource-policy helpers retain the reference rules for later route integration:
creators read/mutate their own spines; admins have tenant-wide spine access;
reviewers read assigned or previously reviewed non-draft spines and may patch
assigned rows; viewers read published spines. Review decisions require the
currently assigned reviewer's identity and SME_REVIEWER role; ADMIN is not an
automatic reviewer. Reference review visibility additionally allows viewers to
read reviews of approved/published spines. Cross-tenant resources always deny.
Business lifecycle and frozen-version checks remain enforced by Phase C's
database guards and must also be wired into Phase E routes. These helpers do not
approve, publish or execute agent changes.

## Keys, errors and logout

JWKS retrieval uses the issuer's exact HTTPS `/.well-known/jwks.json` endpoint,
verified TLS, no redirects or environment proxy, a three-second HTTP timeout,
64 KiB response limit and at most 16 unique RSA signing keys. Public keys cache
for five minutes, refresh on an unknown key ID, and refreshes are limited to one
per second per process. Expired keys are never used as an outage fallback.
Each process has its own cache. Unknown-key request floods cannot erase an
otherwise valid cache. Front-door rate limiting remains a deployment task.

Missing credentials return 401 `AUTH_REQUIRED`; invalid tokens return 401
`INVALID_TOKEN`; invalid tenant/membership selection returns 403 `TENANT_DENIED`;
capability denial returns 403 `FORBIDDEN`; identity/key/database unavailability
returns 503 `AUTH_UNAVAILABLE`. Responses use the existing `{"error": ...}`
envelope. Authenticated/error responses use `Cache-Control: no-store`; 401 also
sends `WWW-Authenticate: Bearer`. Errors never include the token, SQL parameters,
provider response or underlying exception text.

`POST /api/v1/auth/logout` returns 204 after committing a local revocation of the
current Cognito refresh-token family. A SHA-256 fingerprint of issuer and
`origin_jti`, associated with the user, is stored; raw access/refresh tokens are
never persisted. Revocation is checked on every request and spans the user's
tenants. Other users and separately authenticated sessions remain valid.
API-only SECURITY DEFINER functions expose only the required boolean check and
actor-bound revocation; direct runtime access to the global identity store is
revoked. They use static, schema-qualified SQL and a pinned search path, retaining
membership/tenant RLS. The worker cannot invoke them. The revocation function
checks that transaction actor ID equals the verified subject's application ID.

This is **local API logout**, not a claim of calling Cognito's revoke endpoint or
clearing managed-login cookies. Phase H must clear browser tokens and complete
the hosted logout flow. A deployment must keep refresh-token family revocation
semantics compatible with its rotation configuration. Do not purge revocations
at access-token expiry: retain through the maximum refresh-family lifetime and
clock margin, with a reviewed identity-administration cleanup job. Cognito-side
administrative revocation alone is not instantly visible to an offline JWT
verifier; use application user/membership deactivation for immediate API denial.

## Deployment prerequisites and egress

Set only the non-secret identifiers in `.env.example`. The database connection
comes from `SPINE_DATABASE_SECRET_ARN` and verified TLS with `SPINE_DB_CA_FILE`.
The application does not load `.env` files. Set `SPINE_ENV=production` in deployed
tasks: missing identity configuration aborts startup. Local mode can expose
liveness while unconfigured, but business authentication fails closed.
Legacy identity-bridge and bootstrap-password environment settings are rejected;
there are no local password authenticators or default accounts in the target.

Before an authorized deployment:

1. Configure one pool and a **public SPA client without a client secret**, code
   flow with PKCE, exact callback/logout URLs, revocation, short access-token
   lifetime and the API resource-server scope. Do not embed a client secret or
   use the old password-login endpoint. Browser implementation belongs to H.
2. Supply the tenant allowlist in **access tokens**, from trusted administration
   data. Clients must not be able to write the authority claim. Cognito access-
   token customization requires a supported feature plan/trigger configuration;
   this phase did not create a trigger. Provisioning that integration is a
   deployment prerequisite, not permission to substitute an ID token or trust a
   request header. The deployment must verify token shapes, scope and
   `origin_jti` against the selected client configuration.
3. Implement reviewed outbound access from the API to the fixed regional Cognito
   JWKS endpoint. Phase B currently denies general public API egress. A concrete
   deployment design is an explicit HTTPS CONNECT egress gateway with a network
   rule allowing the API only to that gateway and a gateway allowlist for the
   exact regional Cognito host on port 443; TLS verification must remain end to
   end. That design needs an explicit configured httpx proxy and matching network
   resources before use (the current client deliberately ignores environment
   proxies). Alternatively approve a dedicated destination-filtered network
   path that supports the current direct HTTPS client. Security-group CIDRs alone
   cannot pin a changing public hostname. **No `0.0.0.0/0` API egress or network
   exception was added.** Without an approved path, key lookup fails closed.
   Gateway/vendor choice and cost need deployment review; no HA/DR is implied.
4. Wire hostname forwarding, header scrubbing, rate limits and API Gateway
   issuer/client/scope authorization. Gateway checks supplement API verification.
5. Apply migrations with the separate migrator secret; give the API only its
   runtime login. Never give browser authentication the human-approval writer.
6. Execute the staging login/refresh/key-rotation/logout/role-deactivation matrix
   against the real pool and approved egress path before cutover. Offline tests
   do not certify a live Cognito deployment or browser sign-in.

AWS source references:
[JWT verification](https://docs.aws.amazon.com/cognito/latest/developerguide/amazon-cognito-user-pools-using-tokens-verifying-a-jwt.html),
[access tokens](https://docs.aws.amazon.com/cognito/latest/developerguide/amazon-cognito-user-pools-using-the-access-token.html),
[opaque subjects](https://docs.aws.amazon.com/cognito/latest/developerguide/amazon-cognito-user-pools-using-the-id-token.html),
[access-token customization](https://docs.aws.amazon.com/cognito/latest/developerguide/user-pool-lambda-pre-token-generation.html),
[PyJWT key retrieval](https://pyjwt.readthedocs.io/en/stable/usage.html#retrieve-rsa-signing-keys-from-a-jwks-endpoint).

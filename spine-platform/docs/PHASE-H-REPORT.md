# Phase H report: frontend

Status: **closed with one recorded exception** (tenant switching is not browser-verified; see
"Exception" below).

## Browser check (headless Chrome, DevTools protocol, dev server on 127.0.0.1:3000, API on 127.0.0.1:8000)

| Check | Result |
|---|---|
| Wrong password | Refused; login page shows "Email or password is incorrect" and stays on /login |
| Login, ADMIN, CREATOR, SME_REVIEWER, VIEWER | Each signs in and reaches /spines |
| /spines (all roles) | Renders; list requests return 200 with the bearer token |
| /library (CREATOR, SME_REVIEWER, ADMIN) | Renders; list returns 200 |
| /library (VIEWER) | Shows "You do not have access to Source Library." (API 403, as designed) |
| /reviews (SME_REVIEWER) | Renders the queue; request returns 200; empty state (no review rows yet) |
| /reviews (CREATOR, VIEWER, ADMIN) | Renders the not-SME notice; no assigned-review request is sent |
| Role navigation | VIEWER sees no Create Spine or Source Library; SME sees SME Reviews |
| Sign out | Clears the session token and returns to /login |
| Console errors (final run) | 0 |
| Unauthenticated API calls (final run) | 0 (the API log for the run shows only 200 and expected 403) |

Screenshots were taken during the check and are in the session scratchpad (not in the repository).

## Bugs found by the browser check and fixed

1. **API base URL.** The ported client used a relative URL, so requests went to the Next dev
   server and returned 404. It now uses `API_BASE_URL` from `lib/config.ts`.
2. **Unauthenticated first requests.** Pages fired data requests before the stored session was
   restored (401). Fixed by an auth gate in `providers/app-providers.tsx` (pages render only when
   signed in; anonymous visitors go to /login/), and by setting the identity header in layout
   effects.
3. **Hydration mismatch** on first load. Resolved by the same gate: the static render and first
   client render both render nothing for protected pages.
4. **Sign-out button contrast.** The button inherited a solid blue global style; it is now
   transparent with muted text.

Regression tests for 1 to 3: `frontend/tests/unit/auth-gate.test.tsx` and
`frontend/tests/unit/api-client.test.ts`.

## Exception: tenant switching not browser-verified

Every seeded account has exactly one tenant, so the tenant chooser and a real tenant switch
cannot be exercised in the browser. Coverage: unit tests for the session replacing the stored
tenant and for the `X-Tenant-Id` header changing after a switch (`session.test.ts`,
`api-client.test.ts`). Browser verification needs an account with two tenant memberships in the
local database. Creating one changes local dev data, so it needs your approval.

## Known gaps carried to later work (not Phase H exit blockers)

- Nav items Dashboard and Published lead to pages that are not ported (Dashboard redirects to the
  spine list).
- Spine create, import, delete, library register/crawl actions and the reviews detail are not
  exercised by this check (their routes are outside slice 1, or need data).
- The static export build was verified by the production build and the static-hosting test; the
  browser check ran against the dev server.

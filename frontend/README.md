# Frontend

Next.js App Router, React 19, TypeScript (strict). It talks to the FastAPI backend in `backend/` over `/api/v1`.

## Setup

Requires Node.js 24 and npm.

```powershell
cd frontend
npm install
Copy-Item .env.example .env.local   # then set NEXT_PUBLIC_TENANT_SLUG
```

`NEXT_PUBLIC_*` values are bundled into the browser. Never put secrets or AWS keys here.

| Variable                   | Purpose                                         |
| -------------------------- | ----------------------------------------------- |
| `NEXT_PUBLIC_API_BASE_URL` | Backend origin, default `http://localhost:8000` |
| `NEXT_PUBLIC_TENANT_SLUG`  | Tenant pre-filled on the login form             |

## Run

```powershell
npm run dev      # http://localhost:3000, needs the backend running
npm run build
npm run start    # serves the production build
```

## Quality gates

Run these before committing. Each command was verified to pass.

```powershell
npm run lint          # ESLint (Next.js core-web-vitals + TypeScript rules)
npm run typecheck     # tsc --noEmit
npm run format:check  # Prettier check; `npm run format` writes fixes
npm test              # Vitest + React Testing Library, single run
npm run build         # production build, includes type checking
```

`npm run test:watch` runs Vitest in watch mode.

## Structure

- `app/`: routes. `/login`, `/` (spines), `/spines/new`, `/spines/[spineId]`, `/reviews`, `/reviews/[spineId]/[versionId]`, `/library`.
- `components/`: auth provider and route guard, header, login form, rows editor, validation report, export buttons, shared UI.
- `lib/api.ts`: the only module that calls the backend. Sends `X-Tenant-Slug` and the bearer token on every call. Errors are plain text.
- `lib/session.ts`: the token is kept in `sessionStorage` only (PRD NFR-SEC-08), never `localStorage`.
- `lib/permissions.ts`: UI visibility only. The backend re-checks every action.
- `lib/contract.ts`: the 14 national columns, in the backend order.

## Security notes

- No `innerHTML` or `dangerouslySetInnerHTML`. All server text renders as React text.
- Approve and publish are human-only buttons, each behind an explicit tick box. Nothing triggers them automatically.
- Hidden buttons are not a control. The server decides every permission.

## Known gaps

- "AI-assisted review" is a labelled stub on the review page. No backend endpoint exists for it.
- Generation needs a library source; a draft is created for human review and never approved or published by the AI.
- SME assignment uses the tenant directory (creators and admins only).
- `/reviews` uses `GET /api/v1/reviews/queue`. APPROVED versions are not in the queue; open them from the spine page.

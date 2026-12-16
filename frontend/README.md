# G1 Smart CRM — Frontend

The single-page application (SPA) of G1 Smart CRM: React, TypeScript (strict), Vite,
Tailwind CSS and shadcn/ui, with React Router, TanStack Query and Zod.

**Status:** every CRM module has its screens. They run against the backend's demo API,
or against `/api/v1` with real sign-in. Some screens still have no server to talk to: see [BACKEND-DEPENDENCIES.md](BACKEND-DEPENDENCIES.md).

## Two modes

`VITE_AUTH_MODE` picks one when the bundle is built:

| Mode             | API            | Sign-in                                                               | Use                                                                      |
| ---------------- | -------------- | --------------------------------------------------------------------- | ------------------------------------------------------------------------ |
| `demo` (default) | `/demo/api/v1` | None: every request acts as one demo Org Admin                        | Trying the CRM with fictional data that resets when the backend restarts |
| `session`        | `/api/v1`      | Access token in memory, refresh cookie, CSRF header, tab coordination | Production, and local testing with real accounts                         |

The demo API exists only when the backend runs with `G1CRM_DEMO_MODE=true`. A banner on every
page marks Demo Mode.

## Screens

| Screen                                    | Route                                | In the demo                                |
| ----------------------------------------- | ------------------------------------ | ------------------------------------------ |
| Dashboard                                 | `/dashboard`                         | Full                                       |
| Leads, with bulk assign and status change | `/leads`, `/leads/:leadId`           | Full                                       |
| Companies, Contacts                       | `/companies`, `/contacts` and `/:id` | Full                                       |
| Deals: board and list                     | `/deals`, `/deals/:dealId`           | Full                                       |
| Tasks: my, team, calendar                 | `/tasks`, `/tasks/:taskId`           | Full                                       |
| Activities                                | `/activities`                        | The 50 most recent                         |
| Reports                                   | `/reports`                           | Full, with a CSV of the performance report |
| AI Copilot                                | `/copilot`                           | When the server enables AI                 |
| Team & settings                           | `/team`, `/team/:userId`             | Read-only                                  |
| Notifications                             | `/notifications`                     | Not available                              |
| Profile and account pages                 | `/profile`, `/login` and others      | Not available                              |

What a user may do comes from the API (`allowed_actions` on records, permissions on the
signed-in user). Hiding a button is a courtesy; the API decides.

Run it locally, in two terminals:

```powershell
# Terminal 1: backend demo (from backend/)
$env:G1CRM_DEMO_MODE = "true"
.\.venv\Scripts\uvicorn.exe --factory g1crm.api.app:create_app --host 127.0.0.1 --port 8000

# Terminal 2: frontend (from frontend/)
npm run dev    # http://127.0.0.1:5173
```

To run it with real sign-in instead, start the API with `backend/scripts/start-local-api.ps1`
(see "Run it locally with real sign-in" in [backend/README.md](../backend/README.md)), then:

```powershell
# from frontend/
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\start-local-frontend.ps1
```

## Requirements

- Node.js 22.12 or later (the `engines` field enforces it). Development used Node 26.15 LTS.
- npm (bundled with Node).

## Commands

Run every command from this `frontend/` folder.

| Command                                   | What it does                                                                |
| ----------------------------------------- | --------------------------------------------------------------------------- |
| `npm ci`                                  | Install the exact dependency versions from `package-lock.json`              |
| `npm run dev`                             | Development server on http://127.0.0.1:5173, proxying `/api` to the backend |
| `npm run lint`                            | ESLint, type-aware strict rules, zero warnings allowed                      |
| `npm run typecheck`                       | TypeScript project build (`tsc -b`), no output files                        |
| `npm test`                                | Unit and component tests (Vitest, jsdom), single run                        |
| `npm run test:watch`                      | The tests in watch mode                                                     |
| `npm run format` / `npm run format:check` | Prettier write or check (Tailwind classes sorted)                           |
| `npm run build`                           | Type-check, then a production build into `dist/`                            |
| `npm run preview`                         | Serve the production build on http://127.0.0.1:4173                         |

A change is ready for review when `lint`, `typecheck`, `test`, `format:check` and `build`
all pass.

## Configuration

The SPA and the API share **one origin** in every environment (HLD 12.2, LLD 3.10.2,
D3-40). In production Nginx serves `dist/` and proxies `/api`. In development the Vite
dev server does the same, so the browser never makes a cross-origin call and no CORS is
configured anywhere.

| Variable                     | Where                                           | Default                 | Purpose                                                  |
| ---------------------------- | ----------------------------------------------- | ----------------------- | -------------------------------------------------------- |
| `G1CRM_DEV_API_PROXY_TARGET` | Dev and preview servers only (`vite.config.ts`) | `http://127.0.0.1:8000` | Backend base URL the servers proxy `/api` and `/demo` to |
| `VITE_AUTH_MODE`             | Browser bundle (public)                         | `demo`                  | `demo` or `session`, see Two modes                       |
| `VITE_DEMO_API_BASE_PATH`    | Browser bundle (public), Demo Mode only         | `/demo/api/v1`          | Same-origin path of the backend demo endpoints           |

To change them, copy `.env.example` to `.env.local` (git-ignored) and set the values.

- Variables prefixed `VITE_` are compiled into the public bundle, and none may hold a
  secret. `VITE_DEMO_API_BASE_PATH` must be a path, never a full URL: the backend sends no
  CORS headers, so the browser only reaches it through the proxy. A full URL fails
  validation at start-up.
- The backend address is never hard-coded in the bundle: it is the proxy target above.
  `vite preview` uses the same proxy, so the production build can be tried against the
  demo too.
- `src/config/env.ts` validates what the app reads from the build environment at startup.

## Project structure

```
frontend/
  index.html                  No inline scripts: compatible with the HLD 10.2 CSP
  public/favicon.svg
  src/
    main.tsx                  Entry: fonts, global CSS, StrictMode
    index.css                 Design tokens (Tailwind v4 theme) and base styles
    app/
      App.tsx                 Providers: TanStack Query, router
      routes.tsx              Route table, shared by the browser router and tests
      screens.ts              Screen registry: FRD §17.1 screens, sources, dependencies
      query-client.ts         Query defaults (no retry on 4xx, no mutation retry)
    config/env.ts             Validated build-time environment
    lib/
      utils.ts                cn() class helper (shadcn/ui)
      api/
        contract.ts           Envelope, page meta, warning and ERR-01 schemas (LLD 3.3, 3.4)
        errors.ts             ApiError with code, details and reference ID
        client.ts             fetch wrapper for /api/v1 (or another same-origin base path)
    components/
      ui/                     shadcn/ui primitives (button, sheet)
      layout/                 AppShell, SidebarNav, Brand, PageHeader, PageContainer
      feedback/               StatusPanel
    features/
      auth/                   Session, tab coordination, permissions, account pages, notifications
      crm/                    api/ (client, hooks, schemas), pages/ (one folder per module), ui/, search/
      org/                    Organization, member, team, stage and audit operations (session mode)
      demo/                   Shared loading and error panels
    pages/                    ScreenStatusPage, NotFoundPage, RouteErrorPage
    test/setup.ts             Testing Library matchers and cleanup
    test/render-app.tsx       Renders the real routes with a fake fetch, for page tests
```

Shared code stays in `components/` and `lib/`. Pages call the hooks in `crm/api/hooks.ts` or
`org/hooks.ts`, never `fetch`.

## Frontend and backend boundary

| Concern        | Rule                                                                                                                    | Source                       |
| -------------- | ----------------------------------------------------------------------------------------------------------------------- | ---------------------------- |
| Base path      | `/api/v1` in session mode, `/demo/api/v1` in demo mode, always on the SPA's own origin                                  | LLD 3.2, D3-40               |
| Success body   | `{data, meta?, warnings[]}`; `data` is validated per endpoint with Zod; unknown fields are ignored                      | LLD 3.2, 3.3.2               |
| Errors         | ERR-01 `{error: {code, message, details[], reference_id}}` becomes an `ApiError`; the reference ID is shown to the user | LLD 3.4, UI-03               |
| Caching        | Requests use `cache: 'no-store'`; the API sends `Cache-Control: no-store`                                               | LLD 3.7 item 8               |
| Redirects      | None are followed (`redirect: 'error'`); the API sends none                                                             | LLD 3.2                      |
| Lists          | Page-based `page` and `page_size`, `sort=-field`, repeated parameters for multi-value filters                           | LLD 3.6                      |
| Authentication | Access token in memory only; refresh cookie; CSRF header (`features/auth`)                                              | HLD 10.1, LLD 3.5, Section 4 |
| Permissions    | The UI hides actions the API does not allow; the API remains the authority                                              | LLD 3.5.4, 3.8.1             |
| Health probes  | `/healthz` and `/readyz` are for the platform, not the SPA                                                              | LLD 3.2, Section 8           |

## Design system

- Light theme with a dark navy sidebar, white and light-grey surfaces and blue accents.
  The tokens are in `src/index.css`.
- The Inter variable font is bundled locally (`@fontsource-variable/inter`), so no
  third-party font host is needed. This matters for the CSP.
- Colour contrast meets WCAG 2.1 AA (UI-07). The computed ratios are listed in
  `src/index.css`; recompute them whenever a token changes.
- Motion is reduced when the user asks for it (`prefers-reduced-motion`).
- shadcn/ui components are added with `npx shadcn@latest add <name>` and live in
  `src/components/ui/`. Check the import of `cn` after adding: it must be `@/lib/utils`.

## Security notes

- No secrets in the frontend. Everything in the bundle is public.
- No inline scripts: the production `index.html` loads one same-origin module script.
  Fonts and assets are served from the same origin. The Content Security Policy itself
  is set by Nginx (HLD 10.2) and belongs to the deployment design (LLD Section 8).
  Note for that design: Radix dialogs (the mobile menu) add a `<style>` element at
  runtime to lock scrolling, so a `style-src` without `'unsafe-inline'` needs a nonce
  or must be tested against it.
- Source maps are not emitted in production builds.
- Auth tokens are never put in `localStorage` or `sessionStorage` (HLD 10.1).

## Known gaps

- `eslint-plugin-jsx-a11y` is not installed: its current release supports ESLint 9 at
  most, and this project uses ESLint 10. Accessibility is covered by Testing Library
  role queries for now. Add the plugin when it supports ESLint 10.
- React Hook Form and Zustand are in the approved stack but not installed: the forms use
  React state with Zod, and shared state is in TanStack Query and the session store.

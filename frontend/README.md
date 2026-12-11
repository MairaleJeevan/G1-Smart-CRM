# G1 Smart CRM — Frontend

The single-page application (SPA) of G1 Smart CRM: React, TypeScript (strict), Vite,
Tailwind CSS and shadcn/ui, with React Router, TanStack Query and Zod.

**Status: UI Step 1, the foundation.** It contains the application shell, the visual
identity, the API transport layer and the tooling. **No CRM screen is implemented yet**,
and the app is not connected to the API:

- Every CRM endpoint needs an authenticated session (LLD 3.5.2). The client side of the
  session (login, token refresh, CSRF, tab coordination) is LLD Section 4, which is a
  draft and **not approved**. Nothing here implements or anticipates it.
- Each navigation entry opens a "not available yet" page. It names the screen's FRD
  requirements, the approved API contract and what the screen is waiting on. No sample
  or mock records are shown anywhere.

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

| Variable                     | Where                              | Default                 | Purpose                                  |
| ---------------------------- | ---------------------------------- | ----------------------- | ---------------------------------------- |
| `G1CRM_DEV_API_PROXY_TARGET` | Dev server only (`vite.config.ts`) | `http://127.0.0.1:8000` | Backend the dev server proxies `/api` to |

To change it, copy `.env.example` to `.env.local` (git-ignored) and set the value.

- Variables prefixed `VITE_` are compiled into the public bundle. None is defined, and
  none may hold a secret.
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
        client.ts             fetch wrapper for /api/v1
    components/
      ui/                     shadcn/ui primitives (button, sheet)
      layout/                 AppShell, SidebarNav, Brand, PageHeader, PageContainer
      feedback/               StatusPanel
    pages/                    ScreenStatusPage, NotFoundPage, RouteErrorPage
    test/setup.ts             Testing Library matchers and cleanup
```

When a module is built it gets a folder under `src/features/<module>/` (for example
`features/leads/`). The folder holds the module's API schemas copied from the LLD 3.8
catalogue, its queries and its screens. Shared code stays in `components/` and `lib/`.
This layout is a proposal for LLD Section 7 (frontend architecture), which has not been
written yet.

## Frontend and backend boundary

| Concern        | Rule                                                                                                                                                | Source                               |
| -------------- | --------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------ |
| Base path      | Every call goes to `/api/v1` on the SPA's own origin                                                                                                | LLD 3.2, D3-40                       |
| Success body   | `{data, meta?, warnings[]}`; `data` is validated per endpoint with Zod; unknown fields are ignored                                                  | LLD 3.2, 3.3.2                       |
| Errors         | ERR-01 `{error: {code, message, details[], reference_id}}` becomes an `ApiError`; the reference ID is shown to the user                             | LLD 3.4, UI-03                       |
| Caching        | Requests use `cache: 'no-store'`; the API sends `Cache-Control: no-store`                                                                           | LLD 3.7 item 8                       |
| Redirects      | None are followed (`redirect: 'error'`); the API sends none                                                                                         | LLD 3.2                              |
| Lists          | Page-based `page` and `page_size`, `sort=-field`, repeated parameters for multi-value filters                                                       | LLD 3.6                              |
| Authentication | **Not implemented.** The access token (memory only), refresh cookie and CSRF header will be added in `lib/api/client.ts` once Section 4 is approved | HLD 10.1, LLD 3.5, Section 4 (draft) |
| Permissions    | UI-01 will hide actions using `MeView.permissions`; the API remains the authority                                                                   | LLD 3.5.4, 3.8.1                     |
| Health probes  | `/healthz` and `/readyz` are for the platform, not the SPA                                                                                          | LLD 3.2, Section 8                   |

No endpoint, request payload or response schema is defined in this step.

## Screens and what they depend on

API contracts for every screen are approved (LLD Section 3, v0.8). What blocks them:

| Screen (FRD §17.1)                                                                       | API contract                    | Waiting on                                                |
| ---------------------------------------------------------------------------------------- | ------------------------------- | --------------------------------------------------------- |
| Sign up, log in, MFA, verify email, forgot and reset password, accept invitation         | LLD 3.8.1                       | Section 4 (session, MFA, refresh, CSRF), CAPTCHA provider |
| Dashboard, Leads, Customers, Contacts, Opportunities and Kanban, Tasks, Reports, Profile | LLD 3.8.2, 3.8.6–3.8.11, 3.8.13 | Section 4, Section 7                                      |
| Import wizard                                                                            | LLD 3.8.15                      | Section 4, Section 5 (background jobs), Section 7         |
| Settings (organization, users, teams, stages, audit, closure)                            | LLD 3.8.3–3.8.6, 3.8.16         | Section 4, Section 7                                      |
| AI settings, usage and log; AI assistant panel                                           | LLD 3.8.19, 3.8.20              | Section 4, Section 6 (AI), Section 7                      |
| Notifications panel                                                                      | LLD 3.8.14                      | Section 4, Section 7                                      |
| Platform console                                                                         | LLD 3.8.21                      | Section 4 (Super Admin MFA); its own shell (PLAT-06)      |

Global search (UI-04) merges the four list endpoints (D3-6) and arrives with those lists.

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
- Auth tokens will never be put in `localStorage` or `sessionStorage` (HLD 10.1).

## Known gaps

- `eslint-plugin-jsx-a11y` is not installed: its current release supports ESLint 9 at
  most, and this project uses ESLint 10. Accessibility is covered by Testing Library
  role queries for now. Add the plugin when it supports ESLint 10.
- React Hook Form and Zustand are part of the approved stack but are not installed
  yet: there are no forms and no shared client state. Add them with the first screen
  that needs them.

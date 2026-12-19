# Frontend: what it still needs from the backend

For the backend developers of G1 Smart CRM. Checked on 2026-12-15 against the backend's
OpenAPI document and LLD 3.8.

The backend serves only the demo API (`/demo/api/v1`). The frontend calls every operation
below in session mode (`VITE_AUTH_MODE=session`) or leaves it out; it never pretends that a
missing operation succeeded.

## 1. Built in the frontend, not served by the backend

The screens exist and are tested against fake responses written from the LLD. They have never
run against a real server. They need the production router, `/api/v1`, which does not exist yet.

| Area                                       | Endpoints the frontend calls                                                                                                                                                                                                     | LLD                         |
| ------------------------------------------ | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | --------------------------- |
| CRM records, dashboard, performance report | The same paths as the demo API, under `/api/v1`, with a bearer token                                                                                                                                                             | 3.8.2, 3.8.6–3.8.11, 3.8.13 |
| Sign-in and account                        | `/auth/login`, `refresh`, `logout`, `signup`, `verify-email`, `verify-email/resend`, `forgot-password`, `reset-password`, `accept-invite`, `change-email`, `change-email/confirm`; `GET`/`PATCH /users/me`, `/users/me/password` | 3.8.1, 3.8.2                |
| Organization settings                      | `GET`/`PATCH /organization`                                                                                                                                                                                                      | ORG-API-01, 02              |
| AI usage                                   | `GET /organization/ai-usage`                                                                                                                                                                                                     | ORG-API-05                  |
| Members                                    | `GET /users/{id}`, `POST /users/invite`, invitation `resend` and `DELETE`, `PATCH /users/{id}`, `deactivate`, `reactivate`, `ownership`, `reassign-records`, `DELETE /users/{id}/sessions`                                       | 3.8.4                       |
| Teams                                      | `POST /teams`, `PATCH`/`DELETE /teams/{id}`                                                                                                                                                                                      | TEAM-API-03 to 05           |
| Pipeline stages                            | `POST`, `PATCH`, `DELETE` and `order` under `/organization/pipeline-stages`                                                                                                                                                      | 3.8.6                       |
| Audit log                                  | `GET /audit-log`                                                                                                                                                                                                                 | AUD-API-01                  |
| Notifications                              | `GET /notifications`, `unread-count`, `{id}/read`, `read-all`                                                                                                                                                                    | NOTIF-API-01 to 04          |

## 2. Demo endpoints that are not in the LLD

The Reports page and dashboard use these in both modes. `/api/v1` must provide them, or the
LLD and the frontend must agree on a replacement.

| Endpoint or field                                       | Used by                                 |
| ------------------------------------------------------- | --------------------------------------- |
| `GET /reports/leads`                                    | Reports: Lead sources and conversion    |
| `GET /reports/pipeline`                                 | Reports: Revenue, Pipeline and won/lost |
| `teams` in `GET /reports/sales-performance`             | Reports: Team performance               |
| `lead_status` and `leads_by_source` in `GET /dashboard` | Dashboard: Lead status, Leads by source |

The LLD's `leads_by_score_category` (DASH-API-01) is not in the demo response and is not shown.

## 3. In the LLD, not served, worked around

| Missing                          | What the frontend does instead                                                                                                       |
| -------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------ |
| `POST /leads/bulk` (LEAD-API-09) | Sends one `assign` or `status` request per selected lead and lists the leads that failed. Switch to the bulk endpoint when it exists |

## 4. No contract exists

| Wanted by the product brief               | Today                                                                               | Needed                                          |
| ----------------------------------------- | ----------------------------------------------------------------------------------- | ----------------------------------------------- |
| Revenue trend                             | One dashboard request per month: 6 on the dashboard, 12 on the Revenue report       | A monthly won-value series                      |
| Activity feed search and paging           | `/activities/recent` returns at most 50, so the page filters only those and says so | Paging, `search`, type, author and date filters |
| Archived activities                       | Restorable only straight after archiving                                            | An archived filter on the activity lists        |
| Deal probability                          | Not shown                                                                           | A field on the opportunity or stage             |
| Last activity on a lead                   | Not shown                                                                           | A `last_activity_at` field                      |
| One salesperson in the performance report | Filter hidden on that tab                                                           | A `user_id` parameter                           |
| AI score history, feedback on AI answers  | Not shown                                                                           | Not approved in the AI specification            |

The record pickers in forms load the first 100 records by name. The list endpoints already support
`search`, so this needs a searchable picker in the frontend, not a backend change.

## 5. In the LLD, not built in the frontend

| Area                              | LLD                                | Why                                                                           |
| --------------------------------- | ---------------------------------- | ----------------------------------------------------------------------------- |
| CSV import wizard, record exports | IMP-API-01 to 07, EXP-API-01 to 04 | Needs file storage and background jobs. Only the performance report CSV works |
| Organization closure              | ORG-API-06 to 08                   | Destructive, and impossible to check without a server                         |
| Platform console                  | 3.8.21                             | A separate shell for Super Admins                                             |

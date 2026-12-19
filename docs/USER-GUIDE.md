# G1 Smart CRM: how to use the CRM and AI

As of 19 December 2026.

G1 Smart CRM tracks leads from first contact to a won or lost deal, organises follow-up work, and adds an AI Copilot that scores leads, drafts follow-ups and answers questions about your sales data. This guide covers the local, signed-in version: the API at http://127.0.0.1:8000 and the web app at http://127.0.0.1:5173.

Contents:

1. [Start the CRM](#1-start-the-crm)
2. [Sign in, roles and what you can see](#2-sign-in-roles-and-what-you-can-see)
3. [Find your way around](#3-find-your-way-around)
4. [Leads](#4-leads)
5. [Convert a lead](#5-convert-a-lead)
6. [Deals and the pipeline](#6-deals-and-the-pipeline)
7. [Companies and contacts](#7-companies-and-contacts)
8. [Tasks](#8-tasks)
9. [Activities](#9-activities)
10. [Dashboard, reports and notifications](#10-dashboard-reports-and-notifications)
11. [Org Admin: switch AI on](#11-org-admin-switch-ai-on)
12. [AI Copilot: score a lead](#12-ai-copilot-score-a-lead)
13. [AI Copilot: draft a follow-up](#13-ai-copilot-draft-a-follow-up)
14. [AI Copilot: ask Sales Intelligence and Reporting](#14-ai-copilot-ask-sales-intelligence-and-reporting)
15. [A typical day](#15-a-typical-day)
16. [AI safety, costs and limits](#16-ai-safety-costs-and-limits)
17. [What does not work with real sign-in yet](#17-what-does-not-work-with-real-sign-in-yet)
18. [Troubleshooting](#18-troubleshooting)

## 1. Start the CRM

Use Windows PowerShell 5.1 (`powershell`), not PowerShell 7. Start the API first: the web app only works while the API is running.

1. Close any API or frontend window that is already running (`Ctrl+C`).
2. **Window 1, in the `backend` folder:** start the API in one of three modes.

   | Mode | Command | Cost |
   | --- | --- | --- |
   | AI off | `powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\start-local-api.ps1` | Free |
   | Local AI (Ollama `qwen3:4b`, must be running) | the same command with `-OllamaAI` | Free, nothing leaves the computer |
   | Claude | the same command with `-ClaudeAI` | Every AI request is billed to your Anthropic account |

3. Answer the hidden prompts in order: the `crm_app` password, the `crm_auth` password, then (with `-ClaudeAI` only) your Anthropic API key. Paste with a right-click; `Ctrl+V` may enter a control character instead.
4. Wait for the start line, for example `Database: ... (AI on: Claude (paid Anthropic API), demo mode off)`. The script first checks the database name and both logins. If any check fails, it stops and the API does not start.
5. **Window 2, in the `frontend` folder:** `powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\start-local-frontend.ps1`
6. Open http://127.0.0.1:5173 and sign in.

Good to know:

- The API always uses the local test database `g1crm_f3a_throwaway_20261214`. There is no option to point it anywhere else.
- `-CheckOnly` runs every check without starting the API.
- To change the AI mode, stop the API (`Ctrl+C`) and start it again with the other option. Each start signs everyone out, because it creates a new signing key.
- The API listens on 127.0.0.1 only: other computers on the network cannot reach it.

## 2. Sign in, roles and what you can see

Sign in with your email and password. The test database has five demo accounts on the reserved domain `lotuspeak.example`, all with the same demo password.

| Role | Demo account | Can do |
| --- | --- | --- |
| Org Admin | admin@lotuspeak.example | Everything: all records, archive, import and export, the performance report, organization settings, the audit log, all AI tools, switching AI on or off |
| Sales Manager | manager@lotuspeak.example | Create, edit, assign and convert records; archive; import and export; the performance report; all AI tools |
| Sales Executive | eshan@lotuspeak.example, priya@lotuspeak.example | Create, edit, assign and convert records; lead scoring, follow-up drafts and the assistant |
| Viewer | viewer@lotuspeak.example | Read only; the AI assistant only |

What you can see depends on your role. Sales Executives work with the records they own, Sales Managers also see their team's records, and Org Admins see the whole organization. The server enforces every rule: a button that is hidden in the app is also refused by the API.

Your access token lasts 15 minutes and is renewed in the background while the tab is open. **Sign out** in the profile menu ends the session at once.

## 3. Find your way around

The left menu has one entry per area:

| Menu entry | What it is for |
| --- | --- |
| Dashboard | Your day at a glance: tasks, deals, leads, recent activity |
| Leads | Prospects before they become customers |
| Companies | Customer organizations |
| Contacts | People at those companies |
| Deals | Sales opportunities, as a list or a pipeline board |
| Tasks | Follow-ups with a due date and an assignee; list or calendar |
| Activities | Calls, meetings, emails and notes that happened |
| Reports | Lead, pipeline and performance reports |
| AI Copilot | Lead scoring, follow-up drafts and the assistant |
| Team & settings | Members, teams and organization settings, including AI (Org Admin) |

Every list page has a search box, filters and sortable columns. Open a row to see the record's details, its history, and related records. The bell icon opens your notifications; the profile menu has **Your profile** and **Sign out**.

## 4. Leads

A lead is a prospect you have not yet won. It moves through statuses until it is converted or dropped.

### Create a lead

1. Open **Leads** and choose **New lead**.
2. Fill in the form:
   - **Contact details:** First name and Last name (required), Email, Phone, Company name, Job title.
   - **Qualification:** Source (required: website, referral, event, cold call, social media, advertisement, import or other), Industry, Company size, Estimated budget, Timeline (within 1 month, 1–3 months, 3–6 months, over 6 months, unknown), Decision maker (yes, no, unknown).
   - **Requirements** and **Notes:** free text. The AI reads these when it scores the lead, so write what the prospect actually needs.
   - **Owner:** defaults to you.
3. Save. The CRM warns you if a lead with the same email or phone already exists.

### Move a lead through its statuses

Choose **Change status** on the lead. Only these changes are allowed:

| From | Can change to |
| --- | --- |
| New | Contacted, Unqualified, Lost |
| Contacted | Qualified, Unqualified, Lost |
| Qualified | Contacted, Unqualified, Lost, or Converted (only through **Convert lead**) |
| Unqualified | Contacted |
| Lost | Contacted |
| Converted | Nothing: a converted lead is read-only |

Marking a lead **Lost** requires a lost reason.

### Other lead actions

- **Edit:** change any field. If someone else saved the lead after you opened it, you see a conflict message: reload and make your change again.
- **Assign:** give the lead a new owner.
- **Archive** and **restore:** hide a lead from normal lists without deleting it (Sales Manager and Org Admin).
- **Bulk actions:** select several leads in the list to change them together. Each lead is checked on its own, and the app lists any that were not changed.
- **History:** every change is recorded on the lead.
- **AI insights** card: shows the saved AI score, when it was made, and whether the lead has changed since. Its **AI Copilot** link opens the Copilot with this lead already selected.

## 5. Convert a lead

When a qualified lead becomes a customer, convert it. One step creates or links everything, and if any part fails, nothing is saved.

1. Open the lead and choose **Convert lead**.
2. **Company:** use the lead's company, pick an existing company, or create a new one by name.
3. **Contact:** create one from the lead's name, email, phone and job title, or link an existing contact.
4. **Deal (optional):** tick the box to create a deal at the same time, then give its name, value, stage and expected close date.
5. Choose **Convert**. The lead becomes **Converted** and read-only, and links to the new company, contact and deal.

## 6. Deals and the pipeline

A deal is a sales opportunity with a value and an expected close date. Deals move through the pipeline stages: **New**, **Qualified**, **Proposal**, **Negotiation**, then **Won** or **Lost**.

### Create a deal

1. Open **Deals** and choose **New deal**, or create one while converting a lead.
2. Enter the Deal name, Value, Expected close date and Stage (required), and optionally the Company, Primary contact and Associated lead.

### Work the pipeline

- **Board view:** drag a deal card from one stage to the next.
- **List view or deal page:** use the deal's **Move to** menu.
- **Won:** move the deal to the Won stage.
- **Lost:** choose **Mark as lost** and give a reason. The reason appears in the won/lost report.
- **Assign**, **archive** and **restore** work as for leads.

The deal page shows its details, the company and contact, related tasks and activities, and its history.

## 7. Companies and contacts

**Companies** are customer organizations; **Contacts** are the people at them. Both are usually created by converting a lead.

- Open a company to see its contacts, deals, tasks and activity.
- Open a contact to see their company, deals and history.
- **Edit**, **Assign**, **Archive** and **restore** work as for leads. A duplicate check warns about matching names, emails or phones.

## 8. Tasks

A task is a follow-up with a due date, an assignee and, optionally, a related lead, deal, company or contact.

1. Open **Tasks** and choose **New task**, or create one from a record's page.
2. Enter the Title, Due date, Assignee, Priority (low, medium, high, urgent) and an optional Description and related record.
3. Update the status as you work: **Pending**, **In progress**, **Completed** or **Cancelled**.

The Tasks page has a list view, with your own tasks grouped as Overdue, Due today, Upcoming and Completed, and a **calendar** view by month. A task is overdue when its due date has passed and it is neither completed nor cancelled.

## 9. Activities

Activities record what happened: a **call**, **meeting**, **email**, **note** or **other**. An email activity is a record you write; the CRM sends nothing.

- Open **Activities** to see recent activity across the records you may see, or a record's page for its own timeline.
- Edit or archive an activity from its row.

## 10. Dashboard, reports and notifications

**Dashboard** (the first page after sign-in) shows:

- My upcoming tasks and anything overdue;
- open deals and deals closing soon;
- lead status and leads by source;
- recent activity.

Everything is limited to the records your role may see.

**Reports** let you pick a period and show:

- lead conversion, leads by source, and conversion rate by source;
- the pipeline by stage and deals won;
- for Sales Managers and Org Admins, the sales performance report (for example completed tasks by salesperson), which they can also export.

**Notifications** (bell icon) tell you about assignments and tasks. Open one to go to its record; **Mark as read** or **Mark all as read** clears them.

## 11. Org Admin: switch AI on

AI needs two switches, and the AI Copilot says "AI is turned off" until both are on:

1. **The server:** the API was started with `-ClaudeAI` or `-OllamaAI` (section 1).
2. **The organization:** an Org Admin turns AI on.

To turn it on for the organization:

1. Sign in as the Org Admin (admin@lotuspeak.example in the test data).
2. Open **Team & settings** and find the **AI features** card.
3. Read **What AI features send**, then choose **Turn on AI features** and confirm.
4. Optional but recommended: write an **Ideal customer profile** (up to 2,000 characters) and choose **Save profile**. Describe the customers you want: industry, size, budget, region, the problem you solve. Lead scoring compares every lead with this text.

The switch applies to every member at once and is recorded in the audit log. **Turn off AI features** stops all AI requests at once and hides the AI controls; saved lead scores stay.

## 12. AI Copilot: score a lead

The top right of the AI Copilot page shows the model in use and this month's token use against the limit.

Lead scoring rates how likely a lead is to buy, so you know where to spend your time. Available to Org Admins, Sales Managers and Sales Executives.

1. Open **AI Copilot** and go to the **Lead Intelligence** tab, or use the **AI Copilot** link on a lead's **AI insights** card.
2. Pick the lead and choose **Score with AI**. The Copilot shows "The AI is reviewing the lead" with a timer and a **Cancel** button.
3. Read the result:

   | Part | What it means |
   | --- | --- |
   | Score, 0 to 100 | **High potential** at 70 or more, **Medium potential** at 40–69, **Low potential** below 40 |
   | Criteria ratings | Budget, authority, need, timeline, fit with your ideal customer profile, and engagement |
   | Explanation | Why the AI gave this score |
   | Positive factors and Negative factors | Up to five of each |
   | Missing information | What to find out next to score the lead better |

4. The score is saved on the lead. When the lead changes later, the AI insights card says the score was made "before the latest changes": score it again if it matters.

Tips: fill in Requirements, Budget, Timeline and Decision maker before scoring, and keep the ideal customer profile up to date. Treat "Missing information" as your next questions for the prospect.

## 13. AI Copilot: draft a follow-up

The follow-up assistant writes a first draft of an email or a call script for a lead. Available to Org Admins, Sales Managers and Sales Executives.

1. Open **AI Copilot** and go to the **Follow-up Assistant** tab.
2. Choose:
   - **Lead:** who the message is for.
   - **Channel:** Email or Call script.
   - **Purpose:** Introduction, Follow-up after a meeting, Re-engagement, Proposal follow-up, or Custom (describe below).
   - **Tone:** Formal, Friendly or Concise.
   - **Language:** English by default.
   - **Extra instructions** (optional, up to 500 characters, required for Custom): for example "mention the 10% discount valid until 31 January".
3. Choose **Draft with AI**. The Copilot shows "The AI is writing the draft" with a timer and a **Cancel** button.
4. Read the draft: a subject (for email), the body, and a suggested next action.
5. Edit it as needed, then **Copy draft** and send it from your own email or use it on the call.

Drafts are not sent or saved by the CRM. Check every fact before you use one: the AI may mention details that are not in the lead's record. After sending, log what you did as an activity and create a task for the next step.

## 14. AI Copilot: ask Sales Intelligence and Reporting

The assistant answers questions about your CRM data in plain language. Every role can use it, including Viewer, and it sees only the records you may see.

1. Open **AI Copilot** and go to the **Sales Intelligence** tab (questions about leads, deals, tasks and activity) or the **Reporting** tab (summaries of sales, pipeline and team performance). Each tab keeps its own conversations.
2. Type a question, or choose one of the suggestions, for example:
   - "How many open deals are there and what is their total pipeline value?"
   - "What is the total value of our open pipeline?"
   - "Who is my best lead?"
   - Then a follow-up such as "And last month?"
3. The assistant searches the CRM with read-only tools and answers. For deal questions, the CRM's own count and total are shown above the answer, and the server drops an answer whose numbers contradict them.
4. Past conversations stay in the list; open one to continue it.

The assistant cannot create, change or delete anything. Ask it to find and summarise; make changes yourself on the record's page.

## 15. A typical day

1. **Morning:** open the Dashboard. Clear overdue tasks first, then today's.
2. **New leads:** create or review them, ask the AI to score them, and contact the high-potential ones first.
3. **Outreach:** draft a follow-up with the AI, edit it, send it from your own email, then change the lead to **Contacted** and add a task for the next step.
4. **Qualified prospects:** when a lead is ready to buy, **Convert lead** and create the deal at the same time.
5. **Pipeline:** move deals across the board as they progress; mark them Won, or Lost with a reason.
6. **Managers:** check Reports and ask the assistant, for example "What is the total value of our open pipeline?"

## 16. AI safety, costs and limits

- **What leaves the computer:** with Claude, the details of a lead, deal or activity that a request needs are sent to Anthropic. With Ollama, nothing leaves the computer.
- **Cost:** every Claude request is billed to your Anthropic account. The model is Claude Opus 5.5, at $4 per million input tokens and $20 per million output tokens. Ollama is free.
- **Monthly limit:** the API stops AI requests at 2,000,000 tokens a month by default (`G1CRM_AI_MONTHLY_TOKEN_LIMIT`). The test organization's own record says 200,000; which one should apply is not decided yet.
- **No automatic changes:** AI never creates, edits, sends or deletes CRM records. Only a lead score is saved, and only when you ask for one.
- **Checked answers:** the server validates every AI answer and drops one whose deal counts or amounts contradict the CRM.
- **One request at a time:** if a request fails, wait and try once more. Do not repeat Claude requests in a loop: each one is billed.
- **Your key:** enter the Anthropic key only at the launcher's hidden prompt. Never paste it into chat, documents, screenshots or shared `.env` files.
- **Local model quality:** `qwen3:4b` is for demonstrations only. In tests it gave wrong totals and invented details.

## 17. What does not work with real sign-in yet

These screens exist in the app and work in demo mode, but the signed-in API does not serve them yet:

| Area | Not available yet |
| --- | --- |
| Companies, contacts | **New company** and **New contact** (create them by converting a lead instead) |
| Activities | **Log activity** |
| Team | Inviting members, editing members, creating teams, editing pipeline stages, changing the organization's details |
| AI features card | The **AI usage** chart |
| Data | Import and export of CSV files |
| Audit | The audit log view |

## 18. Troubleshooting

| What you see | Cause | What to do |
| --- | --- | --- |
| Sign-in fails; the frontend window shows `http proxy error ... ECONNREFUSED 127.0.0.1:8000` | The API is not running | Start the API in Window 1 (section 1), wait for its start line, then reload the page |
| `No password was entered` or `contains a control character` | Empty prompt, or `Ctrl+V` at a hidden prompt | Start again; paste with a right-click |
| `No API key was entered for Claude` | Empty key prompt | Start again and paste the key with a right-click |
| `Choose -ClaudeAI or -OllamaAI, not both` | Both options given | Use one |
| `Port 8000 is already in use` | Another API window is running | Stop it with `Ctrl+C` |
| `PostgreSQL refused the password` | Wrong `crm_app` or `crm_auth` password | Check the password for that role |
| AI Copilot: "AI is turned off" | The organization switch is off, or the API started without an AI option | Org Admin turns AI on in **Team & settings** (section 11); restart the API with `-ClaudeAI` or `-OllamaAI` |
| AI Copilot: "AI is enabled but not configured" | AI is on but no Claude key reached the API | Restart with `-ClaudeAI` and enter the key |
| AI Copilot: "AI is not available to you" | Your role has no AI permission for that tool | Ask an Org Admin |
| An AI request fails or times out | Anthropic is busy, the answer failed validation, or the monthly limit was reached | Wait and try once more |
| "This record was changed by someone else" | Someone saved the record after you opened it | Reload and make the change again |
| "This status change is not allowed" | The lead status change is not in the table in section 4 | Choose an allowed status, or use **Convert lead** |
| A page shows an error or stays empty after a click | The action is not served with real sign-in yet (section 17) | Use the alternative given there |
| Signed out unexpectedly | The API was restarted; each start issues a new signing key | Sign in again |

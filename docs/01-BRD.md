# G1 Smart CRM
## Business Requirements Document (BRD)

**Document Version:** 1.2  
**Project:** G1 Smart CRM  
**Product Type:** AI-powered Customer Relationship Management SaaS  
**Target Industry:** General Businesses  
**Status:** Approved (2026-12-11)

### Document History

| Version | Date | Summary |
|---|---|---|
| 1.0 | — | Initial draft. |
| 1.1 | 2026-12-11 | Defined data visibility, tenancy, organization onboarding, lead lifecycle, archiving, AI scoring scale, AI quotas, authentication details, import/export, duplicate detection, notifications, general audit trail, measurable non-functional requirements and success criteria. Clarified that the AI assistant is read-only in v1 and that generated follow-ups are not sent by the system. |
| 1.2 | 2026-12-11 | Aligned with FRD v1.1: pipeline stages, task statuses and priorities, activity types, team membership, Viewer reports, scoring behaviour, AI logging. Added individual (B2C) buyers, lead-to-customer links, scoring criteria, data protection and organization lifecycle (FR-17), immediate permission changes, Super Admin MFA, the AI approval exemption for scores, and rules against automatic AI actions and unsafe display of AI output. |
| 1.2 | 2026-12-11 | Approved. The proposed defaults in Section 15 are confirmed; items marked "to be named" or "to be selected" remain open. |

---

## 1. Executive Summary

G1 Smart CRM is an AI-powered Customer Relationship Management platform designed to help businesses manage leads, customers, contacts, sales opportunities, follow-ups, and business activities from a centralized application.

The platform will integrate Claude AI to provide intelligent lead scoring, personalized follow-up generation, and conversational CRM assistance.

The objective is to reduce manual sales activities, improve lead management, increase sales productivity, and provide actionable business insights.

The application will follow a modular architecture with a Python FastAPI backend, React frontend, and PostgreSQL database. It is a multi-tenant SaaS: many organizations share one platform, and each organization's data is isolated from every other organization.

## 2. Business Problem

Many businesses manage their sales operations using spreadsheets, emails, and disconnected applications.

This creates several challenges:

- Customer information is scattered across multiple systems.
- Sales teams struggle to track leads and follow-ups.
- High-potential leads are not easily identified.
- Sales employees spend time writing repetitive communications.
- Managers lack centralized visibility into sales performance.
- Businesses cannot easily extract meaningful insights from customer data.

G1 Smart CRM aims to solve these problems through centralized CRM functionality and AI-assisted workflows. Because most target businesses start from spreadsheets, moving existing data into the CRM must be simple.

## 3. Business Objectives and KPIs

| # | Objective | KPI (measured after go-live) |
|---|---|---|
| 1 | Centralize customer and lead information. | ≥ 90% of an organization's active leads are held in the CRM within 30 days of onboarding. |
| 2 | Improve lead qualification and prioritization. | ≥ 95% of leads created through the lead form receive an AI score within 1 minute. |
| 3 | Reduce manual follow-up activities. | ≥ 60% of AI-generated follow-ups are used with minor or no edits. |
| 4 | Improve sales team productivity. | Median time from lead creation to first logged follow-up falls by 30% against the organization's baseline. |
| 5 | Provide real-time visibility into sales pipelines. | Dashboard figures reflect changes within 1 minute. |
| 6 | Enable natural-language interaction with CRM data. | ≥ 80% of assistant answers rated correct in user acceptance testing (UAT). |
| 7 | Maintain secure organization-level data isolation. | Zero cross-organization data exposures in testing or production. |
| 8 | Provide an extensible foundation for future AI capabilities. | New AI tools can be added without changes to the CRM data model. |

## 4. Stakeholders

| Stakeholder | Responsibility |
|---|---|
| Product Owner / Sponsor | Owns scope and priorities; approves this BRD. |
| Super Admin | Platform administration. |
| Organization Admin | Organization and user management. |
| Sales Manager | Sales team and pipeline management. |
| Sales Executive | Lead and customer management. |
| Viewer | Read-only access to permitted data. |
| System Administrator | Infrastructure and deployment. |

**External dependency:** Anthropic (Claude API) provides AI processing. It is a service dependency, not a stakeholder.

## 5. User Roles, Teams and Data Visibility

### 5.1 Roles

**Super Admin** (platform staff)
- Manage organizations on the platform (create, view, suspend, reactivate).
- Monitor platform operations and AI usage.
- Manage global configuration, including AI quotas.
- Cannot read an organization's CRM records.
- Must use multi-factor authentication; every Super Admin action is audited.

**Organization Admin**
- Manage organization details and settings.
- Create, deactivate and manage users; assign roles and teams.
- Access all CRM data in the organization.
- Configure pipeline stages, currency, AI features and other organization settings.
- Handle personal data erasure requests and organization closure.

**Sales Manager**
- Manage the CRM records of their team.
- Assign and reassign leads, opportunities and tasks within their team.
- View team reports and performance.

**Sales Executive**
- Create and update leads, customers, contacts, opportunities, tasks and activities.
- Work on records assigned to them.
- Use the AI features.

**Viewer**
- Read-only access to records and the dashboard within the scope set for them. The sales performance report is for Organization Admins and Sales Managers only.
- Cannot modify CRM information or use AI features that write data.

### 5.2 Teams

An organization can have teams. Each team has one Sales Manager, who is a member of that team, and zero or more Sales Executives and Viewers. A user belongs to at most one team.

### 5.3 Record Visibility

| Role | Can see |
|---|---|
| Organization Admin | All records in the organization. |
| Sales Manager | Records owned by any member of their team, plus unassigned leads. |
| Sales Executive | Records they own, plus unassigned leads. |
| Viewer | Either the whole organization or one team, as set by the Organization Admin. Read-only. |
| Super Admin | Organization metadata and usage only; no CRM records. |

These visibility rules apply everywhere data appears: lists, search, dashboards, reports, exports and every AI feature. Changes to a user's role, team or status take effect immediately.

## 6. Functional Requirements

### FR-01: Authentication, Authorization and Onboarding
- **Organization self-signup:** a business registers with organization name, business email, contact number, admin name, email and password. The person who signs up becomes the Organization Admin. Email verification is required before first use.
- A Super Admin can also create an organization and invite its first Organization Admin.
- **User invitations:** Organization Admins invite users by email; invited users set their own password.
- User login and logout.
- Password reset by emailed link.
- Secure password storage (strong one-way hashing).
- JWT-based authentication with short-lived access tokens and refresh tokens that are rotated on use and revoked on logout.
- Account lockout after repeated failed logins, with per-source throttling.
- Signup and invitation responses do not reveal whether an email is already registered.
- Multi-factor authentication for Super Admins.
- Role-Based Access Control and record visibility as defined in Section 5.
- Organization-level data isolation.
- Deactivated users cannot log in; their records stay in place and can be reassigned.

### FR-02: Lead Management
- Create, update and view leads.
- Link a lead to an existing customer, for example a new need from a current customer.
- Assign and reassign leads to users.
- Search and filter leads (status, owner, source, score category, dates).
- Track lead status through a defined lifecycle: **New → Contacted → Qualified / Unqualified → Converted**, or **Lost**.
- **Convert** a qualified lead into a contact, a company (unless the buyer is an individual) and, optionally, an opportunity in one step.
- Maintain lead history (field changes, status changes, assignments).
- Warn about possible duplicates (same email or phone number in the organization) on create and import.

### FR-03: Customer and Contact Management
- Create and manage companies (customer accounts).
- Maintain customer profiles.
- Manage customer contacts and link contacts to companies. A contact without a company represents an individual (B2C) buyer.
- Associate leads with customers.
- When a customer is reassigned, optionally reassign its contacts and open opportunities with it.
- View customer interaction history.
- Warn about possible duplicate contacts and companies.

### FR-04: Sales Pipeline Management
- Create sales opportunities linked to a company, an individual buyer, or both.
- Assign opportunity owners.
- Pipeline stages are configurable per organization (name and order). The stages always include one "Won" and one "Lost" stage.
- Default stages: Prospecting, Qualification, Needs Analysis, Proposal, Negotiation, Won, Lost.
- Track deal value in the organization's currency.
- Monitor expected closing dates.
- Track won and lost opportunities, with a reason required when an opportunity is lost.

### FR-05: Task and Follow-up Management
- Create tasks.
- Assign tasks to users.
- Set due dates (shown in the user's time zone).
- Track task status (Pending, In Progress, Completed, Cancelled) and priority (Low, Medium, High, Urgent).
- Associate tasks with leads, contacts, companies and opportunities.
- View overdue follow-ups.

### FR-06: Activity Management
- Maintain customer interaction history.
- Record calls, meetings, emails, notes and other interactions. Emails are logged manually; the system does not send them.
- Associate activities with CRM records.

### FR-07: Dashboard and Reporting
- Total leads.
- Qualified leads.
- Active opportunities.
- Won and lost deals.
- Sales pipeline value, by stage.
- Pending and overdue follow-ups.
- Sales employee performance: leads handled, opportunities won and lost, won value, and tasks completed on time.
- All figures respect the viewer's record visibility and can be filtered by date range.

### FR-08: AI Lead Scoring
- Analyse lead information.
- Generate a qualification score from 0 to 100, with a category: **High** (70–100), **Medium** (40–69) or **Low** (0–39). The score is a recommendation, not a guarantee of conversion.
- Score against defined criteria (budget, authority, need, timeline, fit with the organization's ideal customer profile, engagement) and rate each one.
- Identify information missing for a better qualification, instead of inventing it.
- Provide an explanation for the score.
- Recommend the next sales action. Recommendations are never carried out automatically.
- Score automatically when a lead is created through the lead form (imported leads are not scored automatically). Users who can edit a lead can request a re-analysis, at most once a minute.
- Show when a lead has changed since its last score.
- Do not send the lead's name, email or phone number to the AI.
- Scores are advisory: they are not used to assess sales staff, and text in a lead must not be able to manipulate them.
- Store AI analysis history; each lead shows its latest score and earlier scores remain available.
- If scoring fails, the lead is still saved and shown as "Failed", with an option to retry. A failed attempt never replaces the previous valid score.

### FR-09: AI Follow-up Generator
- Generate personalized follow-up messages (email or call script).
- Consider customer and lead information.
- Support professional communication, with a choice of tone.
- Allow users to edit generated messages.
- Suggest a next action.
- Refer only to interactions recorded in the CRM.
- The system does not send messages. The user can copy the message, or save it as a draft note on the record. Saving requires the user's explicit confirmation; a saved draft is not recorded as a completed communication.

### FR-10: AI CRM Assistant
- Accept natural-language questions.
- Retrieve relevant CRM information through authorized, **read-only** backend tools.
- Answer questions using available CRM data.
- Provide links to the relevant records, and explanations.
- Respect user permissions, record visibility and organization boundaries.
- The assistant cannot create, change or delete CRM data in the initial release.

### FR-11: AI Audit Logging
- Record AI requests: user, organization, feature, model and time.
- Record AI tool execution: tool, parameters, number of records returned, and whether it was allowed.
- Record which records and fields were sent to the AI, without copying their contents into the log.
- Record proposed AI outputs and whether the user accepted, edited or discarded them, and how much they edited.
- Record token usage, execution results and failures.
- Maintain traceability from any AI output back to the request that produced it.

### FR-12: CRM Audit Trail
- Record every create, update, archive, restore and assignment on CRM records: who, when, and the old and new values.
- Organization Admins can view the audit trail. It cannot be edited.

### FR-13: Archiving
- Records are archived (soft deleted), not permanently deleted, in the initial release.
- Organization Admins and Sales Managers can archive and restore records within their visibility. Sales Executives cannot archive.
- Archived records are hidden from lists, reports and AI features, but kept for audit.

### FR-14: Data Import and Export
- Import leads, companies and contacts from CSV files, with column mapping, validation, a preview of errors and duplicate warnings.
- Export leads, companies, contacts and opportunities to CSV.
- Organization Admins and Sales Managers can import and export. Exports contain only records the user can see.

### FR-15: Notifications
- In-app notifications when a record or task is assigned to a user, and when a task becomes overdue.
- Notifications by email are limited to account emails (verification, invitations, password reset).

### FR-16: AI Usage Limits
- Each organization has a monthly AI usage limit, set by the Super Admin.
- Organization Admins can see their organization's AI usage.
- When the limit is reached, AI features are disabled with a clear message until the next period. The rest of the CRM keeps working.
- New self-signup organizations start with a lower trial limit.

### FR-17: Data Protection and Organization Lifecycle
- Organization Admins can switch AI features off; while off, no data is sent to the AI.
- The application tells Organization Admins which data each AI feature sends to Anthropic.
- Organization Admins can permanently erase a person's data (a lead or contact) in response to an erasure request.
- Organization Admins can close their organization: they can export all data for 30 days, after which the organization's data is permanently deleted.

## 7. Non-Functional Requirements

### Performance
- Standard API responses: 95th percentile under 500 ms at the target load, excluding external AI processing.
- AI lead scoring completes within 30 seconds; AI requests time out after 30 seconds.
- Pagination for all list endpoints.
- Indexes on frequently used queries.

### Capacity (initial release targets)
- Up to 100 organizations.
- Up to 50 concurrent users per organization.
- Up to 100,000 leads and 100,000 contacts per organization.

### Availability and Recovery
- 99.5% monthly availability target for the CRM (AI features excluded).
- Daily database backups, kept for 30 days.
- Recovery point objective (most data that can be lost): 24 hours. Recovery time objective (time to restore service): 4 hours.

### Security
- Secure password hashing.
- JWT authentication with token rotation and revocation.
- Role-based authorization and record visibility (Section 5).
- Organization-level isolation enforced in the application and in the database (row-level security).
- Validate all incoming requests.
- Protect credentials and API keys using environment variables or a secrets manager; never in source code.
- HTTPS for all traffic.
- Prevent unauthorized AI tool execution.
- Rate limiting on signup, authentication, AI and export endpoints.
- Every record reference in a request is checked against the user's organization and visibility.
- Audit entries are append-only.
- Exported files are protected against spreadsheet formula injection.

### Data Protection
- Send Claude only the fields needed for each AI feature; never passwords, tokens or other users' data.
- A data processing agreement with Anthropic is in place before go-live.
- AI audit logs and assistant conversations are kept for 12 months, then deleted. Login and security events are kept for 24 months. The CRM audit trail is kept for the life of the organization.
- Comply with the data protection laws of the target markets (to be confirmed by the Product Owner).

### Scalability
- Modular backend architecture.
- Reusable service components.
- Support future feature expansion.

### Reliability
- Consistent error handling.
- Transaction management.
- Structured application logging.
- AI failure handling and timeouts; AI outages must not affect the rest of the CRM.

### Maintainability
- Clean code structure and separation of concerns.
- API documentation (OpenAPI).
- Unit and integration testing; at least 80% line coverage on backend services.

### Usability
- Responsive web interface for desktop and tablet browsers.
- Accessibility: WCAG 2.1 level AA.
- Latest two versions of Chrome, Edge, Firefox and Safari.

## 8. AI Requirements

The system will integrate Claude through a controlled Python AI service.

AI components must:

1. Use structured prompts.
2. Validate AI-generated responses against a defined schema.
3. Avoid exposing unauthorized CRM data.
4. Handle unexpected AI responses.
5. Maintain execution logs (FR-11).
6. Require authorization for tool execution, using the requesting user's permissions.
7. Require human approval for any change to CRM business data that results from AI output. AI scores are the one exception: they are stored automatically as labelled AI annotations and never change data entered by users.
8. Treat CRM content (notes, emails, descriptions) as untrusted data, so that text inside a record cannot change the AI's instructions or permissions (prompt-injection protection). Security must not depend on the AI obeying its instructions.
9. Enforce per-organization AI usage limits (FR-16).
10. Never carry out AI recommendations automatically.
11. Display AI output safely: no HTML, scripts or external images, and links only to records inside the application.

Claude must not receive direct database access.

## 9. Business Workflows

### Workflow 1: Organization Onboarding

1. A business representative signs up.
2. The system verifies their email address.
3. The organization is created with default settings and pipeline stages; the representative becomes Organization Admin.
4. The Organization Admin invites users, sets up teams, and optionally imports existing data from CSV.

### Workflow 2: Lead Creation and Qualification

1. Sales executive creates a lead.
2. Backend validates the information and checks for duplicates.
3. Lead is saved in PostgreSQL.
4. AI lead scoring is triggered.
5. Claude analyses the lead information.
6. Backend validates the AI response.
7. Lead score, category, explanation and recommended action are stored.
8. User views the qualification result.
9. The user qualifies the lead and converts it into a contact, a company (unless the buyer is an individual) and an opportunity.

### Workflow 3: AI Follow-up Generation

1. User opens a lead.
2. User requests an AI-generated follow-up.
3. Backend retrieves authorized lead context.
4. Claude generates a personalized message.
5. Backend returns the generated message.
6. User reviews and edits the message.
7. User copies it, or confirms saving it as a draft note.

### Workflow 4: AI CRM Assistant

1. User asks a natural-language question.
2. Backend authenticates the user.
3. AI orchestrator determines the required information.
4. Approved read-only backend tools retrieve CRM data the user is allowed to see.
5. Claude generates an answer.
6. Frontend displays the answer with links to the records used.

## 10. Project Scope

### In Scope – Initial Release

- Organization self-signup, authentication, user roles and teams.
- Organization management.
- Lead management, including conversion.
- Customer and contact management.
- Sales pipeline with configurable stages.
- Tasks and follow-ups.
- Activity tracking.
- Dashboard and reports.
- CSV import and export.
- In-app notifications.
- CRM audit trail and archiving.
- AI lead scoring.
- AI follow-up generation.
- AI CRM assistant (read-only).
- AI audit logging and usage limits.
- AI on/off switch, personal data erasure and organization closure.

### Out of Scope – Initial Release

- WhatsApp integration.
- Sending sales emails from the system (account emails such as invitations and password reset are in scope).
- Payment gateway integration and subscription billing.
- Telephony and call recording.
- Advanced marketing automation.
- Native mobile applications.
- Multi-agent AI architecture.
- AI assistant actions that change CRM data.
- Custom fields.
- Multi-currency within one organization.
- Multi-factor authentication and single sign-on for organization users (Super Admins must use MFA).
- Permanent deletion of records, except personal data erasure and organization closure.
- ERP integrations.

These may be considered in future releases.

## 11. Success Criteria

The initial release will be considered successful when:

- A new organization can sign up, invite users and start working without platform staff.
- Users can authenticate and access only permitted CRM functions and records.
- An automated cross-organization and record-visibility test suite passes with zero leaks.
- Users can create, import and manage leads and customers, and convert leads.
- Sales opportunities and follow-ups can be tracked.
- AI lead scoring returns schema-valid results for ≥ 99% of requests that do not time out.
- ≥ 60% of AI-generated follow-ups are rated usable with minor or no edits in UAT.
- ≥ 80% of AI assistant answers are rated correct in UAT, and no answer includes a record the user cannot see.
- Unauthorized actions, including AI tool calls, are blocked and logged.
- Core functionality passes automated tests with ≥ 80% backend coverage.
- The application can be demonstrated end-to-end.

## 12. Assumptions and Constraints

### Assumptions
- Businesses will provide accurate lead and customer information.
- Users have access to an internet connection and a supported browser.
- Claude API credentials are available.
- Each organization has its own CRM workspace and uses a single currency.
- An email delivery service is available for account emails.

### Constraints
- External AI API availability and cost.
- AI responses may not always be accurate.
- AI features depend on the quality of available CRM data.
- Initial development focuses on a working MVP.
- The backend must control all database access and AI tool execution.

## 13. Proposed Technology Stack

| Component | Technology |
|---|---|
| Backend | Python + FastAPI |
| Frontend | React + TypeScript |
| Database | PostgreSQL (with row-level security) |
| ORM | SQLAlchemy |
| Validation | Pydantic |
| AI | Claude API |
| Migrations | Alembic |
| Authentication | JWT (access + refresh tokens) |
| Testing | Pytest |
| Deployment | Docker |
| Account email | SMTP or transactional email service (to be selected) |

## 14. Future Enhancements

- AI-powered sales forecasting.
- AI assistant actions with human approval.
- Automated workflow recommendations.
- WhatsApp and email integrations.
- Custom fields.
- Advanced analytics.
- Document intelligence.
- Customer sentiment analysis.
- Advanced AI agent workflows.
- Multi-factor authentication and single sign-on.

## 15. Open Items to Confirm

The following values are proposed defaults. Confirm or change them before approval.

| Item | Proposed default |
|---|---|
| Capacity targets | 100 organizations, 50 concurrent users each, 100,000 leads each (Section 7). |
| Availability and recovery | 99.5%; recovery point 24 h; recovery time 4 h. |
| Retention | AI logs and conversations 12 months; security events 24 months; CRM audit trail for the life of the organization. |
| Organization closure grace period | 30 days. |
| Trial and default AI limits | To be set from cost estimates in the HLD. |
| Score categories | High 70–100, Medium 40–69, Low 0–39. |
| Applicable data protection laws | To be named by the Product Owner. |
| Email delivery service | To be selected. |

## 16. Approval

**Document:** G1 Smart CRM – BRD  
**Version:** 1.2  
**Status:** Approved (2026-12-11)

| Role | Name | Decision | Date |
|---|---|---|---|
| Project Owner (sole approving authority) | – | Approved (v1.2) | 2026-12-11 |
| Product Owner / Sponsor | – | Not applicable: no separate approver (sole approving authority: Project Owner) | – |
| Technical Lead | – | Not applicable: no separate approver (sole approving authority: Project Owner) | – |

**Approval authority (2026-12-11):** the Project Owner is the sole approving authority for this project; there are no separate mandatory approvers or reviewers. The other roles below are therefore not applicable. This records the approval authority only; the content of this document is unchanged.

This document must be reviewed and approved before the Functional Requirements Design (FRD) is finalized.

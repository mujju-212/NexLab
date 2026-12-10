# Institution Admin Manual — Chapter 03: Analytics, AI Governance, Security & Audit Log

This chapter is the complete, page-by-page operational reference for the four telemetry, governance, security, and compliance surfaces available in the **Institution Admin Portal** (`InstitutionShell`).

| Page | Route | Sidebar Label | Primary Purpose |
| :--- | :--- | :--- | :--- |
| **Analytics** | `/institution/analytics` | `Analytics` | 11-tab academic, attendance, grades, integrity, engagement, risk, AI reliance, and instructor effectiveness suite with configurable formulas & CSV exports. |
| **AI & Usage** | `/institution/ai-usage` | `AI & Usage` | 7-tab AI governance console: cost guardrails & burn-rate alerts, master/role/safety switches, per-user usage & quotas, bulk quota updates, feature toggles & rate limits, safety & compliance, full prompt/response logs, and high-impact AI action approvals. |
| **Security & Compliance** | `/institution/security` | `Security & Compliance` | Institution security score, 30-day event trends, login geography, recent security incidents, compliance frameworks, and data retention policy editor. |
| **Audit Log** | `/institution/audit-log` | `Audit Log` | Immutable institutional action trail with date presets, custom ranges, 4 dropdown filters, keyword/IP search, daily/weekly spline & module donut charts, quick insights, event detail modal, and CSV export. |

> **Audience & Access:** All four pages are restricted to authenticated **Institution Admin** accounts operating inside their own tenant scope.

---

## 1. Analytics (`/institution/analytics`)

### 1.1 Route, Sidebar Path & Access

- **Route:** `/institution/analytics`
- **URL State Synchronization:**
  - `?tab=` — Active tab slug (defaults to `overview`; legacy `?tab=ai` automatically maps to `ai-usage`).
  - `?range=` — Active date window in days (defaults to `30`).
  - `?academic_year=` — Selected academic year ID filter.
  - `?dept=` — Selected department ID filter.
  - `?section=` — Selected section ID filter.
  - `?batch=` — Selected batch ID filter.
  - `?subject=` — Selected subject ID filter.
  - `?compare=true` — Enables period-over-period comparison mode across supported tabs.
- **Sidebar Path:** Institution Admin Sidebar → **Analytics**.
- **Access:** Institution Admin (tenant-scoped; cross-institution queries are blocked server-side).

### 1.2 Complete UI & Options Reference

#### Global Header & Action Bar

| Control | Exact Label | Type | Default / Options | Behavior |
| :--- | :--- | :--- | :--- | :--- |
| Page Title | Dynamic per tab (e.g., `Analytics Overview`, `Learning Outcomes`, `Student Funnel`, `Cohort Benchmark`, `Attendance`, `Grades & Marks`, `Integrity Violations`, `Engagement Signals`, `Risk Early Warning`, `AI Usage`, `Instructors`) | Heading | `Analytics Overview` | Updates dynamically with the active tab and displays a tab-specific subtitle beneath it. |
| How It Works Button | `How it works?` (mobile: `Guide`) | Ghost Button | Visible on `overview`, `integrity`, `risk`, `benchmark`, `outcomes`, `funnel`, `attendance`, `engagement`, `ai-usage` | Opens the tab-specific explainer modal (`BenchmarkHowItWorksModal`, `OutcomesHowItWorksModal`, `IntegrityHowItWorksModal`, `AttendanceHowItWorksModal`, `EngagementHowItWorksModal`, `AIUsageHowItWorksModal`, or tab-inline guide). |
| Formulas Button | `Formulas & Thresholds` (mobile: `Formulas`) | Secondary Button | Always visible | Opens `AnalyticsConfigModal` to review/configure institutional scoring formulas and alert thresholds. |
| Export Dropdown | `Export Report` (mobile: `Export`) | Primary CTA Button + Menu | Opens context-sensitive CSV menu | Displays tab-relevant CSV export actions (listed in Section 1.3 below). |

#### Tab Navigation Bar (11 Tabs)

| # | Tab Slug (`?tab=`) | Exact Tab Label | Header Subtitle | Primary Focus |
| :-: | :--- | :--- | :--- | :--- |
| 1 | `overview` | `Overview` | `Academic health, student engagement, early risk, and learning outcomes.` | Executive KPIs, academic year comparison (`AcademicYearCompareCard`), and cross-domain summary. |
| 2 | `outcomes` | `Learning Outcomes` | `Measure curriculum effectiveness, concept mastery and overall academic achievement.` | Concept mastery, curriculum effectiveness, and outcome achievement metrics. |
| 3 | `funnel` | `Student Funnel` | `Track how students progress from enrollment to mastery, and identify where they're dropping off.` | Stage-by-stage progression funnel and stuck student roster. |
| 4 | `benchmark` | `Cohort Benchmark` | `Compare academic performance across cohorts, sections and departments with campus averages.` | Cross-cohort, section, and department comparisons against campus baselines. |
| 5 | `attendance` | `Attendance` | `Attendance patterns, session participation, and student engagement.` | Overall attendance trends, department breakdown, and low-attendance student roster. |
| 6 | `grades` | `Grades & Marks` | `Comprehensive analysis of academic performance, grade distribution and assessment outcomes.` | Grade distributions, subject performance, grade benchmarks, and student grades roster. |
| 7 | `integrity` | `Integrity Violations` | `Monitor proctoring events, unusual behavior, and flagged student conduct.` | Proctoring flags, unusual behavior alerts, and conduct violation telemetry. |
| 8 | `engagement` | `Engagement Signals` | `Lab participation, activity patterns, focus telemetry, and learning consistency.` | Lab participation, focus telemetry, consistency signals, and low-engagement roster. |
| 9 | `risk` | `Risk Early Warning` | `Identify at-risk students early using AI-powered analysis of mastery, grades, attendance, engagement and recency.` | Composite risk score, risk bands (`critical`, `high`, `watch`, `ok`), primary risk driver, and at-risk roster. |
| 10 | `ai-usage` | `AI Usage` | `AI tool usage, hints, and code assistance across labs and assessments.` | Feature breakdown, subject AI reliance, and high AI reliance student roster. |
| 11 | `instructors` | `Instructors` | `Compare teaching effectiveness, student outcomes, and engagement across your institution.` | Instructor comparison matrix across teaching effectiveness, student outcomes, and engagement. |

### 1.3 Complete CSV Export Options (`Export Report` Menu)

| Active Tab | Exact Menu Button Label | Downloaded Contents / Columns |
| :--- | :--- | :--- |
| `overview` | `Export Overview KPIs (CSV)` | Executive overview KPI snapshot. |
| `overview` / `risk` | `Export At-Risk Roster (CSV)` | Student (`full_name`), `RollNumber`, `Section`, `Department`, `RiskScore`, `RiskBand`, `PrimaryDriver`, `Mastery`, `GradeAvg`, `Attendance`, `Engagement`. |
| `risk` | `Export Risk Overview (CSV)` | `Average Risk Score`, `Total Students`, `Critical Risk Students`, `High Risk Students`, `Watch List Students`, `OK Students`. |
| `funnel` | `Export Funnel Stages (CSV)` | Stage-by-stage student progression counts and conversion rates. |
| `funnel` | `Export Stuck Students Roster (CSV)` | Students stalled at intermediate progression stages. |
| `grades` | `Export Grades Roster (CSV)` | Student-level grades and assessment outcomes. |
| `grades` | `Export Subject Performance (CSV)` | Per-subject grade averages and performance aggregates. |
| `grades` | `Export Grade Benchmarks (CSV)` | Institutional grade benchmark comparisons. |
| `attendance` | `Export Attendance Overview (CSV)` | Overall attendance summary statistics. |
| `attendance` | `Export Department Attendance (CSV)` | Attendance breakdown by department. |
| `attendance` | `Export Low Attendance Roster (CSV)` | Students falling below attendance thresholds. |
| `engagement` | `Export Engagement Signals (CSV)` | Engagement telemetry aggregates. |
| `engagement` | `Export Low Engagement Students (CSV)` | Students flagged with low engagement signals. |
| `ai-usage` | `Export AI Usage Overview (CSV)` | Overall AI tool usage metrics in labs and assessments. |
| `ai-usage` | `Export Feature Breakdown (CSV)` | Per-feature AI invocation and reliance breakdown. |
| `ai-usage` | `Export Subject AI Reliance (CSV)` | Subject-level AI reliance scores. |
| `ai-usage` | `Export High AI Reliance Roster (CSV)` | Students with elevated AI reliance flags. |
| `instructors` | `Export Instructor Matrix (CSV)` | Instructor effectiveness, outcomes, and engagement comparison matrix. |
| `benchmark` | `Export Cohort Benchmarks (CSV)` | Cohort, section, and department benchmark dataset. |
| `outcomes` | `Export Learning Outcomes (CSV)` | Learning outcome and mastery dataset. |

### 1.4 Step-by-Step "How to Use" Workflows

#### Workflow 1: Filter Analytics by Academic Scope and Compare Periods
1. Open **Analytics** (`/institution/analytics`) from the sidebar.
2. Select the target tab (for example, **Overview**, **Grades & Marks**, or **Cohort Benchmark**).
3. Use the scope filters (Academic Year, Department, Section, Batch, Subject) to narrow the dataset; URL query parameters update automatically so the view is bookmarkable and shareable.
4. Set the **Date Range** window (default is `30` days).
5. Enable the **Compare Period** toggle (`?compare=true`) where available to display period-over-period deltas.
6. On the **Overview** tab, inspect the **AcademicYearCompareCard** to compare multi-year institutional performance.

#### Workflow 2: Identify and Export At-Risk Students
1. Click the **Risk Early Warning** tab (`/institution/analytics?tab=risk`).
2. Click **How it works?** to review how mastery, grades, attendance, engagement, and recency feed the composite risk score.
3. Review the risk band counts (`Critical`, `High`, `Watch`, `OK`) and inspect `PrimaryDriver` for flagged students.
4. Optionally narrow to a specific Department, Section, Batch, or Subject.
5. Click **Export Report** (purple top-right button) → select **Export Risk Overview (CSV)** for leadership summaries or **Export At-Risk Roster (CSV)** for advisor outreach.

#### Workflow 3: Audit High AI Reliance & Integrity Flags
1. Open the **AI Usage** tab (`/institution/analytics?tab=ai-usage`) to inspect subject-level AI reliance and feature usage across labs/assessments.
2. Click **Export Report** → **Export High AI Reliance Roster (CSV)** to pull the student list exceeding reliance norms.
3. Switch to **Integrity Violations** (`/institution/analytics?tab=integrity`) to cross-check proctoring events, unusual behavior, and flagged student conduct in the same time window.
4. Click **How it works?** on either tab if you need the exact calculation methodology.

#### Workflow 4: Review or Adjust Formulas & Thresholds
1. From any tab on `/institution/analytics`, click **Formulas & Thresholds** (sliders icon in the header).
2. Inspect or update institutional metric weights and thresholds inside the `AnalyticsConfigModal`.
3. Save your changes to refresh dependent charts, risk bands, and rosters.

### 1.5 Edge Cases, Guards & Troubleshooting

| Scenario / Symptom | Cause | Resolution / Guard |
| :--- | :--- | :--- |
| Visiting `/institution/analytics?tab=ai` shows **AI Usage** | Legacy `?tab=ai` query value is mapped to `ai-usage`. | Expected behavior; bookmark `?tab=ai-usage` going forward. |
| `How it works?` button does not appear | Active tab is `grades` or `instructors` (which do not render the guide button in the header). | Expected per header visibility condition (`overview`, `integrity`, `risk`, `benchmark`, `outcomes`, `funnel`, `attendance`, `engagement`, `ai-usage` only). |
| An export menu option is missing | Export items are conditionally rendered only when the active tab's query data has finished loading (e.g., `riskQuery.data`). | Wait for the tab's data to load or verify the selected filters return results before opening **Export Report**. |
| Empty rosters or zeroed KPIs | Overly restrictive combination of `academic_year`, `dept`, `section`, `batch`, and `subject` filters. | Clear one or more scope filters in the filter bar or expand the `range` beyond 30 days. |

---

## 2. AI & Usage (`/institution/ai-usage`)

### 2.1 Route, Sidebar Path & Access

- **Route:** `/institution/ai-usage`
- **Tab Query Parameter:** `?tab=` supporting all 7 tabs: `overview`, `users`, `quotas`, `features`, `safety`, `logs`, `approvals`.
- **Sidebar Path:** Institution Admin Sidebar → **AI & Usage** (also deep-linked from Security & Compliance via **AI Governance** → `/institution/ai-usage?tab=safety`).
- **Page Title:** `AI & Usage`
- **Global Export Endpoint:** `GET /institution/ai/export` — generates `nexlab_ai_${exportType}_${YYYY-MM-DD}.csv` where `exportType` is one of `'usage_logs'`, `'audit_logs'`, `'policies'`, `'summary'`, or `'all'`.
- **Global Header Export Button:** `Export all AI usage data as CSV` (`aria-label`).

### 2.2 Complete UI & Options Reference — All 7 Tabs

#### Tab 1: `overview` — Overview

| Section / Widget | Exact Labels / Fields | Options / Interactive Elements | Behavior |
| :--- | :--- | :--- | :--- |
| **5 KPI Cards** | `Total AI Calls`, `Active Users`, `Total Tokens`, `Estimated Cost`, `Blocked Requests` | Read-only metric cards | Displays institutional AI call volume, active user count, token consumption, estimated spend, and blocked request count. |
| **Cost Guardrails & Burn-Rate Alerts** | Title: `Cost Guardrails & Burn-Rate Alerts` · Subtitle: `Automated monitoring for budget thresholds (50% / 80% / 100%), 3x burn-rate spikes, and economy auto-downgrades` | Status pill (`All cost guardrails healthy` or `<N> active alert(s)`), `Refresh` button (`aria-label="Refresh cost guardrail alerts"`), `Retry` button on error | Displays active alerts categorized as: **Economy Auto-Downgrade**, **`<N>x Burn-Rate Spike`** (triggers at ≥2×/3× baseline), **`<N>% Budget Threshold`** (50% / 80% / 100%; critical at 100%), or **`Budget Alert`**. Shows current spend vs. monthly budget USD when provided. |
| **AI Usage Trend** | Dual-axis `TrendLineChart` | Hover tooltips showing Date, `Calls` (left Y-axis, purple), and `Users` (right Y-axis, blue dashed) | Plots calls and unique users over time. |
| **Usage by Feature** | `DonutChart` | Visual breakdown | Shows share of AI calls by feature (`percent`, `color`). |
| **AI Governance** (5 Master Switches) | 1. **AI Master Switch** (`ai_master_switch`)<br>2. `Allow for Students` — `Let students use AI features` (`allow_students`)<br>3. `Allow for Instructors` — `Let instructors use AI features` (`allow_instructors`)<br>4. `Content Safety Filter` — `Block harmful or inappropriate content` (`content_safety_filter`)<br>5. `Data Retention` — `Store conversation data for improvement` (`data_retention`) | 5 toggle switches (`handleGovernanceToggle`) | Immediately persists institutional AI governance policies via backend API. |
| **Top Users by AI Usage** | Filter pills: `All Users`, `Students`, `Instructors` · Table columns: `#`, `User`, `Role`, `Calls`, `Tokens`, `Est. Cost`, `Last Used`, `Actions` | `View All` button (switches to `users` tab), row `View` button (switches to `users` tab), paginated at `10` rows/page | Shows highest-consuming users with avatar initials, name, email, role badge, call count, tokens, estimated cost, and last used time. |
| **Quick Actions** | Quick jump cards | Navigation/export shortcuts | Provides one-click access to common governance actions. |
| **Quota Usage** | `QuotaTimelineChart` | Allocated tokens (blue dashed line) vs. Used tokens (purple line) | Displays token utilization curve against institution quota (scaled in `K`). |
| **Usage by Department** | Section heading: `Usage by Department` | Breakdown visual/list | Compares AI usage across institutional departments. |
| **Recent AI Activity** | Section heading: `Recent AI Activity` | Activity feed | Surfaces latest AI interactions across the tenant. |

#### Tab 2: `users` — User Usage

| Section / Widget | Exact Labels / Columns | Controls / Filters | Behavior |
| :--- | :--- | :--- | :--- |
| **5 KPI Cards** | `Total Users`, `Active Users`, `Total API Calls`, `Total Tokens Used`, `Estimated Cost` | Read-only metric cards | Aggregates per-user AI telemetry. |
| **Charts Row** | `Usage Trend`, `Usage by Role`, `Top Features` | Interactive charts | Breaks down user consumption over time, by role, and by feature. |
| **Search & Table** | Search placeholder: `Search users by name or email...` · Table columns: `#`, `User`, `Role`, `Department`, `Total Calls`, `Tokens Used`, `Est. Cost`, `Last Active`, `Quota Usage`, `Status`, `Actions` | Text search, reset user quota action, quota modal trigger | Lets admins inspect individual usage, status, and reset/edit quotas. |
| **Quota Management Card** | Section heading: `Quota Management` | Direct quota controls | Quick quota management panel inside User Usage tab. |
| **Quick Actions Card** | `Export User Usage (CSV)` (`aria-label="Export user usage logs as CSV"`) · `Need Help?` | Clickable action card | Triggers `handleExportCSV` for user usage logs. |

#### Tab 3: `quotas` — Quota Management

| Section / Widget | Exact Labels / Columns | Controls / Filters | Behavior |
| :--- | :--- | :--- | :--- |
| **4 KPI Cards** | `Institution Quota`, `Total Allocated`, `Remaining Quota`, `Active Users` | Read-only metric cards | Tracks pool capacity vs. assigned user allocations. |
| **Charts Row** | `Quota Usage Overview`, `Quota Distribution` | Visual charts | Displays overall burn and distribution of allocated quotas. |
| **Quick Actions Card** | `Download quota policies report as CSV` (`aria-label`) | Clickable action card | Exports institutional quota policy CSV via `handleExportCSV('policies')`. |
| **Search & Bulk Controls** | Search placeholder: `Search users by name or email...` · Bulk Update button | Opens `Bulk Update User Quotas` modal | Allows mass quota updates by role. |
| **Quotas Table** | Columns: `#`, `User`, `Role`, `Department`, `Current Usage`, `Allocated Quota`, `Remaining`, `Usage %`, `Reset Date`, `Status`, `Actions` | Row action opens `Update Quota - <name>` modal | Displays exact monthly token allowance, remaining balance, percent consumed, reset date, and status. |

#### Tab 4: `features` — Features & Models

| Section / Widget | Exact Labels / Options | Controls / Sub-Tabs | Behavior |
| :--- | :--- | :--- | :--- |
| **Filters Bar** | Search: `Search features...`<br>Category dropdown: `All Categories`, `Learning Support`, `Development`, `Assessment`, `Content`, `Analytics`, `Integrity`, `Productivity`, `Accessibility`, `Vision`<br>Role dropdown: `All Roles`, `Students`, `Instructors`, `TAs`, `Admins`<br>Status dropdown: `All Status`, `Enabled`, `Disabled` | Instant client/query filtering | Narrows the AI feature catalog list. |
| **Right-Pane Feature Inspector** | Header: Feature name, description, master enable/disable toggle (`aria-label="Toggle <name>"`) | 4 Sub-tabs: **`Overview`**, **`Role Access`** (`roles`), **`Settings`**, **`Usage Stats`** (`stats`) | Detailed inspection and configuration pane for the selected AI feature. |
| — Sub-tab `Overview` | Fields: `Category`, `Supported Content`, `Default Model`, `Rate Limit` (`req/hr/user`), `Cost per 1K tokens` (`est.`), `Status` (`Enabled` / `Disabled`) | Buttons: `View Analytics` (switches to `overview` tab), `Edit Config` (opens `Configure <feature>` modal) | Summarizes feature capabilities, cost estimate, and status. |
| — Sub-tab `Role Access` | Lists authorized roles: `Students`, `Instructors`, `TAs`, `Admins` | Badges: `Granted` (green) / `Restricted` (red) | Shows which roles can invoke the selected feature. |
| — Sub-tab `Settings` | Read-only display fields: `Rate Limit (Requests/Hour)`, `Inference Model` | Edit via `Edit Config` button on `Overview` sub-tab | Displays current active runtime settings. |
| — Sub-tab `Usage Stats` | `30-Day Invocations` (`calls`), `Avg. Latency` (`ms`), `Error / Flag Rate` (`%`) | Read-only telemetry | Tracks 30-day feature reliability and volume. |

#### Tab 5: `safety` — Safety & Compliance

| Section / Widget | Exact Labels / Columns | Controls / Actions | Behavior |
| :--- | :--- | :--- | :--- |
| **4 KPI Cards** | `Security Score`, `Active Users`, `Security Alerts`, `Compliance Status` | Read-only metric cards | Mirrors core institutional security posture inside AI & Usage. |
| **Charts & Quick Actions** | `Security Events` (`SecurityEventsChart`: Successful logins `#7c3aed`, Failed logins `#ef4444`, Policy violations `#f59e0b`), `Login Locations`, `Quick Actions` (`Export security audit logs as CSV`) | Export action card | Tracks authentication & policy violation trends over time. |
| **Recent Security Events Table** | Columns: `#`, `Event`, `User`, `IP Address`, `Location`, `Severity`, `Time` | Read-only table | Displays latest flagged security events. |
| **Compliance & Retention Cards** | `Compliance Frameworks`, `Data Retention` | Status cards | Summarizes framework compliance status and retention settings. |

#### Tab 6: `logs` — AI Usage Logs

| Section / Widget | Exact Labels / Options / Columns | Controls / Inspector | Behavior |
| :--- | :--- | :--- | :--- |
| **4 KPI Cards** | `Total Logs`, `Unique Users`, `Total Tokens`, `Failed Requests` | Read-only metric cards | Summarizes log volume, unique actors, token volume, and failures. |
| **Charts Row** | `Activity Trend` (`ActivityTrendChart`: Total requests, Successful `#7c3aed`, Failed `#ef4444`, Avg. Time `#06b6d4`), `Logs by Event Type` | Interactive hover tooltips | Visualizes daily success/failure/latency dynamics and event type breakdown. |
| **Filters Bar** | Search: `Search logs (user, feature, request ID, etc...)`<br>Event Type: `All Event Types`, `AI Request`, `Quota Limit`, `Feature Access`, `Auth Event`, `Error`, `System Event`<br>User Role: `All Users`, `Students`, `Instructors`, `TAs`, `Admins`<br>Feature (`aria-label`): `All Features`, `Chat Assistant`, `Answer Evaluation`, `Code Help`, `Content Generation`, `Data Analysis`, `Hint System`, `Viva Question`, `Image Analysis`<br>Status (`aria-label="Filter logs by status"`): `All Status`, `Success` (`success`), `Blocked` (`blocked`), `Failed` (`failed`) | Resets pagination to page 1 on change | Filters table rows across event type, role, feature, status, and search query. |
| **Logs Table** | Columns: `#`, `Timestamp ↓`, `User`, `Event Type`, `Feature`, `Model`, `Tokens`, `Status` (`Success` / `Blocked` / `Failed`), `Response Time`, `Actions` (`Inspect Log` eye icon) | Click row or eye icon to open in right-hand Inspector; paginated with `<`, page numbers, `...`, last page, `>` | Displays full chronological AI event log. |
| **Right-Pane Log Inspector** | Metadata: `Request ID` (with copy button), `User`, `Role`, `Feature`, `Model`, `Tokens Used` (`<total> (<in> in + <out> out)`), `Response Time`, `IP Address`, `Location`, `Timestamp`, `Status` · `Request Preview` (with `Copy` button) · `Response Preview` (with `Copy` button) | Button: `View Full Response` (opens `AI Request Details` modal) | Inline forensic preview of any selected AI request. |

#### Tab 7: `approvals` — Pending Approvals

| Section / Widget | Exact Labels / Options | Controls / Actions | Behavior |
| :--- | :--- | :--- | :--- |
| **Header Card** | Title: `Pending Approvals` · Subtitle: `Review, approve, reject, or escalate high-impact AI actions requested within your institution` | `Refresh` button (`Refreshing...` while loading), **6 Status Filter Pills**: `all`, `pending`, `escalated`, `executed`, `rejected`, `expired` | Filters human-in-the-loop approval requests by lifecycle state. |
| **Approval Request Card** | Title (`action_title` / `title` / `tool_name` / `action`), optional `summary`, `Requester`, optional `Expires` timestamp, Risk badge (`LOW RISK`, `MEDIUM RISK`, `HIGH RISK`, `CRITICAL RISK`), Status badge (`pending`, `escalated`, `executed`/`approved`, `rejected`, `expired`), optional `Rejection reason:` / `Reason:` banner | `Show Payload Preview` / `Hide Payload Preview` toggle (dark JSON `<pre>` viewer) | Lets admins inspect exact tool arguments (`payload` / `args` / `tool_args`) before acting. |
| **Pending Card Actions** | Shown only when `status === 'pending'`:<br>1. `Approve & Execute` (primary button)<br>2. `Reject` (red secondary button)<br>3. `Escalate to Platform Admin` (violet secondary button) | Clicking `Reject` reveals inline panel with required label `Rejection Reason (required)`, textarea placeholder `Explain why this action request is being rejected...`, `Confirm Reject` (disabled if empty/whitespace), and `Cancel`. | Executes, rejects with mandatory justification, or escalates high-impact AI actions. |

#### Modals on `/institution/ai-usage`

| Modal Title | Trigger | Exact Form Fields / Options | Buttons |
| :--- | :--- | :--- | :--- |
| `Update Quota - <name>` | Row action in **Quotas** tab | `Monthly Token Quota` (numeric input; displays `Current allocation: <N> tokens/month`) | `Cancel`, `Save Changes`, Close (`X`) |
| `Bulk Update User Quotas` | **Bulk Update** button in **Quotas** tab | `Target Role` dropdown: `All Students` (`student`), `All Instructors` (`instructor`), `All Admins` (`admin`) · `New Monthly Token Limit` (numeric input) | `Cancel`, `Apply to Role`, Close (`X`) |
| `Configure <feature>` | `Edit Config` button inside **Features** tab → `Overview` sub-tab | `Rate Limit (req/hour/user)` (numeric input) · `Inference Model` (text input) | `Cancel`, `Save Configuration`, Close (`X`) |
| `AI Request Details` | `View Full Response` button in **Logs** tab Inspector | Metadata grid (`User` + email, `Role / Feature`, `Model / Status`, `Tokens & Latency`), `User Prompt / Request` (`Copy Prompt`), `AI Generated Response` (`Copy Response`) | `Copy JSON`, `Close`, Close (`X`) |

### 2.3 Step-by-Step "How to Use" Workflows

#### Workflow 1: Respond to Cost Guardrails & Burn-Rate Alerts
1. Open **AI & Usage** (`/institution/ai-usage?tab=overview`).
2. Check the **Cost Guardrails & Burn-Rate Alerts** card directly below the 5 KPI cards.
3. Click **Refresh** to pull the latest threshold evaluation (50%, 80%, 100%, burn-rate spikes ≥2×/3×, or economy auto-downgrades).
4. If a **100% Budget Threshold** or **3x Burn-Rate Spike** alert appears:
   - Inspect **Top Users by AI Usage** (switch pills between `All Users`, `Students`, `Instructors`) and **Usage by Department**.
   - If spend must be halted immediately, toggle **AI Master Switch** (`ai_master_switch`) or `Allow for Students` **OFF** inside **AI Governance**.
   - Alternatively, switch to the **Quotas** or **Features** tab to lower token limits or rate limits (`req/hour/user`).

#### Workflow 2: Toggle AI Governance Policies
1. On **AI & Usage** → **Overview**, locate the **AI Governance** card.
2. Toggle any of the 5 switches as required:
   - **AI Master Switch** — Institution-wide kill switch for all AI features.
   - **Allow for Students** — Enables/disables student access to AI tools.
   - **Allow for Instructors** — Enables/disables instructor access to AI tools.
   - **Content Safety Filter** — Enables/disables automated blocking of harmful/inappropriate content.
   - **Data Retention** — Enables/disables storing AI conversation data for improvement.
3. Confirm the switch reflects the new state and verify the change appears in the **Audit Log** (`/institution/audit-log`).

#### Workflow 3: Update an Individual or Bulk Monthly Token Quota
1. Open the **Quotas** tab (`/institution/ai-usage?tab=quotas`).
2. **Individual Update:** Search in `Search users by name or email...`, click the row edit action to open **`Update Quota - <name>`**, enter the new **`Monthly Token Quota`**, and click **`Save Changes`**.
3. **Bulk Role Update:** Click the **Bulk Update** button to open **`Bulk Update User Quotas`**, choose **`Target Role`** (`All Students`, `All Instructors`, or `All Admins`), enter **`New Monthly Token Limit`**, and click **`Apply to Role`**.
4. Click **`Download quota policies report as CSV`** in **Quick Actions** to archive the updated policy snapshot.

#### Workflow 4: Configure an AI Feature's Rate Limit & Inference Model
1. Open the **Features** tab (`/institution/ai-usage?tab=features`).
2. Narrow the list using `Search features...`, **Category**, **Role**, and **Status** filters.
3. Select a feature to populate the right-hand inspector.
4. Use the top-right toggle (`aria-label="Toggle <name>"`) to enable/disable the feature immediately.
5. Check the **`Role Access`** sub-tab to confirm which roles are `Granted` vs. `Restricted`.
6. Return to **`Overview`** sub-tab → click **`Edit Config`** to open **`Configure <feature>`**.
7. Update **`Rate Limit (req/hour/user)`** and/or **`Inference Model`**, then click **`Save Configuration`**.

#### Workflow 5: Investigate a Specific AI Prompt, Blocked Request, or Failure
1. Open the **Logs** tab (`/institution/ai-usage?tab=logs`).
2. Set **Status** to `Blocked` or `Failed`, or filter by **Event Type** (e.g., `Quota Limit`, `Error`), **User Role**, and **Feature** (e.g., `Chat Assistant`, `Code Help`, `Hint System`, `Viva Question`).
3. Optionally search by user name, feature, or `request_id` in `Search logs (user, feature, request ID, etc...)`.
4. Click the target row (or its eye icon `Inspect Log`) to load the **Right-Pane Log Inspector**.
5. Copy the `Request ID`, inspect token breakdown (`in + out`), latency, IP, location, and previews.
6. Click **`View Full Response`** to open **`AI Request Details`**, then use **`Copy Prompt`**, **`Copy Response`**, or **`Copy JSON`** for escalation or ticket records.

#### Workflow 6: Review, Approve, Reject, or Escalate Pending AI Approvals
1. Open the **Approvals** tab (`/institution/ai-usage?tab=approvals`).
2. Filter with the status pills (`all`, `pending`, `escalated`, `executed`, `rejected`, `expired`) — choose **`pending`** for actionable items.
3. Inspect the card's **Risk badge** (`LOW`, `MEDIUM`, `HIGH`, `CRITICAL`), **Requester**, and **Expires** timestamp.
4. Click **`Show Payload Preview`** to review the exact JSON payload before approving.
5. Choose one action:
   - **`Approve & Execute`** — Immediately authorizes and runs the requested AI action.
   - **`Reject`** — Opens the inline rejection form; enter a mandatory reason in **`Rejection Reason (required)`** and click **`Confirm Reject`**.
   - **`Escalate to Platform Admin`** — Routes the request upward when institution-level authority is insufficient.

### 2.4 Edge Cases, Guards & Troubleshooting

| Scenario / Symptom | Cause | Resolution / Guard |
| :--- | :--- | :--- |
| **`Confirm Reject`** button is disabled on Approvals tab | `rejectReason.trim()` is empty. | Rejection requires a non-empty written justification before submitting. |
| **Settings** sub-tab inputs inside Features Inspector cannot be typed into | `Rate Limit (Requests/Hour)` and `Inference Model` on the `Settings` sub-tab are `readOnly`. | Switch to the **`Overview`** sub-tab inside the Inspector and click **`Edit Config`** to modify them in the modal. |
| **AI Action** buttons (`Approve & Execute`, `Reject`, `Escalate`) missing on an approval card | Actions render only when `status === 'pending'`. | Executed, rejected, escalated, and expired requests are immutable. |
| **Cost Guardrails & Burn-Rate Alerts** shows red error box | Failed fetch from alerts endpoint. | Click **`Retry`** in the error banner or **`Refresh`** in the card header. |
| **DonutChart** appears solid gray | All feature percentages are `0` for the active window. | Normal empty state when no AI calls have occurred yet. |

---

## 3. Security & Compliance (`/institution/security`)

### 3.1 Route, Sidebar Path & Access

- **Route:** `/institution/security`
- **Sidebar Path:** Institution Admin Sidebar → **Security & Compliance** (`activePage="Security & Compliance"`).
- **Page Title:** `Security & Compliance`
- **Subtitle:** `Keep your institution secure, compliant, and in control.`
- **Cache / Refresh:** React Query key `['institution', 'ai-security']` with `staleTime: 30 * 1000` (30 seconds).
- **Error State:** Displays `ErrorRetryBanner` with message `Failed to load Security & Compliance overview.`

### 3.2 Complete UI & Options Reference

| Section / Widget | Exact Labels / Columns | Options / Action Target | Behavior |
| :--- | :--- | :--- | :--- |
| **Header Buttons** | `Refresh` · `Export Audit CSV` | Refetches security overview / downloads CSV via `institutionService.exportAuditLog()` | Toast feedback: `Exporting institution security & audit logs...`, `Audit log CSV downloaded!`, or `Failed to export audit logs`. |
| **4 KPI Cards** | 1. `Security Score` (value + change badge)<br>2. `Active Users` (value + sub)<br>3. `Security Alerts (30d)` (red warning icon if `> 0`, green shield if `0`)<br>4. `Compliance Status` (value + sub) | Read-only metric cards | Top-level security and compliance health summary. |
| **Security Events Chart** | `AreaChart` (last 30 days) · Legend: `Successful logins` (`#7c3aed`), `Failed logins` (`#ef4444`), `Policy violations` (`#f59e0b`) | Empty state: `No security events recorded in the last 30 days.` | Tracks login and policy violation trends over 30 days. |
| **Login Locations Card** | Horizontal progress bars (`country`, `percent% (users users)`) | Empty state: `No login location data recorded in the last 30 days.` | Shows geographic distribution of logins. |
| **Quick Actions Card** | 1. `Two-Factor Authentication`<br>2. `Manage User Access`<br>3. `Export Audit Logs` | Routes to `/institution/profile`, `/institution/users`, or downloads audit CSV | Shortcuts to related security administration pages. |
| **Recent Security Events Table** | Columns: `#`, `Event`, `User`, `IP Address`, `Location`, `Severity` (`critical`/`high` danger, `medium` warning, else active), `Time` · Paginated via `TablePagination` (default `10`/page) | Button: `View All Logs` → `/institution/audit-log` · Empty: `No security incidents or policy violations recorded in this period.` | Displays recent security incidents and policy violations. |
| **Compliance Frameworks Card** | Lists frameworks with green check if status matches `/compliant|active|verified/i`, else amber alert | Button: `AI Governance` → `/institution/ai-usage?tab=safety` | Tracks institutional compliance posture across frameworks. |
| **Data Retention Card** | Lists retention key/value pairs (excluding `enabled`) | Button: `Configure` → opens **`Configure Data Retention`** modal | Displays current retention periods for institutional logs and submissions. |
| **`Configure Data Retention` Modal** | Default fallback keys if empty: `code_submissions` (`1 Year`), `ai_prompt_logs` (`90 Days`), `audit_logs` (`2 Years`) · Options (`RETENTION_OPTIONS`): **`30 Days`**, **`90 Days`**, **`180 Days`**, **`1 Year`**, **`2 Years`**, **`3 Years`**, **`5 Years`**, **`7 Years`** | Buttons: `Cancel`, `Save Policy` (`institutionService.updateSecurityRetention(retentionDraft)`), Close (`X`) | Toasts: `Data retention policy updated!` or `Could not update data retention settings`. |

### 3.3 Step-by-Step "How to Use" Workflows

#### Workflow 1: Review 30-Day Security Posture & Incidents
1. Navigate to **Security & Compliance** (`/institution/security`).
2. Click **`Refresh`** if you need data newer than the 30-second cache.
3. Inspect the 4 KPI cards—pay immediate attention if **`Security Alerts (30d)`** shows a red warning icon (`> 0`).
4. Review **`Security Events`** for spikes in **Failed logins** or **Policy violations**, and check **`Login Locations`** for unexpected countries.
5. Scroll to **`Recent Security Events`** to inspect severity (`critical`/`high`/`medium`), user, IP address, location, and timestamp; click **`View All Logs`** to jump to `/institution/audit-log` for deeper filtering.

#### Workflow 2: Update Institutional Data Retention Policy
1. On `/institution/security`, locate the **`Data Retention`** card in Row 3.
2. Click **`Configure`** to open the **`Configure Data Retention`** modal.
3. For each data category (e.g., `code_submissions`, `ai_prompt_logs`, `audit_logs`), select a retention duration from: `30 Days`, `90 Days`, `180 Days`, `1 Year`, `2 Years`, `3 Years`, `5 Years`, or `7 Years`.
4. Click **`Save Policy`** and wait for the confirmation toast: **`Data retention policy updated!`**.

#### Workflow 3: Export Security & Audit Logs for External Compliance Review
1. Click **`Export Audit CSV`** in the page header (or **`Export Audit Logs`** under **Quick Actions**).
2. Confirm the progress toast `Exporting institution security & audit logs...` followed by `Audit log CSV downloaded!`.

### 3.4 Edge Cases, Guards & Troubleshooting

| Scenario / Symptom | Cause | Resolution / Guard |
| :--- | :--- | :--- |
| `Failed to load Security & Compliance overview.` banner | Network/API error on `['institution', 'ai-security']`. | Click the retry button inside `ErrorRetryBanner` or header **`Refresh`**. |
| `Could not update data retention settings` toast | Backend validation or network error when saving `retentionDraft`. | Confirm all keys use valid `RETENTION_OPTIONS` values and retry. |
| `Compliance Frameworks` shows amber alert icon | Framework status does not match `compliant`, `active`, or `verified`. | Review the specific framework requirement and follow **`AI Governance`** (`/institution/ai-usage?tab=safety`) to remediate. |
| `No login location data recorded in the last 30 days.` | No login geolocation events captured in the past 30 days. | Expected for newly provisioned or inactive tenants. |

---

## 4. Audit Log (`/institution/audit-log`)

### 4.1 Route, Sidebar Path & Access

- **Route:** `/institution/audit-log`
- **Sidebar Path:** Institution Admin Sidebar → **Audit Log** (`activePage="Audit Log"`).
- **Page Title:** `Audit Log`
- **Subtitle:** `Track and monitor all important actions performed in your institution.`

### 4.2 Complete UI & Options Reference

#### Header Controls, KPIs & Analytics Charts

| Section / Widget | Exact Labels / Options | Behavior |
| :--- | :--- | :--- |
| **Date Range Picker** | Presets: `7d` (`Last 7 Days`), `30d` (`Last 30 Days`), `90d` (`Last 90 Days`), `custom` (reveals `From:` / `To:` date inputs + **`Apply custom range`** button, disabled until both dates set) | Controls the active window for KPIs, charts, insights, table rows, and CSV exports. |
| **Header Export Button** | `Export CSV` | Downloads filtered audit logs via `institutionService.exportAuditLog(...)`. |
| **4 KPI Cards** | 1. `Total Events`<br>2. `Active Users` (subtitle: `Performed actions`)<br>3. `Modules` (subtitle: `Affected`)<br>4. `Critical Events` (red warning icon if `> 0` with `↑` + `Requires attention`; green shield if `0` with `All clear`) | Summarizes activity volume, actor breadth, affected modules, and critical events in the selected range. |
| **Activity Overview Chart** | Spline area chart (`svg`) with dropdown selector: **`Daily`**, **`Weekly`** | Hovering data points shows tooltip `<date>: <count> events`. |
| **Events by Module Chart** | Donut chart with center total (`<count> Events` or `—` while loading) and legend listing module names + counts | Breaks down event counts by institutional module. |

#### Filter Bar

| Control | Exact Label / Placeholder | Options | Behavior |
| :--- | :--- | :--- | :--- |
| User Filter | `All Users` | `usersList` populated dynamically from institution users | Filters logs by acting user ID; resets page to `1`. |
| Module Filter | `All Modules` | `modulesList` populated dynamically | Filters logs by module; resets page to `1`. |
| Action Filter | `All Actions` | `actionsList` formatted as Title Case (underscores replaced by spaces) | Filters logs by action type; resets page to `1`. |
| Severity Filter | `All Severities` | `Low` (`low`), `Medium` (`medium`), `High` (`high`) | Filters logs by event severity; resets page to `1`. |
| Custom Date Inputs | `From:` / `To:` (`type="date"`) | Shown only when `dateRangePreset === 'custom'` | Defines custom start and end dates. |
| Search Input | Placeholder: `Search by user, action, details, or IP address...` | Pressing `Enter` applies filters; inline `X` clears search immediately | Matches user, action, details, or IP address. |
| Filter Action Buttons | `Clear Filters` · `Apply Filters` | Button actions | Resets all filters or commits the current search/filter criteria. |

#### Audit Log Table, Pagination & Right Widgets

| Section / Widget | Exact Labels / Columns | Options / Actions | Behavior |
| :--- | :--- | :--- | :--- |
| **Table Columns** | `#`, `Date & Time ⌵`, `User` (name + email; fallback `System` / `system@nexlab.internal`), `Action` (formatted badge), `Module` (with icon), `Details` (full tooltip on hover), `IP Address` (chip or `—`), `Severity ⌵` (pill; default `low`), `Expand` (`MoreHorizontal` button `View Event Details`) | Click any row or the `...` button to open **`Audit Event Details`** modal | Displays paginated institutional audit trail. Error state: `ErrorRetryBanner` (`Could not load audit log entries. Please try again.`). Empty state: `No audit events found matching the criteria.` |
| **Pagination Footer** | `Showing <start>-<end> of <total> events`, page buttons (`<`, numbered pages, `...`, `>`) · `Rows per page` dropdown: **`8`**, **`15`**, **`25`**, **`50`** | Changes reset page to `1` | Controls table page size and navigation. |
| **Recent Critical Events Widget** | Shows up to 4 most recent critical events (title, formatted time, actor) | **`View All`** link sets Severity filter to `high` and resets to page `1`; clicking any item opens **`Audit Event Details`** modal | Fast triage for high-severity events. |
| **Quick Insights Widget** | 1. `Most Active User` (`<N> actions`)<br>2. `Most Common Action` (`<N> times`)<br>3. `Peak Activity Time` (`range` or `No activity in range`)<br>4. `Top Module` (`<N> events`) | Read-only summary cards | Surfaces automated activity patterns in the active range. |
| **`Audit Event Details` Modal** | Fields: `Event ID`, `Date & Time`, `Actor` (`actor_name` / `System`, `actor_email` / `system@nexlab.internal`), `Action`, `Module`, `Severity`, `Client IP Address`, `Full Description & Payload`, and optional `Target` (`target_type (target_id)`) | Close modal | Forensic inspection view for a single audit event. |

### 4.3 Step-by-Step "How to Use" Workflows

#### Workflow 1: Filter Audit Logs to Investigate a Specific Incident
1. Open **Audit Log** (`/institution/audit-log`).
2. Choose a date preset (**`Last 7 Days`**, **`Last 30 Days`**, or **`Last 90 Days`**), or select custom mode, pick **`From:`** and **`To:`** dates, and click **`Apply custom range`**.
3. Narrow down using the 4 dropdowns: **`All Users`**, **`All Modules`**, **`All Actions`**, and **`All Severities`** (`Low`, `Medium`, `High`).
4. Optionally type a name, action, detail keyword, or IP address into `Search by user, action, details, or IP address...`, then press `Enter` or click **`Apply Filters`**.
5. Adjust **`Rows per page`** (`8`, `15`, `25`, or `50`) if reviewing a large batch of events.

#### Workflow 2: Triage Critical Events & Inspect Full Event Payloads
1. Check the **`Critical Events`** KPI card and the right-hand **`Recent Critical Events`** widget.
2. Click **`View All`** on **Recent Critical Events** to automatically filter the table to **`High`** severity.
3. Click any row (or the **`...`** / `View Event Details` button) to open **`Audit Event Details`**.
4. Record the `Event ID`, `Date & Time`, `Actor` name/email, `Client IP Address`, `Target` (`target_type (target_id)`), and `Full Description & Payload`.

#### Workflow 3: Switch Chart Granularity & Export Compliance CSV
1. In the **`Activity Overview`** chart card, switch the top-right dropdown between **`Daily`** and **`Weekly`** to spot spikes or off-hours anomalies.
2. Check **`Quick Insights`** to identify the **Most Active User**, **Most Common Action**, **Peak Activity Time**, and **Top Module**.
3. Click **`Export CSV`** in the header to download the audit trail for archival or external compliance review.

### 4.4 Edge Cases, Guards & Troubleshooting

| Scenario / Symptom | Cause | Resolution / Guard |
| :--- | :--- | :--- |
| **`Apply custom range`** button is disabled | One or both of `From:` / `To:` date inputs are empty. | Select both start and end dates to enable the button. |
| Actor shows `System` / `system@nexlab.internal` | Event was triggered automatically by a backend job or system policy rather than a human user. | Expected fallback display when `actor_name` / `actor_email` is null. |
| `Could not load audit log entries. Please try again.` banner | API fetch failed for the current query parameters. | Click retry inside `ErrorRetryBanner`, or click **`Clear Filters`** and retry. |
| Search text does not filter table while typing | Search applies on `Enter` or clicking **`Apply Filters`**. | Press `Enter` or click **`Apply Filters`** after typing; clicking the `X` icon clears and resets immediately. |
| Clicking a `Recent Critical Events` item opens modal with `target_id` blank | Summary widget records omit `target_id` and map `action` to `'Critical Event'`. | Filter the main table by `High` severity (click **`View All`**) to inspect the full raw database record. |

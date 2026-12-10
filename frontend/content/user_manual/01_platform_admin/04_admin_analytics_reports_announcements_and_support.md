# Platform Admin Manual — Chapter 04: Analytics, Reports, Announcements, Support, Settings & Profile

> **Scope:** Exhaustive, page-by-page operational guide for Platform Administrators (`platform_admin`). Every tab, KPI card, chart, filter dropdown value, button, toggle, modal, form field, and workflow below is verified directly against the current NexLab frontend TSX implementation.

---

## Quick Navigation Index

| Page | Route | Sidebar / System Path | Primary Purpose |
| :--- | :--- | :--- | :--- |
| [Platform Analytics](#1-platform-analytics-adminanalytics) | `/admin/analytics` | **Overview → Platform Analytics** | Growth, unit economics, tenant health benchmarking, AI telemetry |
| [Reports & Exports](#2-reports--exports-adminreports) | `/admin/reports` | **Operations & AI → Reports & Exports** | One-click CSV downloads (3 server exports, 5 live snapshots) |
| [Platform Announcements](#3-platform-announcements-adminannouncements) | `/admin/announcements` | **Governance & Support → Announcements** | Targeted broadcasts, scheduling, drafts, delivery retries |
| [Unified Support Desk](#4-unified-support-desk-adminsupport) | `/admin/support` | **Governance & Support → Support Desk** | Cross-tenant ticket triage, SLA tracking, internal notes, canned replies |
| [Platform Settings](#5-platform-settings-adminsettings) | `/admin/settings` | **System → Platform Settings** (Profile menu / `Ctrl+K`) | Feature flags, maintenance mode, quotas, encrypted LLM provider keys |
| [My Profile](#6-my-profile-adminprofile) | `/admin/profile` | **System → Profile** (Profile menu / `Ctrl+K`) | Personal administrator account details and password change |
| [Assignments Redirect](#7-assignments-redirect-adminassignments) | `/admin/assignments` | Legacy URL (no sidebar item) | Automatic server-side redirect to `/admin/content` |

> **Tip (`Ctrl+K` / `Cmd+K`):** Press `Ctrl+K` (Windows/Linux) or `Cmd+K` (macOS) from any Platform Admin page to open the Quick Jump palette and search by page name, group, or keyword (e.g., `mrr`, `flags`, `tickets`, `gdpr`, `password`).

---

## 1. Platform Analytics (`/admin/analytics`)

### 1.1 Route, Sidebar Path & Access

- **Route:** `/admin/analytics` (supports URL query parameter `?tab=growth|revenue|benchmark|ai`; defaults to `growth` if omitted or invalid).
- **Sidebar Path:** **Overview → Platform Analytics** (Quick Jump alias: `Analytics`).
- **Access Role:** Platform Administrator (`platform_admin`).
- **Source File:** `frontend/app/admin/analytics/page.tsx` (`1,174` lines).
- **Data Freshness:** Queries are cached for `60s` (`120s` for AI pricing ledger) and automatically re-fetched when switching time periods or clicking **Refresh**.

### 1.2 Complete UI & Options Reference Table

#### Header & Global Controls

| Control / Element | Exact UI Label | Options / Values | Default | Behavior |
| :--- | :--- | :--- | :--- | :--- |
| Time Period Switcher | `7d`, `30d`, `90d` | `7`, `30`, `90` days | `30d` | Updates all trend, overview, unit-economics, benchmark, and AI queries globally. |
| Refresh Button | `Refresh` | Click | Idle | Calls `refetch()` across all 11 analytics queries simultaneously. Displays spinning icon while refreshing. |
| Users CSV Export | `Users CSV` (busy: `Exporting…`) | Click | Enabled | Downloads `/admin/analytics/export?report=users` as `nexlab-users-{days}d.csv`. |
| Activity CSV Export | `Activity CSV` (busy: `Exporting…`) | Click | Enabled | Downloads `/admin/analytics/export?report=activity` as `nexlab-activity-{days}d.csv`. |
| Error Banner | `Some analytics widgets failed to load. Click Refresh to retry.` (or export error) | `Retry` button | Hidden | Appears if `overviewQuery` fails or a CSV export fails. Clicking `Retry` clears the error and re-fetches all queries. |
| Main Navigation Tabs | `Growth & Engagement` (`?tab=growth`), `Revenue & Unit Economics` (`?tab=revenue`), `Institution Benchmarking` (`?tab=benchmark`), `AI & Execution Telemetry` (`?tab=ai`) | 4 tabs | `Growth & Engagement` | Switching tabs updates the URL via `router.replace()` without scrolling and lazily enables tab-specific API queries. |

#### Tab 1: `Growth & Engagement` (`?tab=growth`)

| Component | Exact Title / Label | Metrics / Series / Columns | Behavior & Thresholds |
| :--- | :--- | :--- | :--- |
| KPI Card 1 | `Total Users` | Cumulative user count; sub-label: `+{new_users} in {days}d` | Displays `—` if unavailable. |
| KPI Card 2 | `Direct Learners` | Total direct (non-institutional) learners; sub-label: `{active} active in window` | Loaded when `Growth & Engagement` tab is active. |
| KPI Card 3 | `Lab Sessions ({days}d)` | Sessions in selected window; sub-label: `{total_sessions} cumulative` | Reflects global `7d` / `30d` / `90d` selector. |
| KPI Card 4 | `Active Institutions` | Active tenant count; sub-label: `Across all paid & free tiers` | Includes free and paid active institutions. |
| Chart 1 | `DAU & New Signups Trend` | Composed chart: `DAU` (area, `#7c3aed`) vs. `New Signups` (line, `#059669`) | Subtitle: `Daily active direct learners vs. new registrations ({days}d)`. Shows informative empty state if both series are all zero. |
| Chart 2 | `Institutional vs. Direct Learners` | Donut chart: `Institutional` (`total_users - direct`), `Direct Individual` | Center readout shows total count and label `Total`. |
| Chart 3 | `Lab Session Activity` | Area chart: `Sessions` across all institutions | Subtitle: `Daily lab sessions across all institutions ({days}d)`. |
| Chart 4 | `Acquisition Funnel` | Horizontal bar chart: `Users` across conversion stages | Requests at least 30 days (`Math.max(days, 30)`). |
| Matrix Table | `Weekly Retention Cohorts` | Columns: `Cohort Week`, `Size`, `W0`–`W7` (default `8 weeks` pill) | Heatmap cell colors: `≥60%` deep violet (`#7c3aed`), `35–59%` medium violet (`#a78bfa`), `15–34%` light violet (`#ddd6fe`), `1–14%` tint (`#f5f3ff`), `0%` gray (`#f1f5f9`). Hover any cell for tooltip: `"{count} of {size} active in Week {wk}"`. |

#### Tab 2: `Revenue & Unit Economics` (`?tab=revenue`)

| Component | Exact Title / Label | Metrics / Series / Values | Behavior |
| :--- | :--- | :--- | :--- |
| KPI Card 1 | `Assigned Plan Run Rate (Est. MRR)` | INR formatted (`en-IN`, 0 decimals); sub-label: `{billed_institutions} assigned paid plan(s) · {mrr_usd} USD eq.` | Falls back to `mrr_inr` if `assigned_plan_mrr_inr` is absent. |
| KPI Card 2 | `Invoiced Collected ({days}d)` | INR collected in window; sub-label: `Est. ARR {arr_inr} INR` | Uses `invoiced_paid_inr_window`. |
| KPI Card 3 | `AI Cost Run Rate / mo (USD)` | Monthly run-rate USD; sub-label: `{ai_cost_usd_window} USD in {days}d` | Formatted to 2 decimals when `< $10`, whole dollars otherwise. |
| KPI Card 4 | `Est. Run-Rate Less AI Cost` | Percentage (`estimated_gross_margin_pct`, 1 decimal); sub-label: `{estimated_gross_margin_usd} USD net / mo` | Displays `—` if null or non-finite. |
| Currency Note Bar | Dynamic `currency_note` | Plain note strip below KPIs | Shown only when returned by the backend. |
| Chart 1 | `Tenant Plan Mix` | Donut chart of active institutions by subscription tier | Center readout shows total tenants (`Tenant` / `Tenants`). |
| Chart 2 | `AI Cost vs. Revenue Margin (USD)` | Vertical bar chart comparing `MRR (USD eq.)` (`#7c3aed`), `AI Cost / mo` (`#e11d48`), and `Est. Gross Margin` (`#059669`) | Tooltip formats values as USD. |

#### Tab 3: `Institution Benchmarking` (`?tab=benchmark`)

| Component | Exact Column / Element | Sortable? | Format / Color Coding / Behavior |
| :--- | :--- | :--- | :--- |
| Header Pill | `{count} tenant(s)` | No | Shows total institutions returned for the selected window. |
| Column 1 | `Institution` | No | Displays institution `name` and monospace `code`. |
| Column 2 | `Plan` | No | Styled plan tag (e.g., `free`, `starter`, `pro`, `enterprise`). |
| Column 3 | `Seats %` | Yes (`seats_pct`) | Percentage + `({students}/{seat_limit})`. |
| Column 4 | `AI Quota %` | Yes (`ai_quota_pct`) | Rounded percentage (`0` decimals) or `—`. |
| Column 5 | `Active Sessions` | Yes (`active_sessions`) | Numeric count. |
| Column 6 | `Open Tickets` | Yes (`open_tickets`) | Highlighted in warning color when `> 0`. |
| Column 7 | `Health Score` | Yes (`health_score`, **default desc**) | 0–100 bar + number. Bar color: `≥70` green (`#10b981`), `45–69` amber (`#f59e0b`), `<45` red (`#ef4444`). |
| Column 8 | `Churn Risk` | No | Styled risk pill (`row.churn_risk`). |
| Row Action | `View` (with chevron) | No | Navigates to `/admin/institutions/{institution_id}`. |

#### Tab 4: `AI & Execution Telemetry` (`?tab=ai`)

| Component | Exact Title / Label | Columns / Series | Behavior |
| :--- | :--- | :--- | :--- |
| Chart 1 | `AI Calls Trend ({days}d)` | Vertical bar chart: `AI Calls` by date | Daily gateway call volume across all tenants and direct users. |
| Chart 2 | `Usage by Feature` | Horizontal bar chart: top `8` AI capabilities by `Calls` | Aggregates `by_feature` across all institutions plus `platform_unscoped`. |
| Table 1 | `Top Institutional AI Consumers` | `Institution`, `Calls`, `Latency` (`ms`), `Fail %`, `Cost (USD)` | Top `8` institutions sorted by `cost_usd` descending. Clicking institution name navigates to `/admin/institutions/{institution_id}`. |
| Table 2 | `Top Individual & User AI Consumers` | `User`, `Scope`, `Calls`, `Tokens`, `Cost` | Top `12` users (`limit: 12`). Clicking user name navigates to `/admin/users/{user_id}`. `Scope` falls back to `account_type` or `Direct`. |
| Table 3 | `Provider & Model Pricing Ledger` | `Provider`, `Model`, `Input / 1M tokens`, `Output / 1M tokens`, `Status` | Rates shown with 3 decimals (e.g., `$0.150`). Status pill: `Active` (green) or `Inactive` (amber). |

### 1.3 Detailed Step-by-Step "How to Use" Workflows

#### Workflow A: Switch Time Window & Refresh Telemetry
1. Navigate to **Overview → Platform Analytics** (`/admin/analytics`).
2. In the top-right toolbar, click **`7d`**, **`30d`**, or **`90d`** to change the lookback window.
3. Wait for charts and KPI cards to update automatically.
4. Click **`Refresh`** anytime to force a live reload across all 11 queries.

#### Workflow B: Export Users or Activity CSV from Analytics
1. Set your desired time period (`7d`, `30d`, or `90d`) in the top toolbar.
2. Click **`Users CSV`** to download `nexlab-users-{days}d.csv`, or **`Activity CSV`** to download `nexlab-activity-{days}d.csv`.
3. Note that both buttons disable while an export is running (`Exporting…`).
4. If an error banner appears, click **`Retry`** to re-check your session and retry.

#### Workflow C: Audit At-Risk Institutions in Benchmarking
1. Click the **`Institution Benchmarking`** tab (URL updates to `?tab=benchmark`).
2. The table opens sorted by **`Health Score`** descending (highest-health tenants first).
3. Click the **`Health Score`** column header once to toggle ascending order so the lowest-scoring tenants appear at the top.
4. Optionally click **`Open Tickets`**, **`Seats %`**, or **`AI Quota %`** to sort by those columns.
5. Click **`View ›`** on any institution row to open its full management page (`/admin/institutions/{id}`).

#### Workflow D: Investigate High AI Spend or Failure Rates
1. Click the **`AI & Execution Telemetry`** tab (`?tab=ai`).
2. Inspect **`AI Calls Trend ({days}d)`** for spikes and **`Usage by Feature`** to see which AI capability drives volume.
3. Review **`Top Institutional AI Consumers`** for high `Cost (USD)`, elevated `Latency`, or non-zero `Fail %`. Click the institution name to drill down.
4. Review **`Top Individual & User AI Consumers`** to identify individual power users or runaway scripts. Click the user name to open `/admin/users/{id}`.
5. Cross-check unit rates in **`Provider & Model Pricing Ledger`** to confirm spend estimates match active pricing.

### 1.4 Truthful UI Scope Notes & Troubleshooting Table

- **Scope Notes:**
  - The **`Acquisition Funnel`** chart always requests at least `30` days (`Math.max(days, 30)`), even when `7d` is selected.
  - **`Weekly Retention Cohorts`** always displays `8` weekly cohorts regardless of the `7d`/`30d`/`90d` switcher.
  - The **`Users CSV`** and **`Activity CSV`** buttons call `/admin/analytics/export?report={users|activity}` and name the downloaded file with the selected `{days}d` suffix, though the URL itself does not pass a `days` query parameter.
  - The **`Provider & Model Pricing Ledger`** is read-only on this page.

| Issue / Symptom | Likely Cause | Resolution |
| :--- | :--- | :--- |
| `No daily direct-learner activity yet` in DAU chart | Institutional sessions exist, but direct-learner DAU/signups are 0 in the window. | Check `Lab Session Activity` and `Total Users` KPIs; switch to `90d` to widen the view. |
| `Failed to export users/activity CSV` banner | Expired admin session or backend export endpoint error. | Click `Retry`, verify network connectivity, or re-authenticate and retry. |
| `—` shown in `Est. Run-Rate Less AI Cost` or `Seats %` | Missing or non-finite backend metric (e.g., `seat_limit` = 0 or no assigned paid plans). | Expected safe fallback; inspect tenant configuration under **Institutions**. |

---

## 2. Reports & Exports (`/admin/reports`)

### 2.1 Route, Sidebar Path & Access

- **Route:** `/admin/reports`
- **Sidebar Path:** **Operations & AI → Reports & Exports**
- **Access Role:** Platform Administrator (`platform_admin`).
- **Source File:** `frontend/app/admin/reports/page.tsx` (`271` lines).

### 2.2 Complete UI & Options Reference Table

#### Header & Legend

| Element | Exact UI Label | Description |
| :--- | :--- | :--- |
| Summary Counter | `8 available exports` | Total number of downloadable reports on the page. |
| Legend Item 1 | **Server export** — `generated and streamed directly by the backend (3 reports)` | Streams a CSV blob directly from a backend export endpoint. |
| Legend Item 2 | **Live snapshot** — `compiled in-browser from live API telemetry (5 reports)` | Fetches JSON telemetry in the browser and converts it to CSV client-side. |

#### Available Export Cards (All 8 Reports)

| # | Exact Card Title | Source Badge | Button Label | Endpoint / Data Source | Output Filename Pattern | CSV Columns |
| :- | :--- | :--- | :--- | :--- | :--- | :--- |
| 1 | `Audit Log Export (30 days)` | `Server export · CSV` | `Download CSV` | `GET /admin/governance/audit-logs/export?days=30` | `nexlab_audit_30d_YYYY-MM-DD.csv` | Server-defined audit log schema |
| 2 | `Platform Users Export` | `Server export · CSV` | `Download CSV` | `GET /admin/analytics/export?report=users` | `nexlab_users_YYYY-MM-DD.csv` | Server-defined user directory schema |
| 3 | `Platform Activity Export` | `Server export · CSV` | `Download CSV` | `GET /admin/analytics/export?report=activity` | `nexlab_activity_YYYY-MM-DD.csv` | Server-defined activity summary schema |
| 4 | `Cross-Institution Analytics` | `Live snapshot · CSV` | `Download CSV` | `adminService.getCrossInstitutionAnalytics()` | `cross_institution_analytics_YYYY-MM-DD.csv` | `Institution`, `Plan`, `Users`, `Sessions`, `Sessions Per User` |
| 5 | `Sessions Trend (14 days)` | `Live snapshot · CSV` | `Download CSV` | `adminService.getSessionsTrend(14)` | `sessions_trend_14d_YYYY-MM-DD.csv` | `Date`, `Sessions` |
| 6 | `AI Usage Trend (7 days)` | `Live snapshot · CSV` | `Download CSV` | `adminService.getGroqTrend(7)` | `ai_usage_trend_7d_YYYY-MM-DD.csv` | `Date`, `AI Calls` |
| 7 | `AI Usage by Institution (Today)` | `Live snapshot · CSV` | `Download CSV` | `adminService.getGroqUsage()` | `ai_usage_today_YYYY-MM-DD.csv` | `Institution ID`, `Institution Name`, `Calls`, `Tokens`, `Cost USD` |
| 8 | `Platform Overview Summary (30 days)` | `Live snapshot · CSV` | `Download CSV` | `adminService.getAnalyticsOverview(30)` | `platform_overview_30d_YYYY-MM-DD.csv` | `Metric`, `Value` (`Period (days)`, `Total Users`, `New Users (period)`, `Total Sessions`, `Sessions In Period`, `Active Institutions`) |

### 2.3 Detailed Step-by-Step "How to Use" Workflows

#### Workflow A: Download Any Report CSV
1. Open **Operations & AI → Reports & Exports** (`/admin/reports`).
2. Locate the desired report card (check whether it is a **Server export** or **Live snapshot**).
3. Click **`Download CSV`** on that card.
4. While generating, that card's button switches to **`Exporting…`** with a spinner, and all other download buttons are temporarily disabled to prevent concurrent export collisions.
5. Wait for the browser download to start and a success toast to appear (e.g., `"Audit log CSV exported."`, `"Exported {N} institutions."`, or `"Platform overview exported."`).
6. Open the downloaded `.csv` file (UTF-8 encoded, all values RFC-4180 double-quote escaped for live snapshots).

### 2.4 Truthful UI Scope Notes & Troubleshooting Table

- **Scope Notes:**
  - All 8 reports currently export in **CSV** format only (no JSON/PDF toggles or custom date-range pickers on this page).
  - Filenames automatically append the current UTC date (`YYYY-MM-DD`).
  - Only **one** export can run at a time; buttons remain disabled until the active export completes or fails.

| Issue / Symptom | Likely Cause | Resolution |
| :--- | :--- | :--- |
| Toast: `"Export failed. Verify backend connectivity and admin access."` | Network drop, backend error, or expired admin token. | Refresh the page, confirm you are signed in as `platform_admin`, and retry the download. |
| All `Download CSV` buttons are disabled | Another report card is currently exporting. | Wait for the active card's `Exporting…` state to finish. |

---

## 3. Platform Announcements (`/admin/announcements`)

### 3.1 Route, Sidebar Path & Access

- **Route:** `/admin/announcements`
- **Sidebar Path:** **Governance & Support → Announcements** (Quick Jump alias: `Platform Announcements`).
- **Access Role:** Platform Administrator (`platform_admin`).
- **Source File:** `frontend/app/admin/announcements/page.tsx` (`480` lines).

### 3.2 Complete UI & Options Reference Table

#### Header Controls

| Control | Exact UI Label | Behavior |
| :--- | :--- | :--- |
| Refresh Button | `Refresh` | Re-fetches both the live recipient count preview and the announcement history table. |

#### Compose Broadcast Section (`Compose Broadcast`)

| Field / Control | Exact UI Label | Type & Options | Default | Validation / Behavior |
| :--- | :--- | :--- | :--- | :--- |
| Target Audience | `Target Audience` | Select: `All Active Users` (`all`), `Institution Admins` (`institution_admins`), `Instructors` (`instructors`), `Students` (`students`), `Direct Platform Users` (`platform_users`), `Institutions by Plan` (`plan`), `Specific Institution` (`institution`) | `Institution Admins` | Automatically triggers `/admin/announcements/preview` to calculate matching recipients. |
| Subscription Plan *(conditional)* | `Subscription Plan` | Select: `Free` (`free`), `Starter` (`starter`), `Pro` (`pro`), `Enterprise` (`enterprise`) | `Pro` | Shown **only** when `Target Audience` = `Institutions by Plan`. |
| Institution ID *(conditional)* | `Institution ID` | Text input (`Enter institution UUID...`) | Empty | Shown **only** when `Target Audience` = `Specific Institution`. |
| Priority | `Priority` | Select: `Info` (`info`), `Warning` (`warning`), `Critical` (`critical`) | `Info` | When `Critical`, the immediate-send confirmation dialog displays in danger (red) style. |
| Schedule | `Schedule (optional)` | `datetime-local` input | Empty | Disabled when `Save as draft` is checked. Helper text displays your browser timezone (`Your local time ({localTz}) — converted to UTC on submit` or `Scheduled in UTC`). |
| Title | `Title` | Text input (`maxLength={160}`) | Empty | Live character counter (`{title.length} / 160`); turns amber at `≥150`. |
| Message | `Message` | Textarea (`rows={4}`, `maxLength={5000}`) | Empty | Live character counter (`{body.length} / 5000`); turns amber at `≥4800`. |
| Recipient Preview Pill | `{n} matching recipient(s)` (loading: `Calculating…`) | Read-only badge | Live count | Updates automatically whenever audience, plan, or institution UUID changes. |
| Draft Toggle | `Save as draft` | Checkbox | Unchecked | Saves with `status: 'draft'` and disables the `Schedule` input. |
| Submit Button | `Send Broadcast` / `Schedule Broadcast` / `Save Draft` | Button | Disabled until `Title` & `Message` are non-empty | Label updates dynamically based on `Save as draft` and `Schedule` state. |

#### Announcement History Section (`Announcement History`)

| Element | Exact UI Label / Values | Behavior |
| :--- | :--- | :--- |
| Status Filter Pills | `All (N)`, `Sent (N)`, `Scheduled (N)`, `Draft (N)`, `Failed (N)` | Shown when history has at least 1 announcement. Clicking a pill filters the table and resets pagination to page 1. |
| Table Columns | `Announcement` (title + truncated body), `Audience`, `Status` (`sent`, `scheduled`, `draft`, `failed`), `Recipients`, `Date`, `Action` | Displays `created_at` formatted in local locale. |
| Row Action | `Retry Delivery` (for `failed`, `scheduled`, `draft`) or `Delivered` text (for `sent`) | Calls `adminOpsService.retryAnnouncement(item.id)` and refreshes history. |
| Pagination | `TablePagination` (`announcements`) | Defaults to `10` rows per page; supports changing page and page size. |

### 3.3 Detailed Step-by-Step "How to Use" Workflows

#### Workflow A: Send an Immediate Targeted Broadcast
1. Open **Governance & Support → Announcements** (`/admin/announcements`).
2. Select **`Target Audience`** (e.g., `Institution Admins`, `Students`, or `All Active Users`).
   - If you chose **`Institutions by Plan`**, pick `Free`, `Starter`, `Pro`, or `Enterprise`.
   - If you chose **`Specific Institution`**, paste the exact institution UUID into **`Institution ID`**.
3. Check the **`{n} matching recipient(s)`** badge once `Calculating…` finishes.
4. Select **`Priority`** (`Info`, `Warning`, or `Critical`).
5. Leave **`Schedule (optional)`** empty and **`Save as draft`** unchecked.
6. Enter a **`Title`** (up to 160 chars) and **`Message`** (up to 5,000 chars).
7. Click **`Send Broadcast`**.
8. In the confirmation dialog (`"Broadcast announcement now?"`), verify the title and recipient count, then click **`Send Broadcast`** (highlighted red if priority is `Critical`).
9. Wait for the success toast: `"Announcement sent to {N} recipient(s)."`

#### Workflow B: Schedule a Future Announcement
1. Configure **`Target Audience`**, **`Priority`**, **`Title`**, and **`Message`** as above.
2. Ensure **`Save as draft`** is unchecked.
3. Click **`Schedule (optional)`** and pick your desired local date and time (automatically converted to UTC ISO timestamp on submit).
4. Notice the submit button changes to **`Schedule Broadcast`**.
5. Click **`Schedule Broadcast`**. No immediate confirmation modal is shown for scheduled broadcasts; a toast confirms `"Announcement scheduled."`

#### Workflow C: Save a Draft Announcement
1. Fill in **`Target Audience`**, **`Priority`**, **`Title`**, and **`Message`**.
2. Check **`Save as draft`** (the schedule picker disables).
3. Click **`Save Draft`**. A toast confirms `"Announcement saved as draft."`

#### Workflow D: Filter History & Retry a Failed / Scheduled / Draft Delivery
1. Scroll to **`Announcement History`**.
2. Click **`Failed (N)`**, **`Scheduled (N)`**, or **`Draft (N)`** to filter matching entries.
3. Click **`Retry Delivery`** in the **`Action`** column of the target row.
4. Wait for the toast `"Announcement delivery retried."` and confirm the updated status pill.

### 3.4 Truthful UI Scope Notes & Troubleshooting Table

- **Scope Notes:**
  - Sending immediately passes `expected_recipients` from the live preview to guard against unintended recipient drift.
  - There is **no** edit or delete button on existing history rows—only **`Retry Delivery`** for non-`sent` items (`failed`, `scheduled`, `draft`).
  - **`Specific Institution`** requires pasting a raw UUID (there is no searchable institution dropdown on this page).

| Issue / Symptom | Likely Cause | Resolution |
| :--- | :--- | :--- |
| `Send Broadcast` button stays disabled | Either `Title` or `Message` is blank/whitespace-only. | Enter non-empty text in both fields. |
| `0 matching recipients` for `Specific Institution` | Invalid or incomplete institution UUID pasted. | Copy the exact UUID from **Institutions** and paste it into `Institution ID`. |
| Submission error toast (`Could not submit announcement.`) | Recipient count changed between preview and submit, or backend validation rejected payload. | Preview automatically refreshes on error—review the updated recipient count and resubmit. |

---

## 4. Unified Support Desk (`/admin/support`)

### 4.1 Route, Sidebar Path & Access

- **Route:** `/admin/support` (supports URL query parameters `?institution_id=<uuid>` to filter by tenant and `?ticket=<uuid>` to pre-open a ticket in the detail pane).
- **Sidebar Path:** **Governance & Support → Support Desk** (also in mobile bottom navigation as **Support**).
- **Access Role:** Platform Administrator (`platform_admin`).
- **Source File:** `frontend/app/admin/support/page.tsx` (`1,184` lines).

### 4.2 Complete UI & Options Reference Table

#### Header, KPI Strip & Role Tabs

| Component | Exact UI Label / Options | Default | Behavior |
| :--- | :--- | :--- | :--- |
| Institution Filter Pill *(URL)* | `Institution Filter: {id.slice(0, 12)}` | Hidden | Shown when `?institution_id=` is present in the URL. |
| Header Button 1 | `Manage Canned Replies` | Click | Opens the **Manage Canned Replies** modal. |
| Header Button 2 | `Refresh` | Click | Re-fetches the ticket queue query. |
| KPI Strip (4 cards) | `Open Tickets`, `In Progress`, `SLA Breached`, `Resolved / Closed` | Live counts | Populated from `/admin/support/tickets` response `counts`. |
| Role Filter Tabs | `All` (`all`), `Institutions` (`institution_admin`), `Instructors` (`instructor`), `Students` (`student`), `Direct Users` (`platform_user`) | `All` | Filters by `requester_role` and resets pagination to page 1. |

#### Queue Filter Bar & Table

| Control / Column | Exact UI Label / Options | Default | Behavior |
| :--- | :--- | :--- | :--- |
| Search Box | Placeholder: `Search ticket #, subject, message...` | Empty | Debounced by `300ms`; sends `q` parameter and resets to page 1. |
| Status Dropdown | `All Statuses` (`all`), `Open` (`open`), `In Progress` (`in_progress`), `Resolved` (`resolved`), `Closed` (`closed`) | `All Statuses` | Filters tickets by status; resets to page 1. |
| Priority Dropdown | `All Priorities` (`all`), `Urgent` (`urgent`), `High` (`high`), `Medium` (`medium`), `Low` (`low`) | `All Priorities` | Filters tickets by priority; resets to page 1. |
| Category Dropdown | `All Categories` (`all`), `Technical` (`technical`), `Bug Report` (`bug`), `Feature Request` (`feature_request`), `Billing` (`billing`), `Account` (`account`), `General` (`general`) | `All Categories` | Filters tickets by category; resets to page 1. |
| SLA Dropdown | `All SLA` (`all`), `SLA Breached` (`true`), `Within SLA` (`false`) | `All SLA` | Filters by `sla_breached`; resets to page 1. |
| Table Columns (Desktop) | `Ticket` (`#number`, reply count, subject, category pill, date), `Requester` (name, role, institution), `Priority`, `Status`, `SLA`, `Assignee` | Sorted by priority (`urgent`→`high`→`medium`→`low`), then newest `created_at` | Clicking any row opens the ticket in the right-hand Detail Pane (on mobile `≤640px`, cards appear and page smoothly scrolls to detail). |
| SLA Badge States | `Breached` (red), `At Risk` (amber, `<2h` until due), `On Track` (green), `SLA Met` (green, resolved/closed) | Calculated client-side | Uses `sla_first_response_due` if no `first_responded_at`, otherwise `sla_resolution_due`. |
| Pagination | `TablePagination` (`ticket`/`tickets`) | `20` per page | Supports page switching and page-size change. |

#### Right-Hand Ticket Detail Pane (`aside`)

| Section / Control | Exact UI Label / Options | Behavior |
| :--- | :--- | :--- |
| Pane Header | `#{ticket_number}`, `SLA: {status}`, subject, requester (`name (email) · role`), institution (`name (code)`), Close button (`X`, `aria-label="Close ticket detail"`) | Pressing `Escape` closes the detail pane (if the Canned Replies modal is not open). |
| Original Message | Styled message block | Preserves whitespace (`white-space: pre-wrap`). |
| Attachments *(if present)* | `Attachments ({count})` | Renders clickable links only for safe `http://`, `https://`, or relative `/` URLs (plain text otherwise). |
| Diagnostics Context *(if present)* | `Diagnostics Context` | Renders auto-attached key/value metadata pairs (objects JSON-stringified). |
| Status Select | `Status`: `Open`, `In Progress`, `Resolved`, `Closed` | Editable metadata control. |
| Priority Select | `Priority`: `Low`, `Medium`, `High`, `Urgent` | Editable metadata control. |
| Assignee Select | `Assignee`: `Unassigned` (`""`) + all support agents (`{full_name} ({email})`) | Editable metadata control. |
| Resolution Note | `Resolution Note (visible to requester on resolve/close)` | Text input (`Optional summary of fix...`). |
| Save Metadata Button | `Update Ticket` (busy: `Saving…`) | Sends `PATCH /admin/support/tickets/{id}` and refreshes list + detail cache. |
| Conversation Thread | `Conversation ({count})` | Color-coded bubbles: internal notes (`#fffbeb` with lock icon and `(Internal Note)`), platform admin replies (`#f5f3ff`), requester replies (`#f8fafc`). |
| Canned Reply Picker | `Insert canned reply…` | Dropdown populated when canned replies exist (`[{category}] {title}`). Appends template body to textarea. |
| Reply Textarea | Placeholder: `Reply to requester…` (or `Write internal note (hidden from requester)…`) | 3-row resizable textarea. |
| Internal Note Toggle | `Internal note only` | Checkbox. Changes button color to amber and label to `Save Note`. |
| Submit Reply Button | `Send Reply` (purple) / `Save Note` (amber) | Disabled when reply text is empty. Sends requester notification only when `Internal note only` is unchecked. |

#### `Manage Canned Replies` Modal

| Field / Control | Exact UI Label / Placeholder | Behavior |
| :--- | :--- | :--- |
| Title Input | `Template title (e.g. Password Reset Guide)` | Required. |
| Category Input | `Category (general)` | Defaults to `general`. |
| Body Textarea | `Template message body…` | Required, 3-row resizable textarea. |
| Cancel Edit Button | `Cancel Edit` | Shown only when editing an existing template; clears form. |
| Save Button | `Add Template` (create) / `Update Template` (edit) | Disabled when title or body is blank. |
| Template Row Actions | Edit (`Pencil` icon) / Delete (`Trash2` icon) | Delete triggers `confirmDialog` (`"Delete canned reply?"`). |

### 4.3 Detailed Step-by-Step "How to Use" Workflows

#### Workflow A: Filter & Triage Urgent or SLA-Breached Tickets
1. Open **Governance & Support → Support Desk** (`/admin/support`).
2. Optionally click a Role Filter tab (**`Institutions`**, **`Instructors`**, **`Students`**, or **`Direct Users`**).
3. Use the dropdowns in the filter bar: set **SLA** to **`SLA Breached`**, **Status** to **`Open`**, or **Priority** to **`Urgent`**.
4. Type a ticket number, subject keyword, or phrase into the search box (results refresh after `300ms`).
5. Click any ticket row to open the right-hand Detail Pane.

#### Workflow B: Update Status, Priority, Assignee & Resolution Note
1. Open a ticket in the Detail Pane.
2. In the gray controls box, update **`Status`**, **`Priority`**, and/or **`Assignee`**.
3. If resolving or closing the ticket, enter a concise summary in **`Resolution Note (visible to requester on resolve/close)`**.
4. Click **`Update Ticket`**.
5. Wait for the `"Ticket updated."` toast.

#### Workflow C: Send a Public Reply (with Optional Canned Reply) or Internal Note
1. In the Detail Pane reply composer, optionally choose a template from **`Insert canned reply…`** to append its text.
2. Edit or type your message in the textarea.
3. For an internal team-only note (hidden from the requester), check **`Internal note only`** (button changes to amber **`Save Note`**). Leave unchecked for a public reply (**`Send Reply`**).
4. Click **`Send Reply`** or **`Save Note`**.
5. Confirm the toast (`"Reply sent & requester notified."` or `"Internal note saved."`) and verify the new bubble appears in **`Conversation`**.

#### Workflow D: Create, Edit, or Delete a Canned Reply Template
1. Click **`Manage Canned Replies`** in the page header.
2. **To create:** Enter a title, optional category (defaults to `general`), and message body, then click **`Add Template`**.
3. **To edit:** Click the **pencil** icon on any saved template, adjust fields, and click **`Update Template`** (or **`Cancel Edit`** to abort).
4. **To delete:** Click the **trash** icon on a template, then confirm **`Delete`** in the confirmation dialog.
5. Click **`X`**, click outside the modal, or press **`Escape`** to close.

### 4.4 Truthful UI Scope Notes & Troubleshooting Table

- **Scope Notes:**
  - Client-side sorting orders the *currently loaded page* by priority (`urgent` → `high` → `medium` → `low`) and then newest `created_at`.
  - There is no CSV export button on the Support Desk page itself.
  - Attachments with unsafe URL schemes (e.g., `javascript:`) are automatically rendered as plain text instead of clickable links.

| Issue / Symptom | Likely Cause | Resolution |
| :--- | :--- | :--- |
| `Insert canned reply…` dropdown is missing | No canned reply templates have been created yet. | Click **`Manage Canned Replies`** and add at least one template. |
| Pressing `Escape` didn't close the ticket detail pane | The **Manage Canned Replies** modal is open. | Press `Escape` once to close the modal, then a second time to close the detail pane. |
| `Failed to load support tickets.` message | Backend error or session timeout. | Click **`Refresh`** in the top right; if it persists, re-sign in. |

---

## 5. Platform Settings (`/admin/settings`)

### 5.1 Route, Sidebar Path & Access

- **Route:** `/admin/settings`
- **Sidebar / System Path:** **System → Platform Settings** (accessible via the Profile menu or `Ctrl+K` / `Cmd+K` Quick Jump).
- **Access Role:** Platform Administrator (`platform_admin`).
- **Source Files:** `frontend/app/admin/settings/page.tsx` (`524` lines) + `frontend/components/admin/AIProvidersPanel.tsx` (`519` lines).

### 5.2 Complete UI & Options Reference Table

#### Main Tabs

| Tab Label | Internal ID | Purpose |
| :--- | :--- | :--- |
| `Feature Flags & Maintenance` | `flags` (default) | Toggle 8 global feature flags and configure maintenance mode banner. |
| `Quotas & AI Limits` | `quotas` | Set platform-wide daily AI call caps and institution student seat caps. |
| `LLM Providers & API Keys` | `llm` | Manage encrypted database LLM keys, failover priority, tests, and circuit breakers. |

#### Error Safeguard Banner

When `getPlatformConfig()` or `getFeatureFlags()` fails, a red alert banner appears: `"Failed to load platform configuration or feature flags. Changes are disabled until data reloads so live flags are not accidentally overwritten."` with a **`Retry`** button. All toggles show **`Unknown`** and buttons are locked until reload succeeds.

#### Tab 1: `Feature Flags & Maintenance` — Platform Feature Flags (8 Controls)

| Flag Label | Config Key | Confirmation Dialog? | Description |
| :--- | :--- | :--- | :--- |
| `AI Hint System` | `ai_hints_enabled` | **No** (toggles immediately) | Allow AI-powered hints and feedback during lab sessions. |
| `Code Execution` | `code_execution_enabled` | **Yes** (high blast radius) | Toggle whether sandboxed code execution is enabled for learners (requires live runner). |
| `Self Registration` | `allow_self_registration` | **Yes** (high blast radius) | Allow new institutions and direct learners to self-register. |
| `Live Video Classrooms` | `live_video_enabled` | **Yes** (high blast radius) | Enable WebRTC audio/video sessions via LiveKit. |
| `Plagiarism & Integrity Scans` | `plagiarism_checks_enabled` | **Yes** (high blast radius) | Run automated similarity and behavioral integrity checks. |
| `Public Playgrounds` | `public_playgrounds_enabled` | **Yes** (high blast radius) | Allow learners to share read-only playground links. |
| `Credential Certificates` | `certificates_enabled` | **Yes** (high blast radius) | Enable course and study-plan certificate issuance & public verify. |
| `AI Harness Copilot` | `ai_copilot_enabled` | **Yes** (high blast radius) | Enable role-scoped AI Copilot panel across portals. |

#### Tab 1: `Maintenance Mode` Section

| Control | Exact UI Label | Default | Behavior |
| :--- | :--- | :--- | :--- |
| Toggle Switch | `Disabled` / `Maintenance Active` | `false` (`Disabled`) | Toggles local draft state in amber; **not saved until you click `Save Maintenance`**. |
| Banner Message | `Maintenance Banner Message` | Empty | 2-row textarea (`e.g. Scheduled maintenance in progress. We will be back shortly.`). |
| Save Button | `Save Maintenance` | Enabled | Opens confirmation dialog (`Enable Maintenance Mode?` / `Disable Maintenance Mode?`), then saves via `adminService.setMaintenance()`. |

#### Tab 2: `Quotas & AI Limits`

| Group | Exact Field Label | Config Key | Type / Default Fallback | Description |
| :--- | :--- | :--- | :--- | :--- |
| `AI Call Limits` | `Platform Daily AI Call Limit` | `groq_daily_limit` | `number` (`min=0`), fallback `'200'` | Platform-wide daily cap across LLM providers. |
| `AI Call Limits` | `Direct User Daily AI Calls` | `platform_user_daily_ai_calls` | `number` (`min=0`), fallback `'10'` | Daily AI calls per platform-direct learner. |
| `Institution Student Seat Caps` | `Max Students — Free Plan` | `max_students_free` | `number` (`min=0`), fallback `'100'` | Student seat cap for free-tier institutions. |
| `Institution Student Seat Caps` | `Max Students — Pro Plan` | `max_students_pro` | `number` (`min=0`), fallback `'500'` | Student seat cap for pro-tier institutions. |
| `Institution Student Seat Caps` | `Max Students — Enterprise` | `max_students_enterprise` | `number` (`min=0`), fallback `'99999'` | Use `99999` for effectively unlimited seats. |
| Action Button | `Save Quotas` | — | Button | Calls `adminService.updatePlatformConfig(quotas)`. |

#### Tab 3: `LLM Providers & API Keys` (`AIProvidersPanel`)

- **Server Fallback Banner:** `OpenAI (env)` → `Anthropic (env)` → `Gemini (env)` → `Groq (env)` (used when no DB key is configured).
- **Header Button:** **`Add LLM Provider`** (toggles to **`Cancel`** when the form is open).

| Add Form Field | Exact UI Label | Options / Defaults | Notes |
| :--- | :--- | :--- | :--- |
| Provider Type | `Provider Type` | `openai` (`OpenAI`), `anthropic` (`Anthropic (Claude)`), `gemini` (`Google Gemini`), `groq` (`Groq`), `deepseek` (`DeepSeek`), `openrouter` (`OpenRouter`), `openai_compatible` (`Custom OpenAI-Compatible / Ollama`) | Changing type auto-fills default Fast Model, Quality Model, and Base URL. |
| Display Name | `Display Name` | Placeholder: `e.g. OpenAI Production` | Defaults to `{TYPE} Primary` if left blank. |
| API Key | `API Key (Encrypted at Rest)` | Password input (`sk-... / gsk_... / AIza...`) | **Required** (`Save Encrypted Key` disabled if empty). |
| Fast Model | `Fast Model` | Auto-filled by type (e.g., `gpt-4o-mini`, `claude-3-5-haiku-latest`, `gemini-2.0-flash`, `llama-3.1-8b-instant`, `deepseek-chat`, `openai/gpt-4o-mini`, `llama3.1`) | Editable. |
| Quality Model | `Quality / Reasoning Model` | Auto-filled by type (e.g., `gpt-4o`, `claude-3-5-sonnet-latest`, `gemini-2.5-pro`, `llama-3.3-70b-versatile`, `deepseek-reasoner`, `anthropic/claude-3.5-sonnet`, `llama3.1`) | Editable. |
| Priority | `Failover Priority (lower = first)` | `number` (`min=1`, `max=999`), default `10` | Lower priority runs first with automatic circuit-breaker failover. |
| Custom Base URL *(conditional)* | `Custom Base URL` | URL input (default `http://localhost:11434/v1` for `openai_compatible`) | Shown **only** when `Provider Type` = `Custom OpenAI-Compatible / Ollama`. |
| Submit Button | `Save Encrypted Key` | Button | Encrypts and stores key via `POST /admin/ai-providers`. |

| Existing Provider Row Action | Exact UI Label | Behavior |
| :--- | :--- | :--- |
| Test Connection | `Test` | Calls `POST /admin/ai-providers/{id}/test` and toasts latency/model or error. |
| Reset Circuit Breaker *(conditional)* | `Reset` | Shown **only** when `Circuit Open` badge is visible. Calls `POST /admin/ai-providers/{id}/reset-circuit`. |
| Enable / Disable | `Enabled` / `Disabled` | Toggles `is_enabled` via `PATCH /admin/ai-providers/{id}`. |
| Delete Provider | Trash icon (`title="Delete provider"`) | Opens confirmation dialog (`Delete "{name}"?`) and deletes via `DELETE /admin/ai-providers/{id}`. |

### 5.3 Detailed Step-by-Step "How to Use" Workflows

#### Workflow A: Toggle a Platform Feature Flag
1. Open **Platform Settings** (`/admin/settings`) on the **`Feature Flags & Maintenance`** tab.
2. Locate the target flag card and click its **`Enabled`** / **`Disabled`** toggle switch.
3. For any of the 7 high-blast-radius flags, read the confirmation dialog and click **`Enable`** or **`Disable`**.
   - `AI Hint System` toggles immediately without a confirmation dialog.
4. Confirm the success toast (e.g., `"live video enabled."`).

#### Workflow B: Enable or Disable Maintenance Mode
1. On **`Feature Flags & Maintenance`**, scroll to **`Maintenance Mode`**.
2. Click the toggle switch so it reads **`Maintenance Active`** (amber) or **`Disabled`**.
3. Enter or update the **`Maintenance Banner Message`**.
4. Click **`Save Maintenance`**.
5. Confirm inside the dialog (**`Enable Maintenance`** / **`Disable Maintenance`**) and verify the toast.

#### Workflow C: Update Global AI Call Limits & Seat Caps
1. Click the **`Quotas & AI Limits`** tab.
2. Edit any of the 5 numeric inputs (`Platform Daily AI Call Limit`, `Direct User Daily AI Calls`, `Max Students — Free Plan`, `Max Students — Pro Plan`, `Max Students — Enterprise`).
3. Click **`Save Quotas`**. Confirm the toast `"Quota configuration saved."`

#### Workflow D: Add, Test & Manage an Encrypted LLM Provider Key
1. Click the **`LLM Providers & API Keys`** tab.
2. Click **`Add LLM Provider`**.
3. Choose **`Provider Type`** (auto-populates default models; if `Custom OpenAI-Compatible / Ollama`, enter **`Custom Base URL`**).
4. Enter **`Display Name`**, **`API Key (Encrypted at Rest)`**, and adjust **`Failover Priority (lower = first)`** as needed.
5. Click **`Save Encrypted Key`**.
6. On the new provider row, click **`Test`** to verify connectivity and latency.
7. If a provider shows a red **`Circuit Open`** badge after repeated failures, click **`Reset`** once the upstream outage clears.

### 5.4 Truthful UI Scope Notes & Troubleshooting Table

- **Scope Notes:**
  - Feature flag toggles save immediately after click/confirmation, whereas **`Maintenance Mode`** requires clicking **`Save Maintenance`** to persist.
  - Saved API keys are always displayed masked (`api_key_masked`); existing keys cannot be viewed in plaintext or edited inline (delete and re-add to rotate).

| Issue / Symptom | Likely Cause | Resolution |
| :--- | :--- | :--- |
| All toggles show `Unknown` and are disabled | `getPlatformConfig` or `getFeatureFlags` failed to load. | Click **`Retry`** on the red alert banner. Do not proceed until data loads. |
| Provider row shows `Circuit Open` | Upstream LLM provider failed repeatedly and triggered failover protection. | Click **`Test`** to verify recovery, then click **`Reset`** to close the circuit breaker. |
| `Save Encrypted Key` stays disabled | `API Key` field is empty. | Enter a valid API key in `API Key (Encrypted at Rest)`. |

---

## 6. My Profile (`/admin/profile`)

### 6.1 Route, Sidebar Path & Access

- **Route:** `/admin/profile`
- **Sidebar / System Path:** **System → Profile** (accessible via the Profile menu or `Ctrl+K` / `Cmd+K` Quick Jump).
- **Access Role:** Platform Administrator (`platform_admin`).
- **Source Files:** `frontend/app/admin/profile/page.tsx` (`26` lines) + `frontend/components/account/AccountProfileForm.tsx` (`193` lines).

### 6.2 Complete UI & Options Reference Table

#### Card 1: `Personal profile`

| Field / Control | Exact UI Label | Type / Placeholder | Editable? | Behavior |
| :--- | :--- | :--- | :--- | :--- |
| Full Name | `Full name` | Text | Yes | **Required** (cannot be blank; error: `"Name cannot be blank."`). |
| Login Email | `Login email` | Read-only text | **No** | Helper text: `"Primary login email is managed at the system level."` |
| Phone | `Phone` | Text (`Add a phone number`) | Yes | Trimmed on save. |
| Location | `Location` | Text (`City, region`) | Yes | Trimmed on save. |
| Time Zone | `Time zone` | Text (`e.g. Asia/Kolkata`) | Yes | Trimmed on save. |
| Language | `Language` | Text (`e.g. English`) | Yes | Trimmed on save. |
| About Me | `About me` | Textarea (`rows={2}`, `A short introduction`) | Yes | Trimmed on save. |
| Save Button | `Save profile` (busy: `Saving…`) | Submit button | — | Calls `authService.updateProfile()`, updates header auth store, shows inline status `"Profile saved. Your account header is updated."` |

#### Card 2: `Password & security`

| Field / Control | Exact UI Label | Validation | Behavior |
| :--- | :--- | :--- | :--- |
| Current Password | `Current password` | Required (`type="password"`) | Sent to `authService.changePassword()`. |
| New Password | `New password` | Required, `minLength={8}`, must differ from current | Validated client-side before submit. |
| Confirm New Password | `Confirm new password` | Required, `minLength={8}`, must match `New password` | Validated client-side before submit. |
| Submit Button | `Change password` (busy: `Updating…`) | Submit button | Keeps your current session signed in; clears inputs on success. |
| Policy Notice Box | `Multi-Factor & Session Policy` (`JWT Rotation Active`) | Read-only info card | Explains that session revocation and audit logging are enforced and hardware-key / TOTP MFA is managed via SSO policy. |

### 6.3 Detailed Step-by-Step "How to Use" Workflows

#### Workflow A: Update Personal Profile Details
1. Open **Profile** (`/admin/profile`) from the top-right Profile menu or `Ctrl+K`.
2. Edit any of **`Full name`**, **`Phone`**, **`Location`**, **`Time zone`**, **`Language`**, or **`About me`**.
3. Click **`Save profile`**.
4. Confirm the green inline notice: `"Profile saved. Your account header is updated."`

#### Workflow B: Change Your Administrator Password
1. In the **`Password & security`** card, enter your **`Current password`**.
2. Enter your **`New password`** (at least 8 characters, different from your current password).
3. Re-enter it in **`Confirm new password`**.
4. Click **`Change password`**.
5. Confirm the green inline notice: `"Password changed successfully."` (You remain signed in.)

### 6.4 Truthful UI Scope Notes & Troubleshooting Table

- **Scope Notes:**
  - Primary login email cannot be changed from this page.
  - Platform-wide controls (feature flags, quotas, LLM keys) remain under **Platform Settings** (`/admin/settings`), not **My Profile**.
  - Hardware-key / TOTP MFA enrollment is not toggled directly inside this card; it is governed by SSO policy.

| Issue / Symptom | Likely Cause | Resolution |
| :--- | :--- | :--- |
| `"Could not refresh your profile; showing saved account details."` | Background `getMe()` failed; displaying cached auth store values. | Check network connectivity and refresh the page before editing. |
| `"Use at least 8 characters for your new password."` | New password is fewer than 8 characters. | Choose a password with at least 8 characters. |
| `"Choose a password different from your current one."` | New password matches current password. | Enter a different new password. |

---

## 7. Assignments Redirect (`/admin/assignments`)

### 7.1 Route, Sidebar Path & Access

- **Route:** `/admin/assignments`
- **Sidebar Path:** None (legacy route; replaced by **Direct Learners & Content → Content Library** at `/admin/content`).
- **Access Role:** Platform Administrator (`platform_admin`).
- **Source File:** `frontend/app/admin/assignments/page.tsx` (`6` lines).

### 7.2 Complete UI & Options Reference Table

| Element | Behavior |
| :--- | :--- |
| Server-Side Redirect | Calls Next.js `redirect('/admin/content')` immediately. Renders no UI controls, tables, or forms. |

### 7.3 Detailed Step-by-Step "How to Use" Workflows

1. Navigate directly to **Direct Learners & Content → Content Library** (`/admin/content`) to manage courses, exercises, problems, study plans, quests, badges, and contests.
2. Any old bookmark or link pointing to `/admin/assignments` automatically forwards to `/admin/content`.

### 7.4 Truthful UI Scope Notes & Troubleshooting Table

- **Scope Notes:** This route exists purely for backwards compatibility with legacy bookmarks and links.

| Issue / Symptom | Likely Cause | Resolution |
| :--- | :--- | :--- |
| Visiting `/admin/assignments` lands on `/admin/content` | Intentional server-side redirect. | Update bookmarks to `/admin/content`. |

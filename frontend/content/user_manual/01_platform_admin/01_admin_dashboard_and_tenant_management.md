# Platform Admin Manual — Chapter 01: Dashboard, Tenant Management, Academic Redirects, Environments & Content Library

**Audience:** Platform Super Admins  
**Scope:** Complete page-by-page, option-by-option, click-by-click operational reference for the NexLab Platform Admin control plane (`/admin`, `/admin/dashboard`, `/admin/institutions`, `/admin/institutions/[id]`, all 6 `/admin/academic*` routes, `/admin/environments`, and `/admin/content`).  
**Source of Truth:** Directly audited against the production Next.js App Router TSX components under `frontend/app/admin/`.

---

## Table of Contents

1. [Page 1: Admin Root (`/admin`)](#page-1-admin-root-admin)
2. [Page 2: Platform Control Center (`/admin/dashboard`)](#page-2-platform-control-center-admindashboard)
3. [Page 3: Institutions Directory (`/admin/institutions`)](#page-3-institutions-directory-admininstitutions)
4. [Page 4: Institution Detail Console (`/admin/institutions/[id]`)](#page-4-institution-detail-console-admininstitutionsid)
5. [Page 5: Academic Structure Redirects (`/admin/academic` and 5 Sub-Routes)](#page-5-academic-structure-redirects-adminacademic-and-5-sub-routes)
6. [Page 6: Environment Profiles (`/admin/environments`)](#page-6-environment-profiles-adminenvironments)
7. [Page 7: Content Library (`/admin/content`)](#page-7-content-library-admincontent)

---

## Page 1: Admin Root (`/admin`)

### 1. Route, Sidebar Path & Access

| Attribute | Value |
|---|---|
| **URL Route** | `/admin` |
| **Source File** | `frontend/app/admin/page.tsx` |
| **Sidebar Path** | None (entry redirect only; sidebar highlights **Dashboard** after redirect) |
| **Access Role** | Platform Super Admin (server-side redirect executes immediately before rendering any shell UI) |
| **Behavior** | Executes Next.js server-side `redirect('/admin/dashboard')` |

### 2. Complete UI & Options Reference Table

| Element Type | Exact Label / Identifier | Default / Options | Validation / Guard | Behavior |
|---|---|---|---|---|
| **Server Redirect** | `redirect('/admin/dashboard')` | Target: `/admin/dashboard` | None on this file (auth guard runs on `/admin/dashboard` shell) | Immediately redirects HTTP requests from `/admin` to `/admin/dashboard` with no intermediate UI rendered. |

### 3. Detailed Step-by-Step "How to Use" Workflows

#### Workflow 1.1: Entering the Platform Admin Console
1. Navigate to `https://<your-nexlab-domain>/admin` in your browser.
2. You are automatically redirected server-side to `/admin/dashboard` (**Platform Control Center**).
3. Bookmark `/admin/dashboard` directly if you want to skip the extra redirect hop.

### 4. Edge Cases, Guards & Troubleshooting Table

| Symptom / Case | Cause | Resolution |
|---|---|---|
| Redirect loops between `/admin` and login | Session expired or account does not hold the Platform Super Admin role | Sign in with a Platform Super Admin account and retry `/admin/dashboard`. |
| Expected an overview page at `/admin` | `/admin` intentionally contains only a server redirect to `/admin/dashboard` | Use `/admin/dashboard` as the canonical landing route. |

---

## Page 2: Platform Control Center (`/admin/dashboard`)

### 1. Route, Sidebar Path & Access

| Attribute | Value |
|---|---|
| **URL Route** | `/admin/dashboard` |
| **Source File** | `frontend/app/admin/dashboard/page.tsx` |
| **Shell & Active Nav** | `AdminShell activePage="Dashboard"` |
| **Page Title (H1)** | `Platform Control Center` |
| **Subtitle** | `Real-time overview of institutions, direct learners, revenue, AI spend, and governance queues.` |
| **Sidebar Path** | **Admin → Dashboard** |
| **Access Role** | Platform Super Admin |

### 2. Complete UI & Options Reference Table

#### Header Controls & Error Banner

| Element Type | Exact Label | Default / State | Behavior |
|---|---|---|---|
| **Button** | `Refresh` (`Refreshing…` while fetching) | Enabled; disabled while refetching | Triggers a parallel refetch of 7 live queries: dashboard metrics, health status, unit economics, support queue, individual plan requests, pending institutions, and AI usage. |
| **Button (Primary Link)** | `Register Institution` | Always visible | Navigates to `/admin/institutions` where you can open the **Register New Institution** modal. |
| **Error Banner** | `Unable to load live platform dashboard metrics. Please try again.` | Shown only when the dashboard query fails | Displays inline error notice with a `Retry` button that re-executes failed data fetches. |

#### KPI Cards (6 Clickable Tiles)

| Card Title | Primary Metric Displayed | Secondary Meta Line | Destination Route on Click |
|---|---|---|---|
| `Active Institutions` | `<active> / <total>` | `<N> inactive tenant(s)` | `/admin/institutions` |
| `Direct Individual Users` | `platform_user ?? individual` count | `<N> total users platform-wide` | `/admin/users?role=individual` |
| `Total Run Rate (Est. MRR · INR)` | `mrr_inr ?? assigned_plan_mrr_inr` (INR) | Breakdown: paid institutional + individual · invoiced (30d) | `/admin/billing` |
| `30d AI Spend & Calls (USD)` | `ai_cost_usd_window` (USD) | `<N> calls in last 30 days` | `/admin/analytics?tab=ai` |
| `Open Support Tickets` | `open + in_progress` count | `<N> urgent requiring attention` | `/admin/support` |
| `Pending Approvals` | Total pending items across all 5 governance queues | Queue summary | `/admin/approvals` |

#### Live Platform Health Strip

Every health tile is clickable and navigates to `/admin/monitoring`.

| Health Tile | Sub-Label | Status Tone Mapping |
|---|---|---|
| `Database` | `Primary store` | `ok`: `ok`, `healthy`, `online`, `connected`, `up`, `configured` |
| `Redis Cache` | `Queue & cache` | `neutral`: `unconfigured`, `not configured`, `disabled`, `unknown` |
| `Execution Engine` | `Code runner` | `warn`: `degraded`, `warning`, `fallback`, `paused`, `pending` |
| `AI Gateway` | `4-provider failover` | `down`: any other status string |
| `LiveKit RTC` | `Audio/video rooms` | Same tone mapping as above |
| `Active Sessions` | `<N> live`, `<N> scheduled today` | Live concurrency & daily schedule indicator |

#### Unified Action Queue

Section header includes link button **`Open Approvals`** → `/admin/approvals`.

| Queue Row Label | Destination Route on Click |
|---|---|
| `User Role & Transfer Requests` | `/admin/approvals?tab=users` |
| `Institution Plan Requests` | `/admin/billing?tab=requests` |
| `Individual Plan Requests` | `/admin/billing?tab=individual-requests` |
| `Environment Profile Approvals` | `/admin/environments?status=pending` |
| `Pending Institution Onboarding` | `/admin/institutions?onboarding_status=pending` |

#### Recent Institutions Panel

| Element Type | Exact Label / Options | Default | Behavior |
|---|---|---|---|
| **Filter Pill** | `All` | **Selected by default** | Shows all recent institutions regardless of active/inactive status. |
| **Filter Pill** | `Active` | Unselected | Filters the recent institutions list to active tenants only. |
| **Filter Pill** | `Inactive` | Unselected | Filters the recent institutions list to inactive/suspended tenants only. |
| **Table Row** | Institution row | Dynamic | Clicking any institution row navigates to `/admin/institutions/${inst.id}`. |
| **Footer Link** | `View all institutions` | Always visible | Navigates to `/admin/institutions`. |

#### Quick Actions Grid (6 Tiles)

| Tile Label | Destination Route |
|---|---|
| `Platform Analytics` | `/admin/analytics` |
| `Billing & Plans` | `/admin/billing` |
| `Certificates` | `/admin/certificates` |
| `System Monitoring` | `/admin/monitoring` |
| `Support Desk` | `/admin/support` |
| `Platform Settings` | `/admin/settings` |

### 3. Detailed Step-by-Step "How to Use" Workflows

#### Workflow 2.1: Daily Platform Health & Revenue Check
1. Open `/admin/dashboard`.
2. Inspect the **Live Platform Health** strip first. Confirm **Database**, **Redis Cache**, **Execution Engine**, **AI Gateway**, and **LiveKit RTC** show `ok` tone (green). If any tile shows `warn` or `down`, click it to jump straight to `/admin/monitoring`.
3. Check the 6 KPI cards for anomalies:
   - Unexpected drop in **Active Institutions** → click to inspect `/admin/institutions`.
   - Spike in **30d AI Spend & Calls (USD)** → click to inspect `/admin/analytics?tab=ai`.
   - Urgent **Open Support Tickets** → click to triage `/admin/support`.
4. Click **Refresh** in the top-right header to pull fresh data across all 7 backend queries. The button label changes to **Refreshing…** until complete.

#### Workflow 2.2: Clearing the Unified Action Queue
1. Review each of the 5 rows in **Unified Action Queue** (or check the **Pending Approvals** KPI tile).
2. Click any row with a non-zero count to jump directly into the filtered target queue:
   - Role changes/transfers → `/admin/approvals?tab=users`
   - Institutional plan changes → `/admin/billing?tab=requests`
   - Individual learner plan upgrades → `/admin/billing?tab=individual-requests`
   - Custom runtime image requests → `/admin/environments?status=pending`
   - Tenants awaiting onboarding sign-off → `/admin/institutions?onboarding_status=pending`
3. After resolving items, return to `/admin/dashboard` and click **Refresh** to confirm counts drop to `0`.

#### Workflow 2.3: Triaging Recent Institutions
1. Scroll to **Recent Institutions**.
2. Click the **Inactive** filter pill to see recently suspended or deactivated tenants, or **Active** for live ones.
3. Click any row to open `/admin/institutions/[id]`.
4. Click **View all institutions** to open the full searchable directory.

### 4. Edge Cases, Guards & Troubleshooting Table

| Symptom / Case | Cause | Resolution |
|---|---|---|
| Banner reads `Unable to load live platform dashboard metrics. Please try again.` | Primary dashboard API call failed or timed out | Click **Retry** on the banner or **Refresh** in the header. If persistent, check **System Monitoring** (`/admin/monitoring`). |
| `LiveKit RTC` or another service shows neutral tone | Service status returned `unconfigured`, `not configured`, `disabled`, or `unknown` | Expected when that integration is intentionally disabled; otherwise verify service credentials in infrastructure configuration. |
| MRR card shows assigned plan MRR instead of live MRR | Fallback logic displays `mrr_inr ?? assigned_plan_mrr_inr` | Check **Billing & Plans** (`/admin/billing`) for verified invoice reconciliation vs. plan-tier estimates. |
| `Pending Approvals` total differs from one individual queue | The KPI aggregates across all 5 governance queues (`users`, `inst plan`, `indiv plan`, `environments`, `onboarding`) | Expand and clear each of the 5 links inside **Unified Action Queue**. |

---

## Page 3: Institutions Directory (`/admin/institutions`)

### 1. Route, Sidebar Path & Access

| Attribute | Value |
|---|---|
| **URL Route** | `/admin/institutions` |
| **Source Files** | `frontend/app/admin/institutions/page.tsx` (wrapper), `frontend/app/admin/institutions/InstitutionsClient.tsx` (full UI) |
| **Shell & Active Nav** | `AdminShell activePage="Institutions"` |
| **Page Title (H1)** | `Institutions` |
| **Subtitle** | `Manage all registered institutions, plans, onboarding, and access status` |
| **Sidebar Path** | **Admin → Institutions** |
| **Access Role** | Platform Super Admin |

### 2. Complete UI & Options Reference Table

#### Header Buttons

| Element Type | Exact Label | Behavior |
|---|---|---|
| **Button** | `Export CSV` | Downloads a CSV file named `nexlab-institutions-YYYY-MM-DD.csv` containing columns: `Name, Code, Plan, Type, Contact Email, Domain, Status, Onboarding`. |
| **Button** | `Refresh` | Refetches the institutions list and KPI counters. |
| **Button (Primary)** | `Register Institution` | Opens the **Register New Institution** modal (`CreateModal`). |

#### KPI Strip (8 Clickable Filter Tiles)

Clicking any KPI tile applies the corresponding filter directly to the table and URL query parameters:

| KPI Tile Label | Filter Applied |
|---|---|
| `Total` | Clears status/plan filters to show all institutions |
| `Active` | `status=active` |
| `Inactive` | `status=inactive` |
| `Free` | `plan=free` |
| `Starter` | `plan=starter` |
| `Standard` | `plan=standard` |
| `Pro` | `plan=pro` |
| `Enterprise` | `plan=enterprise` |

#### Toolbar Filters (Synced to URL Query Params)

All filters sync automatically to URL parameters (`q`, `plan`, `status`, `onboarding_status`, `type`). Text search is debounced by **300ms**.

| Element Type | Exact Placeholder / Label | All Option Values | Default |
|---|---|---|---|
| **Search Box** | `Search by name, code, domain or email…` | Free text (`q`) | Empty |
| **Select Dropdown (`plan`)** | `All Plans` | `All Plans` (`""`), `Free` (`free`), `Starter` (`starter`), `Standard` (`standard`), `Pro` (`pro`), `Enterprise` (`enterprise`) | `All Plans` |
| **Select Dropdown (`status`)** | `All Statuses` | `All Statuses` (`""`), `Active` (`active`), `Inactive` (`inactive`) | `All Statuses` |
| **Select Dropdown (`onboarding_status`)** | `All Onboarding` | `All Onboarding` (`""`), `Complete` (`active`), `Pending` (`pending`), `Suspended` (`suspended`) | `All Onboarding` |
| **Select Dropdown (`type`)** | `All Types` *(rendered only when `institutionTypes.length > 0`)* | `All Types` (`""`) + dynamically sorted `institution_type` values from loaded institutions | `All Types` |
| **Button** | `Clear` *(visible only when any filter is active)* | Resets all search/dropdown filters and URL query parameters | Hidden when unfiltered |

#### Bulk Actions Bar (Appears When `selectedIds.size > 0`)

| Element Type | Exact Label | Behavior |
|---|---|---|
| **Button** | `Bulk Activate` | Activates all checked institutions. |
| **Button** | `Bulk Suspend` | Opens **SuspendReasonModal** to collect a mandatory reason before suspending all checked institutions. |
| **Button** | `Clear selection` | Unchecks all selected rows. |

#### Data Table (10 Rows per Page via `TablePagination`)

| Column | Content / Format | Behavior |
|---|---|---|
| Checkbox | Row selection checkbox + select-all header checkbox | Enables the **Bulk Actions Bar**. |
| `Institution` | Institution name (and subtitle metadata if present) | Clicking opens `/admin/institutions/[id]`. |
| `Code` | Short uppercase institution code | Monospace identifier. |
| `Plan` | Plan badge (`Free`, `Starter`, `Standard`, `Pro`, `Enterprise`) | Visual tier indicator. |
| `Admin Email` | Primary institution contact email | Display only. |
| `Status` | `Active` / `Inactive` badge | Tenant login access status. |
| `Onboarding` | `Complete` / `Pending` / `Suspended` badge | Reflects `onboarding_status`. |
| `Checklist` | `<N>/3` completion count | Tracks `has_users`, `has_experiments`, and `has_environment`. |
| `⋮` Action Menu | Row overflow button | Options: **`Open Profile`** (`/admin/institutions/[id]`), **`Quick Edit AI Limit`** (opens `DetailsModal`), **`Suspend…`** (if active; opens `SuspendReasonModal`) or **`Activate`** (if inactive). |

#### Modals

**1. `Register New Institution` (`CreateModal`)**

| Field Label | Input Type | Default | Validation / Constraint |
|---|---|---|---|
| `Institution Name *` | Text input | Empty | Required |
| `Institution Code *` | Text input | Empty | Required; `maxLength={20}`; **auto-uppercased** on input |
| `Plan *` | Select dropdown | `free` | Options: `Free (100 students, 50 AI/day)`, `Starter (250 students, 100 AI/day)`, `Standard (350 students, 150 AI/day)`, `Pro (500 students, 200 AI/day)`, `Enterprise (Custom / Unlimited)` |
| `Admin Contact Email *` | Email input | Empty | Required |
| `Email Domain` | Text input | Empty | Optional |
| `Admin Name` | Text input | Empty | Optional |
| `Address` | Text / textarea | Empty | Optional |

**2. `Institution Created` (`CredentialsModal`)**

Displayed immediately after successfully submitting `Register New Institution`:
- Shows **`Login Email`**, **`Temp Password`** (monospace + **Copy** button), and **`Plan`**.
- Displays security notice: `Admin must change their password on first login. Store these credentials securely.`
- Dismiss button: **`Done`**.

**3. `Quick Edit AI Limit` (`DetailsModal`)**

| Field / Display | Type | Validation / Behavior |
|---|---|---|
| `Contact` | Read-only display | Shows institution admin contact email. |
| `Seats` | Read-only display | Shows `<used> / <limit>` seat utilization. |
| `Daily AI request override` (`groq-limit`) | Number input | Non-negative integer to override daily AI calls, or leave blank to use the plan default. Setting **`0`** disables AI requests entirely for the tenant. |

**4. `SuspendReasonModal` (Single & Bulk)**

| Field / Button | Type | Validation / Behavior |
|---|---|---|
| `Suspension reason (required) *` | Textarea (`rows=3`, `maxLength=500`) | Required; **minimum 5 characters** validation before submission is allowed. |
| `Cancel` | Button | Closes modal without changing status. |
| `Confirm Suspend` | Button (Danger) | Submits suspension for the single institution or all selected institutions. |

### 3. Detailed Step-by-Step "How to Use" Workflows

#### Workflow 3.1: Registering a New Institution
1. Navigate to **Admin → Institutions** (`/admin/institutions`).
2. Click **`Register Institution`** in the top-right header.
3. Fill in **`Institution Name *`**.
4. Enter **`Institution Code *`** (up to 20 characters; automatically converted to uppercase).
5. Select the tier in **`Plan *`** (`Free`, `Starter`, `Standard`, `Pro`, or `Enterprise`).
6. Enter **`Admin Contact Email *`**.
7. Optionally fill **`Email Domain`**, **`Admin Name`**, and **`Address`**.
8. Submit the form.
9. In the **`Institution Created`** modal, click **Copy** next to **`Temp Password`** and store/share the **`Login Email`** and **`Temp Password`** securely with the institution admin. Note that the admin **must change their password on first login**.
10. Click **`Done`** to close the credentials modal.

#### Workflow 3.2: Filtering, Searching & Exporting CSV
1. Click any KPI tile (e.g., **`Pro`** or **`Inactive`**) OR use the toolbar search (`Search by name, code, domain or email…`) and dropdowns (**`All Plans`**, **`All Statuses`**, **`All Onboarding`**, **`All Types`** if shown).
2. Wait 300ms after typing for the debounced URL-synced query to refresh the table.
3. Click **`Export CSV`** to download `nexlab-institutions-YYYY-MM-DD.csv`.
4. Click **`Clear`** to reset all active filters.

#### Workflow 3.3: Quick-Editing a Tenant's Daily AI Limit
1. Find the institution in the table and click its **`⋮`** overflow menu.
2. Select **`Quick Edit AI Limit`**.
3. Review **`Contact`** and **`Seats`** (`used / limit`).
4. In **`Daily AI request override`**, enter a non-negative integer (e.g., `500`), enter **`0`** to disable AI entirely, or clear the field to revert to the plan default.
5. Save the change.

#### Workflow 3.4: Suspending or Activating Institutions (Single & Bulk)
- **Single Suspend:** Click **`⋮` → `Suspend…`** → enter **`Suspension reason (required) *`** (at least 5 characters, max 500) → click **`Confirm Suspend`**.
- **Single Activate:** On an inactive tenant row, click **`⋮` → `Activate`**.
- **Bulk Suspend:** Check multiple row checkboxes → in the Bulk Actions Bar click **`Bulk Suspend`** → enter a reason (min 5 characters) → click **`Confirm Suspend`**.
- **Bulk Activate:** Check multiple row checkboxes → click **`Bulk Activate`**.

### 4. Edge Cases, Guards & Troubleshooting Table

| Symptom / Case | Cause | Resolution |
|---|---|---|
| `Confirm Suspend` is blocked or fails validation | **`Suspension reason (required) *`** is shorter than **5 characters** | Enter a clear reason of 5–500 characters. |
| `Type` dropdown is missing from toolbar | `institutionTypes.length === 0` (no institutions have `institution_type` populated) | Expected behavior; dropdown renders dynamically only when at least one type exists. |
| Forgot the generated temporary password after closing `Institution Created` | Temporary passwords are shown once at creation time | Open the institution profile (`/admin/institutions/[id]`) → **`Danger`** tab → **`Reset institution admin password`**. |
| Setting AI override to `0` stops AI responses for all users in that tenant | `0` explicitly disables AI (blank = plan default) | Clear the **`Daily AI request override`** field to restore the plan default, or enter a positive integer. |
| Filtered URL shows `0` results after following a dashboard link | URL params (`onboarding_status=pending`, etc.) persisted | Click **`Clear`** in the toolbar to view all institutions. |

---

## Page 4: Institution Detail Console (`/admin/institutions/[id]`)

### 1. Route, Sidebar Path & Access

| Attribute | Value |
|---|---|
| **URL Route** | `/admin/institutions/[id]` |
| **Source File** | `frontend/app/admin/institutions/[id]/page.tsx` |
| **Shell & Active Nav** | `AdminShell activePage="Institutions"` |
| **Header Card Metadata** | Institution name, `<plan> plan` badge, `Active` / `Suspended` badge, `Trial until <date>` (shown only when `subscription_status === 'trialing'`), `Code`, `Joined <date>` |
| **Sidebar Path** | **Admin → Institutions → [Institution Name]** |
| **Access Role** | Platform Super Admin |

### 2. Complete UI & Options Reference Table

#### Top Action Bar

| Element Type | Exact Label | Default / Options | Behavior |
|---|---|---|---|
| **Back Link** | `All institutions` | — | Navigates back to `/admin/institutions`. |
| **Link Button** | `Support Tickets` | — | Navigates to `/admin/support?institution_id=<id>`. |
| **Button** | `Extend Trial` | Opens modal: **`Days to extend`** (`min=1`, `max=365`, default **`14`**), **`Reason (optional)`** (`maxLength=500`) | Extends the institution's trial period by the specified number of days. |
| **Button** | `Refresh` | — | Refetches all institution detail queries. |

#### Tab 1: `Overview`

6 read-only KPI cards: **`Total Users`**, **`Lab Sessions`**, **`Active Users (30d)`**, **`Executions (30d)`**, **`Course Solves`**, **`AI Calls (30d)`**.

#### Tab 2: `Profile`

| Field Label | Input Type | Validation / Max Length | Behavior |
|---|---|---|---|
| `Institution name` | Text input | Max `200` chars | Updates display name |
| `Contact email` | Email input | Valid email | Primary admin contact |
| `Allowed email domain` | Text input | Domain format | Restricts/matches tenant email domain |
| `Phone` | Text input | Max `50` chars | Contact phone |
| `Website` | Text input | Max `500` chars | Institution URL |
| `Address` | Textarea | Max `1000` chars | Physical address |
| `Save profile` | Submit button | — | Persists profile updates |

#### Tab 3: `Users`

| Element Type | Exact Label / Placeholder | Options / Behavior |
|---|---|---|
| **Search Box** | `Search members by name or email…` | 300ms debounced search within this tenant |
| **Role Select** | `All roles` | `All roles`, `student`, `instructor`, `institution_admin` |
| **Table (15/page)** | Columns: `Member`, `Role`, `Status`, `Last active` | Clicking any row navigates to `/admin/users/${u.id}` |

#### Tab 4: `Usage`

4 30-day trend bar charts (read-only): **`Lab sessions (30d)`**, **`Code executions (30d)`**, **`AI calls (30d)`**, **`Practice solves (30d)`**.

#### Tab 5: `Billing`

**Section A — `Plan and billing details`:**

| Field Label | Type | Options / Validation |
|---|---|---|
| `Plan` | Select dropdown | `Free (100 seats)`, `Starter (250 seats)`, `Pro (500 seats)`, `Enterprise (Custom / Uncapped)` |
| `Billing cycle` | Select dropdown | `Monthly`, `Yearly` |
| `Billing email` | Email input | Billing contact email |
| `Auto-renewal` | Checkbox | Boolean toggle |
| `Billing notes` | Textarea | Max `4000` chars |
| Seat readout | Read-only | Shows current seat usage vs. plan seats |
| `Save billing details` | Button | Saves plan & billing configuration |

**Section B — `Quick daily AI call override`:**

| Field Label | Type | Options / Validation |
|---|---|---|
| `Requests per day` | Number input | Integer `0`–`1,000,000`, or blank for plan default (`0` disables AI) |
| `Save AI limit` | Button | Saves daily AI request override |

**Section C — `Invoices & billing ledger`:**

| Field Label | Type | Default / Options | Validation |
|---|---|---|---|
| `Amount (₹)` | Number input | Default **`4999`** | `min=1` |
| `Cycle` | Select dropdown | `Monthly` / `Yearly` | — |
| `Status` | Select dropdown | `Pending` / `Paid` | — |
| `Payment method` | Text input | Default **`Bank Transfer / NEFT`** | — |
| `Notes (optional)` | Text input | Empty | — |
| `Issue invoice` | Button | — | Creates ledger invoice record |
| Row action `Mark paid` | Button | Shown only when invoice status is `pending` | Marks invoice as paid |
| Row action `Void` | Button | Shown only when invoice status is not `void` | Voids the invoice |

#### Tab 6: `AI Policy`

| Field Label | Type | Validation / Behavior |
|---|---|---|
| `Monthly Token Quota` | Number input | `min=0`; blank = plan default |
| `Daily Token Quota` | Number input | `min=0`; blank = plan default |
| `Per-Student Daily Quota` | Number input | `min=0`; blank = plan default |
| `AI Enabled Globally` | Checkbox | Master switch for tenant AI |
| `Enabled for Students` | Checkbox | Student access toggle |
| `Enabled for Instructors` | Checkbox | Instructor access toggle |
| `Hard Stop at Quota Limit` | Checkbox | Blocks requests once quota is reached when checked |
| `Feature Toggles` | Dynamic checkboxes | Per-feature AI toggles returned by backend |
| `Save AI Policy` | Button | Persists all AI policy settings |

#### Tab 7: `Limits & Campuses`

| Field Label | Type | Validation / Default |
|---|---|---|
| `Students Limit Override` | Number input | Blank = plan default |
| `Instructors Limit Override` | Number input | Blank = plan default |
| `Subjects Limit Override` | Number input | Blank = plan default |
| `CPU Cores / Run` | Number input | `min=0.1`, `step=0.1` |
| `RAM (MB) / Run` | Number input | `min=64`, `step=64` |
| `Storage (GB)` | Number input | `min=0`, `step=0.5` |
| `Max Concurrent Runs` | Number input | `min=1` |
| `Daily Exec Runs` | Number input | `min=1` |
| `Exec Timeout (sec)` | Number input | `min=1` |
| `Parent Institution (optional)` | Select dropdown | `None (Standalone / Top-level)` + all other institutions |
| `Save Limits & Hierarchy` | Button | Persists resource overrides and campus parent link |
| `Child Campuses (N)` | Clickable list | Shows linked child campuses; clicking opens that child's detail page |

#### Tab 8: `Onboarding`

| Element | Behavior |
|---|---|
| Checklist rows | Displays each onboarding step with **`Done`** or **`Pending`** status badge |
| `Mark onboarding complete` | Enabled only when `onboarding.complete` is true; marks tenant onboarding active |
| `Reset onboarding to pending` | Shown when `status === 'active'`; reverts onboarding status back to pending |

#### Tab 9: `Danger`

| Action Button | Dialog Type | Behavior |
|---|---|---|
| `Suspend institution (blocks all logins)` | `promptDialog` (required reason) | Shown when active; immediately blocks all tenant logins |
| `Activate institution` | Direct confirmation | Shown when suspended/inactive; restores tenant logins |
| `Reset institution admin password` | `confirmDialog` → **`Temporary password issued`** modal | Generates a one-time temporary password with a **Copy** button |

### 3. Detailed Step-by-Step "How to Use" Workflows

#### Workflow 4.1: Extending a Trial Period
1. Open `/admin/institutions/[id]`.
2. Click **`Extend Trial`** in the top action bar.
3. Set **`Days to extend`** (`1`–`365`, default `14`).
4. Optionally add **`Reason (optional)`** (up to 500 characters).
5. Confirm to apply the trial extension; check the header badge **`Trial until <date>`**.

#### Workflow 4.2: Changing Plan, Billing Details & Issuing an Invoice
1. Click the **`Billing`** tab.
2. Under **`Plan and billing details`**, select **`Plan`**, **`Billing cycle`** (`Monthly`/`Yearly`), update **`Billing email`**, toggle **`Auto-renewal`**, and optionally add **`Billing notes`**.
3. Click **`Save billing details`**.
4. To issue a manual invoice, go to **`Invoices & billing ledger`**, enter **`Amount (₹)`**, pick **`Cycle`** and **`Status`**, verify **`Payment method`**, add optional **`Notes (optional)`**, and click **`Issue invoice`**.
5. For pending invoices, click **`Mark paid`** when funds settle, or **`Void`** to cancel an erroneous invoice.

#### Workflow 4.3: Configuring AI Policy & Quota Guardrails
1. Click the **`AI Policy`** tab.
2. Set **`Monthly Token Quota`**, **`Daily Token Quota`**, and **`Per-Student Daily Quota`** (leave blank to use plan defaults).
3. Configure **`AI Enabled Globally`**, **`Enabled for Students`**, **`Enabled for Instructors`**, and **`Hard Stop at Quota Limit`**.
4. Toggle any dynamic **`Feature Toggles`** as needed.
5. Click **`Save AI Policy`**.

#### Workflow 4.4: Setting Resource Overrides & Linking Multi-Campus Hierarchy
1. Click the **`Limits & Campuses`** tab.
2. Enter overrides for students, instructors, subjects, CPU cores/run, RAM (MB)/run, storage (GB), max concurrent runs, daily exec runs, and exec timeout (sec).
3. To make this institution a branch campus, select its parent from **`Parent Institution (optional)`** (or leave as **`None (Standalone / Top-level)`**).
4. Click **`Save Limits & Hierarchy`**. Verify linked branches under **`Child Campuses (N)`**.

#### Workflow 4.5: Completing Onboarding or Handling Danger Actions
1. **Onboarding:** Open the **`Onboarding`** tab → verify all checklist rows show **`Done`** → click **`Mark onboarding complete`**.
2. **Suspend/Activate:** Open the **`Danger`** tab → click **`Suspend institution (blocks all logins)`** and supply the required reason in the prompt dialog (or click **`Activate institution`** to restore).
3. **Reset Admin Password:** Open the **`Danger`** tab → click **`Reset institution admin password`** → confirm in the dialog → copy the password from the **`Temporary password issued`** modal.

### 4. Edge Cases, Guards & Troubleshooting Table

| Symptom / Case | Cause | Resolution |
|---|---|---|
| `Mark onboarding complete` button is disabled | Not all required onboarding checklist items report `Done` (`onboarding.complete` is false) | Complete the remaining pending items listed above the button first. |
| `Trial until <date>` badge does not appear in header | Institution `subscription_status` is not `'trialing'` | Expected for active paid or free plans; use **`Extend Trial`** only when putting/keeping a tenant on trial. |
| `Standard` tier missing in `Billing` tab dropdown | The detail page Billing `<select>` exposes `Free`, `Starter`, `Pro`, and `Enterprise` (while the directory Create modal also includes `Standard`) | Check the institution's current plan badge or assign `Starter`/`Pro`/`Enterprise` from the Billing tab. |
| `Void` button not visible on an invoice | Invoice is already marked `void` | Voided invoices are terminal; issue a new invoice if needed. |
| `Users` tab shows empty results | Search query or role filter excludes matching users | Clear **`Search members by name or email…`** and reset dropdown to **`All roles`**. |

---

## Page 5: Academic Structure Redirects (`/admin/academic` and 5 Sub-Routes)

### 1. Route, Sidebar Path & Access

Academic structures (academic years, batches, departments, sections, and subjects) are **institution-scoped** and managed inside each Institution Admin's portal rather than by Platform Super Admins. All 6 routes under `/admin/academic` redirect to `/admin/content`.

| Route | Source File | Redirect Mechanism | Final Destination |
|---|---|---|---|
| `/admin/academic` | `frontend/app/admin/academic/page.tsx` | Server-side `redirect('/admin/content')` | `/admin/content` |
| `/admin/academic/academic-years` | `frontend/app/admin/academic/academic-years/page.tsx` | Client-side `router.replace('/admin/academic')` → server redirect | `/admin/content` |
| `/admin/academic/batches` | `frontend/app/admin/academic/batches/page.tsx` | Client-side `router.replace('/admin/academic')` → server redirect | `/admin/content` |
| `/admin/academic/departments` | `frontend/app/admin/academic/departments/page.tsx` | Client-side `router.replace('/admin/academic')` → server redirect | `/admin/content` |
| `/admin/academic/sections` | `frontend/app/admin/academic/sections/page.tsx` | Client-side `router.replace('/admin/academic')` → server redirect | `/admin/content` |
| `/admin/academic/subjects` | `frontend/app/admin/academic/subjects/page.tsx` | Client-side `router.replace('/admin/academic')` → server redirect | `/admin/content` |

### 2. Complete UI & Options Reference Table

| Element | Behavior |
|---|---|
| No interactive UI controls | None of these 6 routes render tables, forms, filters, or modals. They exist purely as legacy/bookmark redirect shims routing Platform Super Admins to **`Content Library`** (`/admin/content`). |

### 3. Detailed Step-by-Step "How to Use" Workflows

#### Workflow 5.1: Managing Platform Content vs. Institution Academic Hierarchy
1. If you land on `/admin/academic` or any of its 5 sub-routes, you will be redirected automatically to `/admin/content`.
2. To manage global courses, study plans, practice problems, daily challenges, quests, badges, or contests, remain on **`Content Library`** (`/admin/content`).
3. To manage institution-specific academic years, batches, departments, sections, or subjects, instruct the relevant **Institution Admin** to configure them in their Institution Admin portal.

### 4. Edge Cases, Guards & Troubleshooting Table

| Symptom / Case | Cause | Resolution |
|---|---|---|
| Visiting `/admin/academic/batches` briefly flashes before landing on `/admin/content` | Sub-routes use client-side `router.replace('/admin/academic')`, which then triggers the server-side redirect to `/admin/content` | Normal two-hop redirect; navigate directly to `/admin/content`. |
| Cannot find Academic Years / Departments CRUD as Platform Super Admin | Intentionally removed from platform-admin scope; academic structure is tenant-owned | Manage inside the respective Institution Admin workspace. |

---

## Page 6: Environment Profiles (`/admin/environments`)

### 1. Route, Sidebar Path & Access

| Attribute | Value |
|---|---|
| **URL Route** | `/admin/environments` |
| **Source File** | `frontend/app/admin/environments/page.tsx` |
| **Shell & Active Nav** | `AdminShell activePage="Environment Profiles"` |
| **Page Title (H1)** | `Environment Profiles` |
| **Sidebar Path** | **Admin → Environment Profiles** |
| **Access Role** | Platform Super Admin |

### 2. Complete UI & Options Reference Table

#### Header & Primary Tabs

| Element Type | Exact Label | Behavior |
|---|---|---|
| **Button** | `Refresh` | Refetches default runtime profiles and custom requests. |
| **Tab 1** | `Default Runtimes` (with count badge) | Displays built-in sandbox runtime cards with resource limit editing. |
| **Tab 2** | `Custom Requests` (with pending count badge) | Displays institution-submitted custom Docker environment requests for governance review. |

#### Tab 1: `Default Runtimes` — Card Grid & Edit Modal

Each runtime card displays: `display_name`, `name`, `docker_image`, `build_status`, 5 resource badges (**`CPU`**, **`RAM`**, **`Disk`**, **`Timeout`**, **`PIDs`**), and button **`Edit Resource Limits`**.

**Modal: `Edit Resource Limits`:**

| Field Label | Input Type | Validation / Step | Behavior |
|---|---|---|---|
| `CPU Cores Limit` | Number input | `step=0.1`, `min=0.1`; validated `> 0` | Max CPU cores per sandbox run |
| `Memory Limit (MB)` | Number input | `step=64`, `min=64`; validated `> 0` | Max RAM in megabytes |
| `Disk Limit (MB)` | Number input | `step=64`, `min=64` | Max scratch disk in megabytes |
| `Run Timeout (sec)` | Number input | `min=1` | Max code execution wall time |
| `Compile Timeout (sec)` | Number input | `min=1` | Max compilation step wall time |
| `PIDs Limit` | Number input | `min=8` | Max OS process/thread count inside container |
| `Cancel` | Button | — | Closes modal without saving |
| `Save Limits` | Button (Primary) | Disabled while invalid/saving | Persists updated runtime limits |

#### Tab 2: `Custom Requests` — Banner, Filters & Review Cards

- **Governance-Only Warning Banner (Amber):**  
  `Approval is governance-only. This workspace does not include an automated image builder, and approved custom Docker images are not launched by the execution service automatically.`
- **Status Filter Pills:** `Pending (N)`, `Approved (N)`, `Rejected (N)`, `All`.
- **Request Card Fields:** `Image Reference`, `Python Packages`, `System Packages`, `Submitted`, `Review Note`.
- **Actions (shown only when status is `pending`):**
  - **`Reject`** → opens optional note `promptDialog`.
  - **`Approve Request`** → opens optional note `promptDialog`.

### 3. Detailed Step-by-Step "How to Use" Workflows

#### Workflow 6.1: Adjusting Default Runtime Resource Limits
1. Open `/admin/environments`.
2. Ensure **`Default Runtimes`** tab is selected.
3. Locate the target runtime card (checking `display_name` and `docker_image`).
4. Click **`Edit Resource Limits`**.
5. Adjust **`CPU Cores Limit`** (`> 0`), **`Memory Limit (MB)`** (`> 0`), **`Disk Limit (MB)`**, **`Run Timeout (sec)`**, **`Compile Timeout (sec)`**, and/or **`PIDs Limit`**.
6. Click **`Save Limits`**. Confirm the 5 resource badges on the card update immediately.

#### Workflow 6.2: Reviewing Custom Environment Requests
1. Click the **`Custom Requests`** tab (or jump in directly via `/admin/environments?status=pending`).
2. Read the amber governance-only warning banner carefully.
3. Filter by **`Pending (N)`**.
4. Inspect **`Image Reference`**, **`Python Packages`**, **`System Packages`**, and **`Submitted`** timestamp.
5. Click **`Approve Request`** or **`Reject`**, enter an optional review note in the prompt dialog, and confirm.
6. Communicate to the requesting institution if approved that custom Docker images require manual ops provisioning because automated building/launching is not enabled in this workspace.

### 4. Edge Cases, Guards & Troubleshooting Table

| Symptom / Case | Cause | Resolution |
|---|---|---|
| Approved custom image is not selectable/running in code execution | Per the amber warning banner, approval is **governance-only** | Coordinate manually with infrastructure/DevOps to build and register the image in the execution service. |
| `Save Limits` rejects CPU or Memory value | Validation requires `CPU Cores Limit > 0` and `Memory Limit (MB) > 0` | Enter positive values meeting minimum thresholds (`CPU >= 0.1`, `RAM >= 64`). |
| `Approve Request` / `Reject` buttons missing on a card | Request is no longer in `pending` status | Switch filter to **`Pending (N)`** to view actionable requests. |

---

## Page 7: Content Library (`/admin/content`)

### 1. Route, Sidebar Path & Access

| Attribute | Value |
|---|---|
| **URL Route** | `/admin/content` |
| **Source File** | `frontend/app/admin/content/page.tsx` (2,374 lines) |
| **Shell & Active Nav** | `AdminShell activePage="Content Library"` |
| **Page Title (H1)** | `Content Library` |
| **Sidebar Path** | **Admin → Content Library** |
| **Access Role** | Platform Super Admin |

### 2. Complete UI & Options Reference Table

#### Header Controls & 5 Primary Tabs

| Element Type | Exact Label | Behavior |
|---|---|---|
| **Button** | `Refresh` | Refetches active tab content. |
| **Contextual Primary Button** | `+ New Course` / `+ New Problem` / `+ New Study Plan` / `+ New Contest` | Adapts to the active tab and opens the corresponding creation modal. |
| **Tab 1** | `Courses` | Courses catalog with expandable lesson/exercise management. |
| **Tab 2** | `Study Plans` | Structured study plans with nested sections and problem slug lists. |
| **Tab 3** | `Problem Bank & Daily` | Practice problem bank (25/page) plus Daily Challenge Scheduler. |
| **Tab 4** | `Quests & Badges` | Dual-panel configuration for gamification quests and achievement badges. |
| **Tab 5** | `Contests` | Scheduled, upcoming, and live coding contests. |

#### Tab 1: `Courses`

- **Search Box:** `Search courses…`
- **Row Controls:** Expand chevron (reveals **`Lessons / Exercises`** sub-list), **`Publish`** / **`Unpublish`** toggle button, **Edit** (pencil icon), **Delete** (trash icon → `confirmDialog`).
- **Expanded Course Controls:** **`Add Lesson`** button + per-lesson **`Publish`** / **`Unpublish`**, **Edit**, **Delete** buttons.

#### Tab 2: `Study Plans`

- **Card Fields:** `icon`, `title`, `slug`, optional `Pro` pill (when `is_premium`), `description`, section list with problem count and Delete button.
- **Card Actions:** **`Add Section`**, **Edit**, **Delete**.

#### Tab 3: `Problem Bank & Daily`

**Daily Challenge Scheduler:**

| Field / Button | Type | Behavior |
|---|---|---|
| `Date` | Date picker | Target calendar date for the daily challenge |
| `Problem ID or Slug` | Text input | Exact problem identifier/slug |
| `Schedule Challenge` | Button | Schedules the problem; updates the **next 8 scheduled chips** display |

**Problem Bank Filters & Table (25/page):**

| Control | Exact Label / Options | Default |
|---|---|---|
| **Filter Pills** | `All`, `Missing test cases`, `Disabled`, `No solves yet` | `All` |
| **Search Box** | `Search problems by title or slug…` | Empty |
| **Difficulty Select** | `All Difficulties`, `Easy`, `Medium`, `Hard` | `All Difficulties` |
| **Topic Select** | `All Topics` + dynamic topics | `All Topics` |
| **Reset Button** | `Clear filters` | Clears all problem filters |
| **Table Columns** | `Problem`, `Topic`, `Difficulty`, `Acceptance`, `Status`, Actions (`Edit`, `Enable`/`Disable`) | Paginated 25/page |

#### Tab 4: `Quests & Badges`

- **Quests Panel (`Quests (N)`):** **`New Quest`** button; each row shows `title`, `quest_type · target <N> · <XP> XP · Active/Inactive`, **Edit**, **Delete** (`Delete quest?`).
- **Badges Panel (`Badges (N)`):** **`New Badge`** button; each row shows `icon`, `name`, `slug · category · Active/Inactive`, **Edit**, **Delete** (`Delete badge?`).

#### Tab 5: `Contests`

- **Empty State:** Shows Trophy icon, `No coding contests scheduled yet`, and **`New Contest`** button.
- **Table Columns:** `Contest` (title + description), `Starts`, `Ends`, `Problems` (count), `Status` (`live` green pill, `upcoming` violet pill, otherwise gray `scheduled`), Actions (**Edit**, **Delete** → `Delete contest?`).

#### Complete Reference of All 8 Modals

**Modal 1: `New Course` / `Edit Course`**

| Field Label | Type | Options / Validation / Default |
|---|---|---|
| `Title` | Text input | Required |
| `Slug` | Text input | Required; placeholder `python-basics`; **disabled when editing** |
| `Difficulty` | Select | `Beginner` (`beginner`), `Intermediate` (`intermediate`), `Advanced` (`advanced`) |
| `Language` | Text input | Optional/default language string |
| `Free preview lessons (blank = default)` | Number input | `min=0`, `step=1`, placeholder `e.g. 2` |
| `Order Index` | Number input | `min=0`, `step=1` |
| `Tags (comma-separated)` | Text input | Placeholder `python, fundamentals, loops` |
| `Thumbnail URL (optional)` | Text input | Placeholder `https://… or /images/…` |
| `Description` | Textarea (`rows=3`) | Optional |
| Buttons | `Cancel` / `Save` | Shows spinner while saving |

**Modal 2: `Add Lesson` / `Edit Lesson`** (`maxWidth: 680`, scrollable)

| Field Label | Type | Options / Validation / Conditional Display |
|---|---|---|
| `Title` | Text input | Required |
| `Type` | Select | `Reading` (`reading`), `Coding` (`coding`), `MCQ` (`mcq`), `Simulation` (`simulation`) |
| `Difficulty` | Select | `Easy` (`easy`), `Medium` (`medium`), `Hard` (`hard`) |
| `XP` | Number input | `min=0` |
| `Order Index` | Number input | `min=0` |
| `Description` | Textarea (`rows=3`) | Optional |
| `Allowed Languages (comma-separated)` | Text input | **Only when Type = `coding`**; placeholder `python,cpp,java,javascript` |
| `Starter Code (JSON map or plain code)` | Monospace textarea (`rows=4`) | **Only when Type = `coding`** |
| `Test Cases (JSON array)` | Monospace textarea (`rows=5`) | **Only when Type = `coding`** |
| `Option A` / `Option B` / `Option C` / `Option D` | 4 Text inputs | **Only when Type = `mcq`** |
| `Correct Answer` | Select (`A`, `B`, `C`, `D`) | **Only when Type = `mcq`** |
| `Explanation (optional)` | Text input | **Only when Type = `mcq`**; placeholder `Why this answer is correct` |
| `Simulation Path` | Text input | **Only when Type = `simulation`**; placeholder `/simulations/sorting-visualizer.html` |
| `Tags (comma-separated)` | Text input | Placeholder `arrays, recursion` |
| `Hint (optional)` | Text input | Optional |
| `Published (visible to learners)` | Checkbox | Toggles publication visibility |
| Buttons | `Cancel` / `Save` | Shows spinner while saving |

**Modal 3: `New Practice Problem` / `Edit Practice Problem`** (`maxWidth: 680`, scrollable)

| Field Label | Type | Options / Validation |
|---|---|---|
| `Title` | Text input | Required |
| `Slug` | Text input | Required; placeholder `two-sum`; **disabled when editing** |
| `Difficulty` | Select | `Easy`, `Medium`, `Hard` |
| `Category / Topic` | Text input | Required; placeholder `Arrays` |
| `Tags (comma-separated)` | Text input | Placeholder `hashmap, two-pointers` |
| `Description` | Textarea (`rows=4`) | Required |
| `Starter Code (JSON map or plain Python)` | Monospace textarea (`rows=4`) | Optional |
| `Test Cases (JSON array)` | Monospace textarea (`rows=5`) | Optional |
| `Active (live in practice problem bank)` | Checkbox | Enables/disables problem in live bank |
| Buttons | `Cancel` / `Save` | Shows `Loading problem details…` while hydrating edit form |

**Modal 4: `New Study Plan` / `Edit Study Plan`**

| Field Label | Type | Options / Validation |
|---|---|---|
| `Title` | Text input | Required |
| `Slug` | Text input | Required; **disabled when editing** |
| `Description` | Textarea (`rows=2`) | Optional |
| `Icon` | Text input | Emoji or icon string |
| `Difficulty Mix` | Text input | Descriptive mix string |
| `Est. Days` | Number input | Estimated completion days |
| `Pro / Premium study plan` | Checkbox | Marks plan with `Pro` pill |
| Buttons | `Cancel` / `Save` | — |

**Modal 5: `Add Study Plan Section`**

| Field Label | Type | Options / Validation |
|---|---|---|
| `Section Title` | Text input | Required; placeholder `Arrays & Hashing` |
| `Problem Slugs (comma-separated)` | Text input | Placeholder `two-sum, valid-anagram` |
| Buttons | `Cancel` / `Add Section` | — |

**Modal 6: `New Quest` / `Edit Quest`**

| Field Label | Type | Default / Options / Validation |
|---|---|---|
| `Title` | Text input | Required |
| `Slug` | Text input | Required; **disabled when editing** |
| `Type` | Select | `Daily` (`daily`, default), `Weekly` (`weekly`), `Milestone` (`milestone`) |
| `Target Count` | Number input | Default `1`, `min=1` |
| `XP Reward` | Number input | Default `25`, `min=0` |
| `Description` | Textarea (`rows=2`) | Optional |
| `Active` | Checkbox | Default checked (`true`) |
| Buttons | `Cancel` / `Save` | — |

**Modal 7: `New Badge` / `Edit Badge`**

| Field Label | Type | Default / Options / Validation |
|---|---|---|
| `Name` | Text input | Required |
| `Slug` | Text input | Required; **disabled when editing** |
| `Icon` | Text input | Default `🏅` |
| `Category` | Text input | Default `general` |
| `Description` | Textarea (`rows=2`) | Optional |
| `Active` | Checkbox | Default checked (`true`) |
| Buttons | `Cancel` / `Save` | — |

**Modal 8: `New Contest` / `Edit Contest`**

| Field Label | Type | Options / Validation |
|---|---|---|
| `Title` | Text input | Required |
| `Description` | Textarea (`rows=2`) | Optional |
| `Starts At` | `datetime-local` | Required |
| `Ends At` | `datetime-local` | Required |
| `Problem IDs / Slugs (comma-separated)` | Text input | Placeholder `two-sum, lru-cache` |
| Buttons | `Cancel` / `Save` | — |

### 3. Detailed Step-by-Step "How to Use" Workflows

#### Workflow 7.1: Creating a Course and Adding Lessons
1. Open `/admin/content` on the **`Courses`** tab.
2. Click **`+ New Course`**, fill **`Title`**, **`Slug`**, **`Difficulty`**, **`Language`**, optional **`Free preview lessons`**, **`Order Index`**, **`Tags`**, **`Thumbnail URL`**, and **`Description`**, then click **`Save`**.
3. Click the expand chevron on the new course row and click **`Add Lesson`**.
4. Choose **`Type`** (`Reading`, `Coding`, `MCQ`, or `Simulation`):
   - For **`Coding`**: enter **`Allowed Languages`**, **`Starter Code`**, and **`Test Cases (JSON array)`**.
   - For **`MCQ`**: fill **`Option A`–`D`**, pick **`Correct Answer`**, and optional **`Explanation`**.
   - For **`Simulation`**: enter **`Simulation Path`**.
5. Check **`Published (visible to learners)`** when ready and click **`Save`**.

#### Workflow 7.2: Managing Practice Problems & Scheduling the Daily Challenge
1. Switch to **`Problem Bank & Daily`**.
2. Click **`+ New Problem`**, fill **`Title`**, **`Slug`**, **`Difficulty`**, **`Category / Topic`**, **`Tags`**, **`Description`**, **`Starter Code`**, **`Test Cases`**, check **`Active (live in practice problem bank)`**, and click **`Save`**.
3. To audit broken or unused problems, click the **`Missing test cases`**, **`Disabled`**, or **`No solves yet`** filter pills.
4. In **`Daily Challenge Scheduler`**, select a **`Date`**, enter **`Problem ID or Slug`**, and click **`Schedule Challenge`**. Confirm it appears in the next 8 scheduled chips.

#### Workflow 7.3: Building a Study Plan
1. Switch to **`Study Plans`** and click **`+ New Study Plan`**.
2. Enter **`Title`**, **`Slug`**, **`Description`**, **`Icon`**, **`Difficulty Mix`**, **`Est. Days`**, optionally check **`Pro / Premium study plan`**, and click **`Save`**.
3. Click **`Add Section`** on the study plan card, enter **`Section Title`** and comma-separated **`Problem Slugs`**, and click **`Add Section`**.

#### Workflow 7.4: Configuring Quests & Badges
1. Switch to **`Quests & Badges`**.
2. In **`Quests`**, click **`New Quest`**, fill **`Title`**, **`Slug`**, **`Type`** (`Daily`/`Weekly`/`Milestone`), **`Target Count`**, **`XP Reward`**, **`Description`**, check **`Active`**, and click **`Save`**.
3. In **`Badges`**, click **`New Badge`**, fill **`Name`**, **`Slug`**, **`Icon`**, **`Category`**, **`Description`**, check **`Active`**, and click **`Save`**.

#### Workflow 7.5: Scheduling a Coding Contest
1. Switch to **`Contests`** and click **`New Contest`**.
2. Fill **`Title`**, optional **`Description`**, **`Starts At`** and **`Ends At`** (`datetime-local`), and comma-separated **`Problem IDs / Slugs`**.
3. Click **`Save`**. Verify the row renders with the expected status pill (`upcoming`, `live`, or `scheduled`).

### 4. Edge Cases, Guards & Troubleshooting Table

| Symptom / Case | Cause | Resolution |
|---|---|---|
| `Slug` field is locked/disabled when editing a course, problem, study plan, quest, or badge | Slugs are immutable identifiers once created | To change a slug, create a new record with the desired slug and disable/delete the old one. |
| Coding lesson/problem fails to grade | Malformed JSON in **`Starter Code`** or **`Test Cases (JSON array)`** | Validate JSON syntax (double-quoted keys, valid array brackets) before clicking **`Save`**. |
| Course `Edit` / `Lesson` conditional fields aren't visible | Fields depend on **`Type`** (`coding`, `mcq`, or `simulation`) | Select the matching lesson **`Type`** dropdown value first. |
| Practice problem edit modal pauses on `Loading problem details…` | Full problem record (starter code + test cases) is hydrated on open | Wait briefly for the detail query to resolve before editing fields. |
| Contest timestamp appears shifted | `<input type="datetime-local">` uses the admin browser's local timezone | Double-check your local clock/timezone when entering **`Starts At`** and **`Ends At`**. |

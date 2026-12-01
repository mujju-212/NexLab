# Institution Admin Manual — Chapter 01: Portal Shell, Dashboard & Academic Structure

**Audience:** Institution Administrators, Deans, Academic Registrars, and Department Coordinators  
**Portal Base Path:** `/institution`  
**Required Role:** `institution_admin` (enforced by `<PortalAuthGuard requiredRole="institution_admin" />`)  
**Source Routes Covered:**
- `/institution` (`frontend/app/institution/page.tsx`)
- Portal Shell & Navigation (`frontend/components/layout/InstitutionShell.tsx`)
- `/institution/dashboard` (`frontend/app/institution/dashboard/page.tsx` & `DashboardCharts.tsx`)
- `/institution/academic` (`frontend/app/institution/academic/page.tsx`) — All 5 tabs and all 9 modals/drawers:
  - `?tab=years` — Academic Years & Batches (`Academic Years` and `All Batches` sub-tabs)
  - `?tab=departments` — Academic Departments
  - `?tab=sections` — Sections
  - `?tab=subjects` — Subjects
  - `?tab=enroll` — Enroll & Assign
- Cross-references for related workflows not hosted on `/institution/academic`:
  - Recurring Lab Schedule Planner / Timetables (`/institution/sessions?tab=planner`)
  - Term Rollover & Archiving Workflow
  - Bulk User CSV Import (`/institution/users`)

---

## Table of Contents

1. [Entry Route (`/institution`) & Error Boundary](#1-entry-route-institution--error-boundary)
2. [Institution Portal Shell & Navigation (`InstitutionShell`)](#2-institution-portal-shell--navigation-institutionshell)
3. [Institution Dashboard (`/institution/dashboard`)](#3-institution-dashboard-institutiondashboard)
4. [Academic Structure Overview & Global Controls (`/institution/academic`)](#4-academic-structure-overview--global-controls-institutionacademic)
5. [Academic Tab 1: Years & Batches (`?tab=years`)](#5-academic-tab-1-years--batches-tabyears)
6. [Academic Tab 2: Departments (`?tab=departments`)](#6-academic-tab-2-departments-tabdepartments)
7. [Academic Tab 3: Sections (`?tab=sections`)](#7-academic-tab-3-sections-tabsections)
8. [Academic Tab 4: Subjects (`?tab=subjects`)](#8-academic-tab-4-subjects-tabsubjects)
9. [Academic Tab 5: Enroll & Assign (`?tab=enroll`)](#9-academic-tab-5-enroll--assign-tabenroll)
10. [Cross-Referenced Workflows: Timetables, Rollover/Archiving & Bulk Import](#10-cross-referenced-workflows-timetables-rolloverarchiving--bulk-import)
11. [Recommended End-to-End Onboarding Sequence for a New Institution](#11-recommended-end-to-end-onboarding-sequence-for-a-new-institution)
12. [Implementation Notes & Known Caveats](#12-implementation-notes--known-caveats)

---

## 1. Entry Route (`/institution`) & Error Boundary

### 1.1 Route, Sidebar Path & Access

| Attribute | Value |
| :--- | :--- |
| **Route** | `/institution` |
| **Sidebar Path** | Direct URL entry (redirects automatically) |
| **Required Role** | `institution_admin` |
| **Loading Label** | `Loading institution portal…` |
| **Document Title Template** | `%s · Institution \| NexLab` |
| **Behavior** | Server-side redirect (`redirect('/institution/dashboard')`) straight to the Institution Dashboard. |

### 1.2 Complete UI & Options Reference

| Element | Exact Label / Text | Behavior / Notes |
| :--- | :--- | :--- |
| **Auth Guard** | `Loading institution portal…` | Shown while `<PortalAuthGuard requiredRole="institution_admin" />` verifies the signed-in session. Users without `institution_admin` role are blocked/redirected. |
| **First-Login Password Gate** | `<PasswordGate />` | If the authenticated user has `must_change_password === true`, the shell renders `<PasswordGate>{null}</PasswordGate>` and blocks portal access until the password is changed. |
| **Portal Error Boundary** (`error.tsx`) | `error.message` + optional `error.digest` | If an unhandled runtime error occurs on any `/institution/*` route, the error is logged and the user sees the error message, optional digest ID (for support tickets), and a **`Try again`** button that invokes `reset()`. |

### 1.3 Step-by-Step "How to Use"

1. Open `/institution` in your browser after signing in with an `institution_admin` account.
2. If prompted by the first-login password gate, set a new password before accessing the dashboard.
3. Wait for `Loading institution portal…` to clear; you will land directly on `/institution/dashboard`.
4. If an unexpected error screen appears, record the **digest** string shown below the message (if present) and click **`Try again`**.

### 1.4 Validation Rules, Constraints & Troubleshooting

| Issue | Likely Cause | Resolution |
| :--- | :--- | :--- |
| Stuck on `Loading institution portal…` | Session verification timed out or network error. | Hard-refresh the page, check internet connectivity, or sign out and back in via `/login`. |
| Redirected away from `/institution` | Logged-in account does not hold the `institution_admin` role. | Verify account role with your platform/super admin or sign in with your institution admin credentials. |
| Blank screen asking to change password | `must_change_password` flag is enabled on the account. | Complete the password update in the `<PasswordGate />` prompt. |
| Error boundary card with `error.digest` | Uncaught client error on the current route. | Click **`Try again`**. If it repeats, share the `error.digest` code with NexLab Support. |

---

## 2. Institution Portal Shell & Navigation (`InstitutionShell`)

### 2.1 Route, Sidebar Path & Access

The persistent shell wraps every authenticated `/institution/*` page, providing desktop sidebar navigation, collapsible rail mode, global search, AI assistant trigger, notifications, account menu, and responsive mobile navigation (`<= 768px`).

### 2.2 Complete UI & Options Reference Table

#### Desktop Sidebar Header & Collapse Control

| Element | Exact Label / Attribute | Destination / Behavior |
| :--- | :--- | :--- |
| **Institution Badge** | `{institutionDisplayName}` / `Admin Portal` | Displays active institution name and portal role subtitle. |
| **Collapse Button** | `title="Collapse"` | Toggles the desktop sidebar between expanded and collapsed rail width. |

#### Primary Navigation (`NAV_MAIN`)

| Group / Item | Exact Label | Route / Query Parameter | Expandable Sub-Items (Exact Labels & Routes) |
| :--- | :--- | :--- | :--- |
| Main | `Dashboard` | `/institution/dashboard` | — |
| Main | `Users` | `/institution/users` | — |
| Main (expandable) | `Academic` | `/institution/academic` | `Years & Batches` (`?tab=years`), `Departments` (`?tab=departments`), `Sections` (`?tab=sections`), `Subjects` (`?tab=subjects`), `Enroll & Assign` (`?tab=enroll`) |
| Main (expandable) | `Sessions` | `/institution/sessions?tab=live` | `Live` (`?tab=live`), `Calendar` (`?tab=calendar`), `Upcoming` (`?tab=upcoming`), `Planner` (`?tab=planner`), `History` (`?tab=history`) |
| Main (expandable) | `Analytics` | `/institution/analytics?tab=overview` | `Overview` (`?tab=overview`), `Learning Outcomes` (`?tab=outcomes`), `Student Funnel` (`?tab=funnel`), `Cohort Benchmark` (`?tab=benchmark`), `Attendance` (`?tab=attendance`), `Grades & Marks` (`?tab=grades`), `Integrity Violations` (`?tab=integrity`), `Engagement Signals` (`?tab=engagement`), `Risk Early Warning` (`?tab=risk`), `AI Usage` (`?tab=ai-usage`), `Instructors` (`?tab=instructors`) |
| Main | `Announcements` | `/institution/announcements` | — |

#### Secondary Sidebar Sections

| Section | Exact Label | Route |
| :--- | :--- | :--- |
| `NAV_MANAGEMENT` | `Notifications` | `/institution/notifications` |
| `NAV_MANAGEMENT` | `Audit Log` | `/institution/audit-log` |
| `NAV_MANAGEMENT` | `Billing & Plan` | `/institution/billing` |
| `NAV_MANAGEMENT` | `Environments` | `/institution/environments` |
| `NAV_MANAGEMENT` | `Institution Settings` | `/institution/settings` |
| `NAV_AI_TOOLS` | `AI & Usage` | `/institution/ai-usage` |
| `NAV_AI_TOOLS` | `Security & Compliance` | `/institution/security` |
| `NAV_AI_TOOLS` | `Help & Support` | `/institution/help` |
| `NAV_ACCOUNT` | `Profile` | `/institution/profile` |
| `NAV_ACCOUNT` | `Logout` | `/login` |

#### Sidebar Promo Card

| Element | Exact Text / Action | Destination |
| :--- | :--- | :--- |
| **Card Title** | `NexLab Pro` | — |
| **Subtitle** | `Scale your institution with advanced features.` | — |
| **Link Button** | `Manage Plan →` | `/institution/billing` |

#### Top Header Bar

| Element | Exact Label / Placeholder / Shortcut | Default / Validation / Behavior |
| :--- | :--- | :--- |
| **Breadcrumbs** | `Institution > ...` | Displays active section and sub-page hierarchy. |
| **Global Search** | Placeholder: `Search students, sections, sessions...` · Shortcut badge: `Ctrl K` (or `Cmd+K` on macOS) | Triggers live search once **>= 2 characters** are typed (250ms debounce). Returns up to **8 hits** across `users`, `sections`, and `sessions`. Pressing **`Enter`** routes to `/institution/users?search=<query>`. Pressing **`Escape`** clears and closes results. |
| **Global Search Error State** | `Search unavailable right now — press ↵ to search the user directory.` | Displayed if the live search request fails. |
| **Global Search Empty State** | `No matches — press ↵ to search the full user list.` | Displayed when live search returns 0 results. |
| **Ask AI Button** | `Ask AI` (`title="Ask AI Assistant — Ctrl+/"`) | Opens the portal AI assistant overlay (`Ctrl+/`). |
| **Notifications Bell** | Bell icon button | Opens recent institution notifications. |
| **Profile Dropdown** | Avatar / Name trigger | Menu items: `Profile`, `Settings`, `Sign Out`. |

#### Mobile Navigation (`<= 768px`)

| Element | Exact Labels | Behavior |
| :--- | :--- | :--- |
| **Mobile App Bar** | Top compact bar | Displays brand/page context on narrow screens. |
| **Bottom Tab Bar (`BOTTOM_TABS`)** | `Dashboard`, `Users`, `Sessions`, `Analytics`, `More` | Fixed bottom bar for quick switching. Tapping **`More`** opens a sheet containing the remaining navigation items (including `Academic`, `Announcements`, management, AI tools, and account links). |

### 2.3 Step-by-Step "How to Use"

#### Using Global Search (`Ctrl+K` / `Cmd+K`)
1. From any page in `/institution/*`, press **`Ctrl+K`** (Windows/Linux) or **`Cmd+K`** (macOS), or click the **`Search students, sections, sessions...`** input in the top bar.
2. Type at least **2 characters** (student name, section name, or session title).
3. Wait ~250ms for up to 8 live hits to appear across users, sections, and sessions.
4. Click a matching result to jump straight to it, **or** press **`Enter`** to run a full directory search at `/institution/users?search=<query>`.
5. Press **`Escape`** at any time to clear and close the dropdown.

#### Navigating Academic Sub-Tabs from the Sidebar
1. Click **`Academic`** in the left sidebar to expand its sub-menu.
2. Select one of the 5 views directly: **`Years & Batches`**, **`Departments`**, **`Sections`**, **`Subjects`**, or **`Enroll & Assign`**.

### 2.4 Validation Rules, Constraints & Troubleshooting

| Issue | Likely Cause | Resolution |
| :--- | :--- | :--- |
| Typing 1 character shows no dropdown results | Global search requires at least 2 characters (`>= 2`). | Type 2 or more characters. |
| `Search unavailable right now — press ↵ to search the user directory.` | Search API request failed transiently. | Press **`Enter`** to search directly in `/institution/users`, or retry in a few seconds. |
| `No matches — press ↵ to search the full user list.` | Query did not match the top 8 cached hits across users/sections/sessions. | Press **`Enter`** to search the complete user directory. |
| Missing `Academic` tab on mobile | Mobile bottom bar displays only `Dashboard`, `Users`, `Sessions`, `Analytics`, `More`. | Tap **`More`** in the bottom tab bar and choose **`Academic`**. |

---

## 3. Institution Dashboard (`/institution/dashboard`)

### 3.1 Route, Sidebar Path & Access

| Attribute | Value |
| :--- | :--- |
| **Route** | `/institution/dashboard` |
| **Sidebar Path** | `Dashboard` (also default target of `/institution`) |
| **Required Role** | `institution_admin` |
| **Query Parameters Accepted** | Department filtering is managed in-page via dropdown state and propagated to user KPI links as `?role=<student\|instructor>&...`. |

### 3.2 Complete UI & Options Reference Table

#### Header & Filter Toolbar

| Control | Exact Label / ID | Options / Default | Behavior / Validation |
| :--- | :--- | :--- | :--- |
| **Greeting Line** | `Good morning` / `Good afternoon` / `Good evening`, `{getGreetingName(user?.full_name)}` | Time-of-day dynamic | Displays institution title (`{institutionTitle}`) and formatted current date underneath. |
| **Department Filter** | `Department:` (`id="inst-dept-filter"`) | Default: `""` → `All Departments ({departments.length})`. Dynamic options: `{d.name} ({d.code})` for every department. | Filters dashboard metrics by the selected department. |
| **Clear Filter Button** | `Clear filter` | Visible only when a specific department is selected | Resets `inst-dept-filter` back to `All Departments`. |
| **Refresh Button** | `Refresh` (changes to `Refreshing…` while `isFetching`) | Button | Re-fetches live dashboard metrics from the server. |
| **Error Banner** | `Could not load institution dashboard metrics. Check your connection and try again.` | Shown on fetch failure | Includes a retry action to re-query dashboard metrics. |

#### KPI Cards (5 Cards — All Clickable & Keyboard-Accessible via `Enter`/`Space`)

| # | Card Title | Navigation Target | Empty Delta Text | Display Logic / Notes |
| :---: | :--- | :--- | :--- | :--- |
| 1 | `Total Students` | `/institution/users?role=student{deptParam}` | `No students enrolled` | `formatGrowth()` hides the `+100%` pill when `value !== undefined && delta === '+${value} this month'` to avoid misleading percentages on brand-new cohorts. |
| 2 | `Total Instructors` | `/institution/users?role=instructor{deptParam}` | `No instructors yet` | Same `formatGrowth()` rule applies. |
| 3 | `Total Batches` | `/institution/academic?tab=sections` | `No batches yet` | Navigates to the Sections tab under Academic Structure. |
| 4 | `Total Subjects` | `/institution/academic?tab=subjects` | `No subjects yet` | Navigates to the Subjects tab under Academic Structure. |
| 5 | `Live & Scheduled` | `/institution/sessions` | `0 live · {scheduledCount} scheduled` | Displays a pulsing live badge when `liveCount > 0` formatted as `"{liveCount} live · {scheduledCount} scheduled"`. |

#### Interactive Charts (`DashboardCharts.tsx`)

| Chart / Card | Header / `aria-label` | Dropdown Options (Default) | Toggle Pills / Colors | Empty State & Click Behavior |
| :--- | :--- | :--- | :--- | :--- |
| **Chart 1: `Student & Instructor Growth`** | `aria-label="Growth timeframe"` | `Last 6 Months` (`6m`, **default**), `Last 3 Months` (`3m`) | `Students` (`#7c3aed`), `Instructors` (`#64748b`). **Guard:** cannot hide both series simultaneously. | Summary callout: `"{N} Student(s) · {M} Instructor(s)"`. Empty state: `"No enrollment history yet."`. Clicking the chart navigates to `/institution/users`. |
| **Chart 2: `Session Activity`** | `aria-label="Session activity timeframe"` | `Last 7 Days` (`week`, **default**), `Last 3 Days` (`3d`) | `Scheduled` (`#c084fc`), `Completed` (`#10b981`), `Live` (`#7c3aed`). All three can be toggled independently. | Empty state: `"No lab sessions in this window."` + **`Schedule a session`** button → `/institution/sessions`. Clicking the chart navigates to `/institution/sessions`. |
| **Card 3: `System Status`** | Header link: `View Details` → `/institution/settings` | — | Status badges: **Green (`#047857`)** if `healthy === true` or status contains `operational`/`healthy` or equals `configured`; **Gray (`#64748b`)** if `disabled`/`not configured`; **Amber (`#b45309`)** otherwise. | Hovering a service shows tooltip with `item.detail \|\| item.status`. |

#### Quick Actions (8 Tiles)

| # | Exact Tile Label | Destination Route |
| :---: | :--- | :--- |
| 1 | `Add Student` | `/institution/users?role=student` |
| 2 | `Add Instructor` | `/institution/users?role=instructor` |
| 3 | `Create Batch` | `/institution/academic?tab=sections` |
| 4 | `Create Subject` | `/institution/academic?tab=subjects` |
| 5 | `Schedule Session` | `/institution/sessions` |
| 6 | `Manage Enrollments` | `/institution/academic?tab=enroll` |
| 7 | `View Analytics` | `/institution/analytics` |
| 8 | `Institution Settings` | `/institution/settings` |

#### Activity, Upcoming Sessions & Bottom Strip

| Widget | Exact Title & Header Link | Items Shown | Empty State / Fallbacks | Click Routing |
| :--- | :--- | :--- | :--- | :--- |
| **Recent Activity** | `Recent Activity` · `View All` → `/institution/audit-log` | Top **5** items | `No recent audit activity recorded yet.` | Routes by `act.type`: `student` → `/institution/users?role=student`; `instructor` → `/institution/users?role=instructor`; `batch` → `/institution/academic?tab=sections`; `subject` → `/institution/academic?tab=subjects`; `session` → `/institution/sessions`; default → `/institution/audit-log`. |
| **Upcoming Sessions** | `Upcoming Sessions` · `View All` → `/institution/sessions` | Top **4** items | `No upcoming sessions scheduled yet.` · Fallbacks: title `'Lab Session'`, instructor `'Faculty'`, subtitle `'Time TBD · {instructor}'`. | Click item → `/institution/sessions?session={id}`. |
| **Plan Banner** | `{Plan} Plan` (fallback `'Your Plan'`) | — | — | **`Manage Plan`** button → `/institution/billing`. |
| **Storage & Usage** *(conditional)* | `Storage & Usage` (rendered only when `data?.storage_usage` is present) | `{percent}%` bar + `"{used_gb} GB of {total_gb} GB used"` | Hidden if API does not return `storage_usage`. | **`Manage`** button → `/institution/billing`. |

### 3.3 Step-by-Step "How to Use"

#### Monitoring a Single Department
1. Go to **Sidebar → `Dashboard`** (`/institution/dashboard`).
2. Open the **`Department:`** dropdown (`All Departments (N)`).
3. Select the desired department (e.g., `Computer Science & Engineering (CSE)`).
4. Review updated KPI cards, growth/session charts, and activity.
5. Click **`Total Students`** or **`Total Instructors`** to open `/institution/users` pre-filtered for that role and department.
6. Click **`Clear filter`** when ready to return to the institution-wide view.

#### Comparing Growth & Session Trends
1. On **`Student & Instructor Growth`**, switch the timeframe dropdown between **`Last 6 Months`** and **`Last 3 Months`**.
2. Click the **`Students`** or **`Instructors`** legend pills to isolate one curve (at least one series remains visible).
3. On **`Session Activity`**, switch between **`Last 7 Days`** and **`Last 3 Days`**.
4. Toggle **`Scheduled`**, **`Completed`**, and **`Live`** independently to inspect scheduling throughput or live utilization.

#### Checking System Health
1. Locate the **`System Status`** card on the dashboard.
2. Check each component badge: Green = operational/healthy/configured, Gray = disabled/not configured, Amber = degraded/other.
3. Hover over any item to view its detail tooltip, or click **`View Details`** to jump to `/institution/settings`.

### 3.4 Validation Rules, Constraints & Troubleshooting

| Issue | Likely Cause | Resolution |
| :--- | :--- | :--- |
| `Could not load institution dashboard metrics...` | Backend unavailable or session expired. | Click the retry button inside the banner or **`Refresh`**. Check network and re-login if persistent. |
| Growth pill does not show `+100%` | Intentional `formatGrowth()` safeguard hides `+100%` when `delta === '+{value} this month'`. | Normal behavior for newly populated institutions; raw monthly delta is still shown. |
| Cannot toggle off both `Students` and `Instructors` on Growth chart | Intentional guard prevents an empty chart with zero active series. | Keep at least one series active, or switch series by enabling the other first. |
| `Storage & Usage` card missing from bottom strip | Response payload omitted `storage_usage`. | View billing/quota details directly via **`Manage Plan`** (`/institution/billing`). |
| `Create Batch` Quick Action opens Sections tab | Hardcoded shortcut routes to `/institution/academic?tab=sections`. | Use **Academic → `Years & Batches`** (`?tab=years`) to create or edit parent batches. |

---

## 4. Academic Structure Overview & Global Controls (`/institution/academic`)

### 4.1 Route, Sidebar Path & Access

| Attribute | Value |
| :--- | :--- |
| **Route** | `/institution/academic` |
| **Sidebar Path** | `Academic` (expandable group with 5 tabs) |
| **Tab Query Parameter** | `?tab=years` (default; also accepts `?tab=structure`), `?tab=departments`, `?tab=sections`, `?tab=subjects`, `?tab=enroll` |
| **Required Role** | `institution_admin` |

### 4.2 Data Caching, Lazy Loading & Keyboard Behavior

- **Shared Academic Cache (`loadAll`):** Powered by React Query key `['institution', 'academic-structure']` with `staleTime: 30s`.
- **Automatic Cache Invalidation:** Every create/update/delete/enroll/assign mutation invokes `loadAll(true)`, which invalidates:
  - `['institution', 'academic-structure']`
  - `['institution', 'users', 'all-students']`
  - `['institution', 'dashboard']`
  - `['institution', 'analytics']`
- **Lazy-Loaded Student Roster:** The full student list is fetched **only when `tab === 'enroll'`** (`staleTime: 60s`), keeping initial loads fast on other tabs.
- **Load Error Banner:** If academic data fails to load, the page displays: `'Failed to load academic data. Please check your connection and try again.'`.
- **Global `Escape` Key Closing Order:** Pressing **`Escape`** closes the topmost open modal/drawer in this exact priority order:
  1. `Copy Subject Assignments` modal (`showCopyModal`)
  2. `Assign Subject to Sections` modal (`showAssignSubjectModal`)
  3. `Edit Batch` modal (`showEditBatchModal`)
  4. `Edit Academic Year` modal (`showEditYearModal`)
  5. `Add New Batch` modal (`showBatchModal`)
  6. `Add / Edit Subject` drawer (`showSubjectDrawer`)
  7. `Add / Edit Section` drawer (`showSectionDrawer`)
  8. `Add / Edit Department` drawer (`showDeptDrawer`)
  9. `Create Academic Year` drawer (`showYearDrawer`)

---

## 5. Academic Tab 1: Years & Batches (`?tab=years`)

### 5.1 Route, Sidebar Path & Access

| Attribute | Value |
| :--- | :--- |
| **Route** | `/institution/academic?tab=years` *(also default for `/institution/academic` and `?tab=structure`)* |
| **Sidebar Path** | `Academic` → `Years & Batches` |
| **Required Role** | `institution_admin` |

### 5.2 Complete UI & Options Reference Table

#### KPI Cards & View Toolbar

| Element | Exact Label / Options | Default / Pagination | Behavior |
| :--- | :--- | :--- | :--- |
| **KPI Card 1** | `Academic Year(s)` | Live count | Total academic years configured. |
| **KPI Card 2** | `Total Batches` | Live count | Total batches across all years. |
| **KPI Card 3** | `Enrolled Students` | Live count | Total enrolled students across batches. |
| **Sub-Tab Toggle** | `Academic Years` (`years`) \| `All Batches` (`batches`) | Default: `Academic Years` | Switches between year accordion view and flat batch table. |
| **Search Box** | `Search years or batches...` (in `years` sub-tab) / `Search batches...` (in `batches` sub-tab) | Empty | Filters displayed years and batches in real time. |
| **Status Filter Dropdown** | `all`: `All Statuses` · `active`: `Active` · `completed`: `Completed` | Default: `All Statuses` | Filters years/batches by lifecycle status. |
| **Primary CTA Button** | `Create Academic Year` (when `Academic Years` sub-tab is active) / `Create Batch` (when `All Batches` sub-tab is active) | — | Opens `Create Academic Year` 3-step drawer or `Add New Batch` modal. |

#### Table 1A — `Academic Years` Accordion View

| Column / Action | Exact Label / Behavior | Pagination / Notes |
| :--- | :--- | :--- |
| **Accordion Header** | Expand chevron, `year_label`, `Active`/`Completed` pill, batch count, student count | Click row header to expand/collapse nested batches. |
| **Year Header Actions** | `+ Add Batch`, Edit (`Edit Academic Year`), Delete (`Delete Year` confirm) | `+ Add Batch` opens the `Add New Batch` modal pre-set to that year. |
| **Nested Batches Table Columns** | `Batch Name`, `Program`, `Sections`, `Students`, `Status` (`Active`/`Archived`), `Actions` | Paginated at **`YEAR_BATCHES_PAGE_SIZE = 5`** rows per year. |
| **Nested Batch Row Actions** | `+ Section`, `Edit Batch`, `Delete Batch` | `+ Section` opens the `Add New Section` drawer for that batch. |

#### Table 1B — `All Batches` Flat Table

| Column / Action | Exact Label / Notes | Pagination |
| :--- | :--- | :--- |
| **Columns** | `Batch Name`, `Academic Year`, `Program`, `Sections`, `Students`, `Status`, `Actions` | **`10`** rows per page (`usePagination(filteredBatches, 10)`). |
| **Row Actions** | `+ Section`, `Edit Batch`, `Delete Batch` | Same actions as nested table. |

#### Drawer 1 — `Create Academic Year` (3-Step Wizard)

| Step | Field Label | Input Type / Options | Required | Default | Validation / Notes |
| :--- | :--- | :--- | :---: | :--- | :--- |
| **Step 1: `Year Details`** | `Academic Year *` | Two number inputs (start year / end year) | Yes | `'2026'` / `'2027'` | Forms the academic year label. |
| **Step 1: `Year Details`** | `Status` | Radio cards: `Active` \| `Archived` | Yes | `'active'` | Note: source state type includes `'upcoming'`, but only `Active` and `Archived` radio cards are rendered in UI. |
| **Step 2: `Optional Batch`** | `Create a batch now` | Checkbox | No | `false` (unchecked) | Unlocks the batch fields below when checked. |
| **Step 2: `Optional Batch`** | `Batch Name *` | Text input | Conditional | `''` | Required if `Create a batch now` is checked. |
| **Step 2: `Optional Batch`** | `Program / Course *` | Select dropdown — exact options:<br>• `B.Tech - Computer Science`<br>• `B.Tech - Electronics & Comm.`<br>• `B.Tech - Mechanical Eng.`<br>• `B.Tech - AI & Data Science` | Conditional | `'B.Tech - Computer Science'` | Applies to the optional first batch. |
| **Step 2: `Optional Batch`** | `Total Sections` | `-` / read-only number / `+` stepper | Conditional | `2` | Clamped to **`1`–`10`**. |
| **Step 3: `Review`** | Summary + Footer buttons | `Back`, `Cancel`, `Next →` / `Confirm & Create Year` | — | — | Creates the academic year (and optional batch + sections if toggled on). |

#### Modal — `Edit Academic Year` (Width: `440px`)

| Field Label | Input Type / Options | Required | Validation / Notes |
| :--- | :--- | :---: | :--- |
| `Academic Year Label *` | Text input (placeholder: `e.g. 2026 - 2027`) | Yes | Validation error: `'Academic year label is required'`. |
| `Status` | Radio cards: `Active` \| `Completed` | Yes | Use `Completed` to close out a finished academic year. |
| **Footer Buttons** | `Cancel`, `Save Changes` | — | Saves label and status changes. |

#### Modal — `Add New Batch` (Width: `440px`)

| Field Label | Input Type / Options | Required | Default | Validation / Notes |
| :--- | :--- | :---: | :--- | :--- |
| `Academic Year *` | Select dropdown of academic years | Yes | Selected/first year | Validation: `'Academic Year and Batch Name are required'`. |
| `Batch Name *` | Text input (placeholder: `e.g. CSE-2026`) | Yes | `''` | Required. |
| `Department` | Select: `All / Unassigned` + departments | No | Unassigned | Links batch to a department. |
| `Program / Course` | Free text input | No | `'B.Tech - Computer Science'` | Unlike the Year Wizard dropdown, this modal allows any custom program name. |
| `Total Sections to Generate` | Number input (`min={1}`, `max={10}`) | No | `2` | Auto-generates initial sections on creation. |

#### Modal — `Edit Batch` (Width: `440px`)

| Field Label | Input Type / Options | Required | Validation / Notes |
| :--- | :--- | :---: | :--- |
| `Academic Year *` | Select dropdown | Yes | Moves batch to another academic year if changed. |
| `Batch Name *` | Text input | Yes | Validation: `'Batch name is required'`. |
| `Department` | Select: `All / Unassigned` + departments | No | Updates owning department. |
| `Program / Course` | Free text input | No | Updates program name. |
| **Footer Buttons** | `Cancel`, `Save Changes` | — | Note: **`total_sections` is NOT editable** in this modal. Add or delete sections from Tab 3 (`Sections`). |

### 5.3 Detailed Step-by-Step "How to Use" Workflows

#### Workflow A: Create a New Academic Year (with Optional First Batch)
1. Navigate to **Sidebar → `Academic` → `Years & Batches`** (`/institution/academic?tab=years`).
2. Confirm the **`Academic Years`** sub-tab is active and click **`Create Academic Year`**.
3. On **Step 1 (`Year Details`)**, enter the start year (e.g., `2026`) and end year (e.g., `2027`).
4. Choose **`Active`** (or **`Archived`** if importing a historical record) and click **`Next →`**.
5. On **Step 2 (`Optional Batch`)**, either leave **`Create a batch now`** unchecked, **or** check it and fill:
   - **`Batch Name *`** (e.g., `CSE-2026`)
   - **`Program / Course *`** from the 4 preset options
   - **`Total Sections`** using **`-`** / **`+`** (`1`–`10`)
6. Click **`Next →`** to reach **Step 3 (`Review`)**.
7. Verify your summary and click **`Confirm & Create Year`**.

#### Workflow B: Add a Batch to an Existing Academic Year
1. In **`Academic Years`** sub-tab, locate the target year row and click **`+ Add Batch`** (or switch to **`All Batches`** and click **`Create Batch`**).
2. Confirm **`Academic Year *`**.
3. Enter **`Batch Name *`** (e.g., `ECE-2026`).
4. Select **`Department`** (or leave `All / Unassigned`).
5. Enter or adjust **`Program / Course`** (free text; defaults to `B.Tech - Computer Science`).
6. Set **`Total Sections to Generate`** (`1`–`10`, default `2`).
7. Submit the modal to create the batch and its initial sections.

#### Workflow C: Edit or Mark an Academic Year as Completed
1. In **`Academic Years`** sub-tab, click the **Edit** (`Edit Academic Year`) icon on the year row.
2. Update **`Academic Year Label *`** if needed.
3. Toggle **`Status`** between **`Active`** and **`Completed`**.
4. Click **`Save Changes`**.

### 5.4 Validation Rules, Constraints & Troubleshooting

| Validation / Issue | Exact Message / Rule | Resolution |
| :--- | :--- | :--- |
| Blank year label on Edit | `'Academic year label is required'` | Provide a non-empty label such as `2026 - 2027`. |
| Missing year or batch name | `'Academic Year and Batch Name are required'` | Select an academic year and enter a batch name. |
| Blank batch name on Edit | `'Batch name is required'` | Enter a valid batch name. |
| Need more sections in existing batch | `Edit Batch` does not edit `total_sections`. | Click **`+ Section`** on the batch row or go to **Academic → `Sections`**. |
| Nested batch rows seem missing | Years accordion paginates nested batches at **5 per page**. | Use the pagination controls inside the expanded year row or switch to **`All Batches`**. |

---

## 6. Academic Tab 2: Departments (`?tab=departments`)

### 6.1 Route, Sidebar Path & Access

| Attribute | Value |
| :--- | :--- |
| **Route** | `/institution/academic?tab=departments` |
| **Sidebar Path** | `Academic` → `Departments` |
| **Required Role** | `institution_admin` |

### 6.2 Complete UI & Options Reference Table

#### KPI Cards, Filter Bar & Table

| Element | Exact Label / Options | Default / Pagination | Behavior |
| :--- | :--- | :--- | :--- |
| **KPI Cards (3)** | `Total Departments`, `Students Enrolled`, `Total Subjects` | Live counts | Summary metrics for departments. |
| **Filter Tabs** | `All Departments (N)`, `Active (N)`, `Inactive (N)` | `All Departments` | Switches status filter. |
| **Search Box** | `Search departments...` | Empty | Filters by department name/code. |
| **Export Button** | `Export` | — | Downloads **`departments.csv`** with exact columns: `#`, `Name`, `Code`, `Students`, `Subjects`, `Status`. |
| **Primary CTA** | `+ Add Department` | — | Opens `Add Department` 3-step drawer. |
| **Table Columns** | `#`, `Department Name`, `Code`, `Students`, `Subjects`, `Status`, `Actions` | **`10`** rows per page (`usePagination(filteredDepartments, 10)`) | Row actions: **`Edit Department`**, **`Delete Department`**. |

#### Drawer 2 — `Add Department` / `Edit Department` (3-Step Wizard)

| Step | Field Label | Input Type / Options | Required | Default | Validation / Notes |
| :--- | :--- | :--- | :---: | :--- | :--- |
| **Step 1: `Department Details`** | `Department Name *` | Text input (`e.g. Computer Science & Engineering`) | Yes | `''` | Validation: `'Department name is required'`. |
| **Step 1: `Department Details`** | `Short Code *` | Text input (`e.g. CSE`, helper: `2-10 characters`) | Visually marked `*` | `''` | **Note:** submit handler only checks `name.trim()`; always enter a clean short code anyway. |
| **Step 1: `Department Details`** | `Description` | Textarea (`maxLength={250}`) with live `X/250` counter | No | `''` | Optional overview text. |
| **Step 2: `Additional Settings`** | `Status` | `Active` \| `Inactive` | Yes | `true` (`Active`) | Controls whether department is active. |
| **Step 2: `Additional Settings`** | `Color Theme` | Swatch picker (`DEPT_COLORS`: `#7c3aed`, `#2563eb`, `#10b981`, `#f59e0b`, `#ec4899`, `#ef4444`, `#7c3aed`, `#64748b`) | No | `'#7c3aed'` | Note: `#7c3aed` appears twice in the swatch array in source code. |
| **Step 3: `Review & Create`** | Preview card + CTA | `Create Department` (new) / `Save Changes` (edit) | — | — | Commits record and invalidates caches. |

### 6.3 Detailed Step-by-Step "How to Use" Workflows

#### Creating a Department
1. Go to **Sidebar → `Academic` → `Departments`** (`/institution/academic?tab=departments`).
2. Click **`+ Add Department`**.
3. On **Step 1 (`Department Details`)**, enter **`Department Name *`**, **`Short Code *`** (2–10 characters, e.g., `CSE`), and optional **`Description`** (max 250 chars). Click **`Next →`**.
4. On **Step 2 (`Additional Settings`)**, choose **`Active`** or **`Inactive`** and select a **`Color Theme`** swatch. Click **`Next →`**.
5. On **Step 3 (`Review & Create`)**, check the preview card and click **`Create Department`**.

#### Exporting Departments to CSV
1. Apply any tab filter (`All Departments`, `Active`, `Inactive`) or search query.
2. Click **`Export`** to download **`departments.csv`** (`#`, `Name`, `Code`, `Students`, `Subjects`, `Status`).

### 6.4 Validation Rules, Constraints & Troubleshooting

| Validation / Issue | Exact Message / Rule | Resolution |
| :--- | :--- | :--- |
| Empty department name | `'Department name is required'` | Enter a non-empty department name. |
| Deletion blocked | `'Cannot delete department with assigned users/subjects.'` | Reassign or remove linked users and subjects before deleting the department (or mark it **`Inactive`** via `Edit Department` instead). |

---

## 7. Academic Tab 3: Sections (`?tab=sections`)

### 7.1 Route, Sidebar Path & Access

| Attribute | Value |
| :--- | :--- |
| **Route** | `/institution/academic?tab=sections` |
| **Sidebar Path** | `Academic` → `Sections` |
| **Required Role** | `institution_admin` |

### 7.2 Complete UI & Options Reference Table

#### KPI Cards, Filters & Table

| Element | Exact Label / Options | Default / Pagination | Behavior |
| :--- | :--- | :--- | :--- |
| **KPI Cards (4)** | `Total Sections`, `Enrolled Students`, `Departments`, `Active Batches` | Live counts | Summary metrics across sections. |
| **Batch Filter** | `All Batches` + list of batches | `All Batches` | Filters sections by parent batch. |
| **Year Filter** | `All Years` + list of academic years | `All Years` | Filters sections by academic year. |
| **Status Filter** | `All Statuses`, `Active`, `Inactive` | `All Statuses` | Filters by section active state. |
| **Search Box** | `Search sections...` | Empty | Filters displayed sections. |
| **Primary CTA** | `+ Add Section` | — | Opens `Add New Section` 3-step drawer. |
| **Table Columns** | `Section Name`, `Department / Batch`, `Year`, `Students`, `Status`, `Actions` | Manual **`SECTIONS_PER_PAGE = 8`** rows/page | Row actions: **`Edit Section`**, **`Manage`** (jumps straight to `?tab=enroll` with this section pre-selected!), **`Delete Section`**. |

#### Drawer 3 — `Add New Section` / `Edit Section` (3-Step Wizard)

| Step | Field Label | Input Type / Options | Required | Default | Validation / Notes |
| :--- | :--- | :--- | :---: | :--- | :--- |
| **Step 1: `Section Details`** | `Department / Batch *` | Select dropdown of batches | Yes | `batches[0]?.id ?? ''` | Validation: `'Batch and Section Name are required'`. |
| **Step 1: `Section Details`** | `Section Name *` | Text input (`e.g. Section A or A`) | Yes | `'Section A'` | Required. |
| **Step 1: `Section Details`** | `Section Code (optional)` | Text input (`e.g. A, B, C`) | No | `'A'` | Short display badge code. |
| **Step 2: `Academic Details`** | `Academic Year *` | Select dropdown of academic years | Yes (visual) | `years[0]?.id ?? ''` | **Important Caveat:** stored in form state and shown in Review, but `createSection`/`updateSection` payload sends `batch_id`, `name`, `section_code`, `max_students`, and `is_active` only (the year is derived from the parent `batch_id`). |
| **Step 2: `Academic Details`** | `Max Students (optional)` | Number input | No | `60` | Section capacity indicator used in `Enroll & Assign`. |
| **Step 2: `Academic Details`** | `Status` | `Active` \| `Inactive` | Yes | `true` (`Active`) | Controls section availability. |
| **Step 3: `Review`** | Summary + CTA | `Create Section` / `Save Changes` | — | — | Saves section and invalidates caches. |

### 7.3 Detailed Step-by-Step "How to Use" Workflows

#### Creating a New Section
1. Navigate to **Sidebar → `Academic` → `Sections`** (`/institution/academic?tab=sections`).
2. Click **`+ Add Section`**.
3. On **Step 1 (`Section Details`)**, pick **`Department / Batch *`**, set **`Section Name *`** (e.g., `Section C`), and set **`Section Code (optional)`** (e.g., `C`). Click **`Next →`**.
4. On **Step 2 (`Academic Details`)**, select **`Academic Year *`**, enter **`Max Students (optional)`** (default `60`), and choose **`Active`** or **`Inactive`**. Click **`Next →`**.
5. On **Step 3 (`Review`)**, verify details and click **`Create Section`**.

#### Jumping Straight to Enrollment for a Section
1. In the Sections table, locate the desired section (use Batch, Year, Status, or Search filters if needed).
2. Click **`Manage`** in the row's **Actions** column. You will be taken straight to **Tab 5 (`Enroll & Assign`)** with that section pre-selected.

### 7.4 Validation Rules, Constraints & Troubleshooting

| Validation / Issue | Exact Message / Rule | Resolution |
| :--- | :--- | :--- |
| Missing batch or section name | `'Batch and Section Name are required'` | Ensure a batch exists first (`Years & Batches`), select it, and enter a section name. |
| Changing `Academic Year *` in drawer has no effect on year column | Payload derives year from parent `batch_id`. | To move a section to a different academic year, assign it to a batch belonging to that year. |
| Deletion blocked | `'Cannot delete section with enrolled students or subjects.'` | Remove enrolled students and subject assignments first, or set status to **`Inactive`**. |

---

## 8. Academic Tab 4: Subjects (`?tab=subjects`)

### 8.1 Route, Sidebar Path & Access

| Attribute | Value |
| :--- | :--- |
| **Route** | `/institution/academic?tab=subjects` |
| **Sidebar Path** | `Academic` → `Subjects` |
| **Required Role** | `institution_admin` |

### 8.2 Complete UI & Options Reference Table

#### KPI Cards, Filter Bar & Table

| Element | Exact Label / Options | Default / Pagination | Behavior |
| :--- | :--- | :--- | :--- |
| **KPI Cards (4)** | `Total Subjects`, `Enrolled Students`, `Departments`, `Active Batches` | Live counts | Summary metrics. |
| **Filter Tabs** | `All Subjects (N)`, `Active (N)`, `Inactive (N)` | `All Subjects` | Filters by active status. |
| **Search Box** | `Search by name or code…` | Empty | Filters by subject name or code. |
| **Department Dropdown** | `All Departments` + list of departments | `All Departments` | Filters by owning department. |
| **Export Button** | `Export` | — | Downloads **`subjects.csv`** with exact columns: `#`, `Subject Name`, `Code`, `Department`, `Total Marks`, `Status`. |
| **Primary CTA** | `+ Add Subject` | — | Opens `Add New Subject` 3-step drawer. |
| **Table Columns** | `Subject` (with 3D icon), `Code`, `Department`, `Assigned Sections` (up to 3 `Sec X` badges + `+N more` tooltip), `Total Marks`, `Status`, `Actions` | Manual **`SUBJECTS_PER_PAGE = 8`** rows/page | Row actions: **`Assign`**, **`Edit Subject`**, **`Delete Subject`**. |

#### Drawer 4 — `Add New Subject` / `Edit Subject` (3-Step Wizard)

| Step | Field Label | Input Type / Options | Required | Default | Validation / Notes |
| :--- | :--- | :--- | :---: | :--- | :--- |
| **Step 1: `Subject Details`** | `Subject Name *` | Text input | Yes | `''` | Validation: `'Subject name and code are required'`. |
| **Step 1: `Subject Details`** | `Subject Code *` | Text input | Yes | `''` | Required. |
| **Step 1: `Subject Details`** | `Department *` | Select dropdown | Yes | `departments[0]?.id \|\| ''` | Assigns owning department. |
| **Step 1: `Subject Details`** | `Description` | Textarea (`maxLength={300}`) with `X/300` counter | No | `''` | Optional syllabus summary. |
| **Step 2: `Academic Settings`** | `Total Marks *` | Number input | Yes | `100` | Default maximum marks. |
| **Step 2: `Academic Settings`** | `Subject Type` | Options: `Theory`, `Practical` (displayed as **`Practical / Lab`**), `Elective` | No | `'Theory'` | Used for visual metadata & lab classification. |
| **Step 2: `Academic Settings`** | `Status` | `Active` \| `Inactive` | Yes | `true` (`Active`) | Controls subject availability. |
| **Step 2: `Academic Settings`** | `Subject 3D Icon` | `SubjectIconPicker` | No | `'datastruct'` | Visual icon shown in table and previews. |
| **Step 2: `Academic Settings`** | `Accent Color` | Swatch picker | No | `'#7c3aed'` | Visual accent color. |
| **Step 3: `Review & Create`** | Preview card + CTA | `Create Subject` / `Save Changes` | — | — | Saves subject and invalidates caches. |

#### Modal — `Assign Subject to Sections` (Width: `520px`, opened by row **`Assign`** button)

| Field Label | Input Type / Options | Required | Behavior / Validation |
| :--- | :--- | :---: | :--- |
| **Subject Summary Card** | Read-only display | — | Shows the selected subject name/code/marks. |
| `Lead Instructor *` | Select dropdown of instructors | Yes | Submit button disabled if no instructor is selected. |
| `Academic Year` | `All Years` + list of years | No | Filters the `Batch / Class` and section checklist below. |
| `Batch / Class` | `All Batches` + filtered batches | No | Narrow down target sections. |
| `Target Sections (N selected)` | Checklist + **`Toggle All Available`** button | Yes (at least 1) | Pre-selects unassigned sections automatically. Already-assigned sections display **`✓ Already Assigned ({instructor_name})`** and are **disabled** to prevent duplicate assignments. |
| **Submit Button** | `Assign to N Section(s)` | — | Disabled when loading, no instructor selected, or 0 sections selected. |

### 8.3 Detailed Step-by-Step "How to Use" Workflows

#### Creating a Subject
1. Go to **Sidebar → `Academic` → `Subjects`** (`/institution/academic?tab=subjects`).
2. Click **`+ Add Subject`**.
3. On **Step 1 (`Subject Details`)**, fill **`Subject Name *`**, **`Subject Code *`**, **`Department *`**, and optional **`Description`** (max 300 chars). Click **`Next →`**.
4. On **Step 2 (`Academic Settings`)**, set **`Total Marks *`** (default `100`), **`Subject Type`** (`Theory`, `Practical / Lab`, or `Elective`), **`Status`**, **`Subject 3D Icon`**, and **`Accent Color`**. Click **`Next →`**.
5. On **Step 3 (`Review & Create`)**, verify the preview card and click **`Create Subject`**.

#### Bulk-Assigning One Subject to Multiple Sections
1. In the Subjects table, click **`Assign`** on the target subject row to open the **`Assign Subject to Sections`** modal (`520px`).
2. Choose **`Lead Instructor *`**.
3. Optionally filter by **`Academic Year`** and **`Batch / Class`**.
4. Review **`Target Sections (N selected)`**. Already-assigned sections are disabled and marked `✓ Already Assigned ({instructor_name})`. Use **`Toggle All Available`** to select or clear all unassigned sections at once.
5. Click **`Assign to N Section(s)`**.

### 8.4 Validation Rules, Constraints & Troubleshooting

| Validation / Issue | Exact Message / Rule | Resolution |
| :--- | :--- | :--- |
| Missing name or code | `'Subject name and code are required'` | Enter both fields on Step 1 before advancing/saving. |
| Section checkbox disabled in `Assign Subject to Sections` | Already assigned (`✓ Already Assigned ({instructor_name})`). | To change the instructor on an already-assigned section, go to **Tab 5 (`Enroll & Assign`)** and use the inline instructor selector in `Current Assignments`. |
| Deletion blocked | `'Cannot delete subject with active assignments or labs.'` | Unassign the subject from all sections/labs first, or set status to **`Inactive`**. |

---

## 9. Academic Tab 5: Enroll & Assign (`?tab=enroll`)

### 9.1 Route, Sidebar Path & Access

| Attribute | Value |
| :--- | :--- |
| **Route** | `/institution/academic?tab=enroll` |
| **Sidebar Path** | `Academic` → `Enroll & Assign` *(also reachable via `Manage` on any row in Tab 3 `Sections`)* |
| **Required Role** | `institution_admin` |
| **Lazy Loading** | Triggers student roster fetch only when this tab is active (`staleTime: 60s`). |

### 9.2 Complete UI & Options Reference Table

#### Header & 4-Card Cascading Context Strip

| Element | Exact Label / Behavior | Notes |
| :--- | :--- | :--- |
| **Header Action Button** | `View Structure` | Switches back to `?tab=years`. |
| **Card 1** | `1. Academic Year` | Filters downstream batches. |
| **Card 2** | `2. Department` | Filters downstream batches alongside Year. |
| **Card 3** | `3. Batch` | Strictly filtered by selected Year + Department. |
| **Card 4** | `4. Section` | Strictly filtered by selected Batch. Displays capacity line: **`X student(s) • Max Y`**. |

#### Left Column — `1. Enroll Students`

| Element | Exact Label / Options | Default / Pagination | Validation / Behavior |
| :--- | :--- | :--- | :--- |
| **Filter Tabs** | `All (N)`, `Enrolled (N)`, `Not Enrolled (N)` | `All` | Filters student table by enrollment state in the currently selected section. |
| **Search Box** | `Search by name or roll no...` | Empty | Matches student **`name`**, **`email`**, and **`roll_number`**. |
| **Table Columns** | Select-all-filtered checkbox, `#`, `Student` (avatar initials, name, email), `Roll No.`, `Status` (`Enrolled` / `Not Enrolled`) | Manual **`STUDENTS_PER_PAGE = 6`** rows/page | Allows bulk checkbox selection across filtered rows. |
| **Footer** | `N students selected` + **`Enroll Selected Students`** button | Disabled when `0` selected | Validation messages: `'Please select a section first.'` / `'Please select at least one student from the table.'`. |

#### Right Column — `2. Assign Subject & Instructor`

| Element | Exact Label / Options | Default / Validation | Behavior |
| :--- | :--- | :--- | :--- |
| **Scope Toggle** | `Current Section (Sec X)` \| `Multiple Sections (N)` | Current Section | Switching to **`Multiple Sections (N)`** reveals selectable section chips with **`Select All`** / **`Deselect All`** actions. |
| **`Subject *`** | Select dropdown | Empty | Renders live preview card showing subject **code**, **Max Marks**, and **Type**. |
| **`Instructor *`** | Select dropdown | Empty | Renders live preview card showing instructor **initials**, **name**, **email**, and **Dept**. |
| **Submit Button** | `Assign to Selected Section` / `Assign to N Section(s)` | Disabled when loading, missing subject/instructor, or 0 batch sections | Creates section-subject-instructor assignment(s). |

#### Bottom Card — `Current Assignments for Section X`

| Element | Exact Label / Options | Pagination / Export | Behavior |
| :--- | :--- | :--- | :--- |
| **Copy Button** | `Copy from another section` | — | Opens **`Copy Subject Assignments`** modal (`480px`). |
| **Search Box** | `Search subjects or instructors...` | Empty | Filters current assignment rows. |
| **Export Button** | `Export` | — | Downloads **`section_assignments.csv`** with exact columns: `#`, `Subject`, `Code`, `Instructor`, `Email`. |
| **Table Columns** | `#`, `Subject`, `Code`, `Instructor`, `Students Enrolled`, `Actions` | **`10`** rows/page (`usePagination(filteredAssignments, 10)`) | Row actions: **inline instructor reassignment `<select>`** + **`Remove Assignment`** trash icon. |

#### Modal — `Copy Subject Assignments` (Width: `480px`)

| Field Label | Input Type / Options | Required | Behavior / Notes |
| :--- | :--- | :---: | :--- |
| `Source Section (Copy from) *` | Select dropdown (only sections with **`>= 1` assignment**) | Yes | Displays preview badges of the source section's assigned subjects. |
| `Target Section(s) to apply curriculum (N selected) *` | Checkboxes (excludes the selected source section) | Yes (`>= 1`) | Select one or more destination sections. |
| **Submit Button** | `Copy to N Section(s)` | — | Copies curriculum assignments; toast reports counts **`created`** and **`skipped`** (existing duplicates are skipped safely). |

### 9.3 Detailed Step-by-Step "How to Use" Workflows

#### Workflow A: Enroll Students into a Section
1. Navigate to **Sidebar → `Academic` → `Enroll & Assign`** (`/institution/academic?tab=enroll`).
2. Select **`1. Academic Year`** → **`2. Department`** → **`3. Batch`** → **`4. Section`**.
3. In **`1. Enroll Students`** (left column), optionally click **`Not Enrolled (N)`** to hide already-enrolled students.
4. Use **`Search by name or roll no...`** (matches name, email, or roll number) to narrow down the list.
5. Check individual students (or use the header select-all-filtered checkbox).
6. Confirm the count in the footer (`N students selected`) and click **`Enroll Selected Students`**.

#### Workflow B: Assign a Subject & Instructor to One or Multiple Sections
1. With the context strip selected, go to **`2. Assign Subject & Instructor`** (right column).
2. Choose scope: **`Current Section (Sec X)`** for a single section, **or** **`Multiple Sections (N)`** to select multiple section chips (use **`Select All`** / **`Deselect All`** as needed).
3. Select **`Subject *`** and verify its live preview (code, Max Marks, Type).
4. Select **`Instructor *`** and verify their live preview (initials, name, email, Dept).
5. Click **`Assign to Selected Section`** (or **`Assign to N Section(s)`**).

#### Workflow C: Reassign an Instructor or Remove an Assignment
1. Scroll to **`Current Assignments for Section X`**.
2. To **reassign** the instructor for a subject, open the inline instructor **`<select>`** dropdown in that row's **Actions** column and pick the new instructor.
3. To **remove** an assignment, click the **`Remove Assignment`** trash icon in that row.

#### Workflow D: Copy an Entire Curriculum from One Section to Another
1. In **`Current Assignments for Section X`**, click **`Copy from another section`**.
2. Choose **`Source Section (Copy from) *`** (only sections that already have at least 1 assignment appear here).
3. Inspect the preview badges of subjects that will be copied.
4. Check one or more **`Target Section(s) to apply curriculum (N selected) *`**.
5. Click **`Copy to N Section(s)`**. Review the toast notification showing how many assignments were **`created`** vs **`skipped`**.

### 9.4 Validation Rules, Constraints & Troubleshooting

| Validation / Issue | Exact Message / Rule | Resolution |
| :--- | :--- | :--- |
| Trying to enroll without selecting a section | `'Please select a section first.'` | Pick all 4 cascading context dropdowns (`Year` → `Department` → `Batch` → `Section`). |
| Clicking enroll with no rows checked | `'Please select at least one student from the table.'` | Select at least one checkbox in the student table. |
| Removal blocked | `'Cannot remove active session assignment.'` | Complete, cancel, or reassign active lab sessions using that assignment first. |
| Source section missing from `Copy from another section` | Dropdown filters to sections with `>= 1` assignment only. | Assign at least one subject to the source section first. |
| Only 6 students visible at a time | Intentional `STUDENTS_PER_PAGE = 6` pagination. | Use the pagination controls below the left table or search by name/email/roll number. |

---

## 10. Cross-Referenced Workflows: Timetables, Rollover/Archiving & Bulk Import

To keep this manual strictly truthful to what is implemented on `/institution/academic`:

| Requested Concept | Actual Location in NexLab | How to Perform It |
| :--- | :--- | :--- |
| **Timetables & Recurring Lab Schedule Planner** | **Sidebar → `Sessions` → `Planner`** (`/institution/sessions?tab=planner`) | There is **no timetable/schedule tab** on `/institution/academic`. Once sections, subjects, and instructors are assigned on `/institution/academic?tab=enroll`, navigate to **`Sessions` → `Planner`** to build recurring lab schedules and inspect conflicts. |
| **Bulk Import (CSV) for Users** | **Sidebar → `Users`** (`/institution/users`) | There is **no Bulk Import modal** on `/institution/academic`. Use `/institution/users` to bulk-import student and instructor accounts via CSV before enrolling them on `?tab=enroll`. |
| **Term Rollover / Archive Wizard** | **No automated rollover wizard** on `/institution/academic` | Close out a finished term manually: go to **`Academic` → `Years & Batches`**, click **`Edit Academic Year`** on the completed year, set **`Status`** to **`Completed`**, and click **`Save Changes`**. Then click **`Create Academic Year`** to start the new term, create new batches/sections, and use **`Copy Subject Assignments`** (`?tab=enroll`) to clone subject curricula quickly. |

---

## 11. Recommended End-to-End Onboarding Sequence for a New Institution

Follow this exact order to avoid cascading dropdown gaps or missing prerequisites:

1. **Create Departments (`?tab=departments`)** — Add every academic department with name, short code (`2-10 characters`), description, and color theme.
2. **Create Academic Year (`?tab=years`)** — Create the active year (e.g., `2026 - 2027`) with `Status = Active`. Optionally generate your first batch inside Step 2.
3. **Create Batches (`?tab=years`)** — Add remaining batches for each department/program and choose `Total Sections to Generate` (`1`–`10`).
4. **Verify / Fine-Tune Sections (`?tab=sections`)** — Adjust `Section Name`, `Section Code`, and `Max Students` (default `60`) for every section, or add extra sections.
5. **Create Subjects (`?tab=subjects`)** — Add all Theory, Practical / Lab, and Elective subjects with codes, departments, `Total Marks`, icons, and colors.
6. **Bulk-Import Users (`/institution/users`)** — Add or CSV-import all instructors and students (outside the Academic page).
7. **Assign Subjects & Instructors (`?tab=subjects` → `Assign` or `?tab=enroll`)** — Map every subject and lead instructor to its target sections. Use **`Copy Subject Assignments`** (`?tab=enroll`) to replicate curricula across sibling sections in seconds.
8. **Enroll Students (`?tab=enroll`)** — Use the 4-card cascading context strip (`Year` → `Department` → `Batch` → `Section`), filter to `Not Enrolled`, search/select students, and click **`Enroll Selected Students`**.
9. **Build Recurring Lab Schedules (`/institution/sessions?tab=planner`)** — Open **Sessions → `Planner`** to schedule recurring labs against your newly assigned sections and instructors.
10. **Verify on Dashboard (`/institution/dashboard`)** — Confirm `Total Students`, `Total Instructors`, `Total Batches`, `Total Subjects`, and `Live & Scheduled` KPI cards reflect expected numbers.

---

## 12. Implementation Notes & Known Caveats

The following behaviors were observed directly in the frontend source code and are documented here so administrators are not surprised:

- **Unused state in `academic/page.tsx`:** `sectionDeptFilter`, `selectedSectionIds`, and `subjectStatusFilter` exist in code without rendered UI controls. Filter sections by Batch, Year, Status, and Search; filter subjects via the `All Subjects` / `Active` / `Inactive` tabs, Search, and Department dropdown.
- **Department Short Code validation:** `Short Code *` is visually marked required on Step 1 of `Add Department`, but the client validation handler only checks `name.trim()`. Always populate a concise 2–10 character code to keep tables and CSV exports clean.
- **Duplicate Department Color swatch:** `DEPT_COLORS` lists `#7c3aed` twice in the color picker palette.
- **Academic Year status options differ between Create and Edit:** `Create Academic Year` renders `Active` / `Archived` radio cards (with `'upcoming'` present only in the state type definition), while `Edit Academic Year` renders `Active` / `Completed` radio cards.
- **Section `Academic Year *` field:** Selecting a different year inside `Add New Section` / `Edit Section` updates the preview card in Review, but the API payload sends only `batch_id`, `name`, `section_code`, `max_students`, and `is_active`; the section's year is derived from its parent batch.
- **`Edit Batch` section count:** `total_sections` is set only when creating a batch (`Add New Batch` or Year Wizard Step 2) and is not editable in `Edit Batch`.
- **Dashboard `Create Batch` shortcut:** Clicking **`Create Batch`** in Dashboard Quick Actions navigates to `/institution/academic?tab=sections` rather than `?tab=years`. Use **Academic → `Years & Batches`** to create new batches.

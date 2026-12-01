# Platform Admin Manual — Chapter 02: Users, Approvals, Billing & Certificates

This chapter provides a complete, option-by-option, click-by-click operational guide for NexLab **Platform Administrators** covering global user management, the User-360 console, dual-admin access approvals, billing and plans, and the certificate registry. Every label, dropdown option, validation rule, confirmation dialog, and workflow below reflects the exact live admin interface.

## Pages Covered in This Chapter

| Section | Route | Sidebar Path | Purpose |
| :--- | :--- | :--- | :--- |
| 1 | `/admin/users` | **Users** | Global user directory, segmentation, bulk actions, account creation, and CSV exports |
| 2 | `/admin/users/admins`, `/admin/users/instructors`, `/admin/users/students`, `/admin/users/import` | *(Direct URL only)* | Legacy redirect routes that automatically route to `/admin/users` |
| 3 | `/admin/users/[userId]` | **Users → [Select user / 360°]** | User-360 profile, audit trail, subscription override, audited impersonation, XP/badges, and moderation |
| 4 | `/admin/approvals` | **Access Approvals** | Unified queue for plan upgrades, direct Pro requests, dual-admin role/tenant changes, onboarding, and custom environments |
| 5 | `/admin/billing` | **Billing & Plans** | Plan catalog, learner subscriptions, upgrade requests, global invoices/trials, and payment gateway configuration |
| 6 | `/admin/certificates` | **Certificates** | Issued credential registry, verification links, reissue/revocation, and reusable certificate templates |

---

## 1. Global Users Directory (`/admin/users`)

### 1.1 Route, Sidebar Path & Access
- **Route:** `/admin/users`
- **Sidebar Path:** **Users** (`activePage="Users"`)
- **Access:** Platform Administrators only.
- **Page Heading:** `Users` — subtitle: `Global directory across institutions and direct platform learners. {total} total matching accounts.`

### 1.2 Complete UI & Options Reference Table

#### Header Action Buttons

| Control | Exact Label | Default / State | Behavior & Notes |
| :--- | :--- | :--- | :--- |
| Button | `Export CSV` | Enabled | Requests a full server-side export (`/admin/analytics/export?report=users`) and downloads `nexlab-users.csv`. If the server export fails, automatically falls back to exporting the currently loaded page as `nexlab-users-page.csv`. |
| Button | `Refresh` | Enabled | Refetches the current filtered directory view. |
| Button | `Add user` | Enabled (Primary) | Opens the **Add user** creation modal (see modal table below). |

#### Segment Tabs (`SEGMENTS`)

Switching any segment tab clears `selectedIds`, resets pagination to page `1`, and (when switching to **Direct Platform Users**) clears the Institution filter dropdown.

| Tab Label | Filter Applied |
| :--- | :--- |
| `All Users` | No role or institution restriction |
| `Direct Platform Users` | `institution_id: 'direct'` (hides the Institution filter dropdown) |
| `Students` | `role: 'student'` |
| `Instructors` | `role: 'instructor'` |
| `Institution Admins` | `role: 'institution_admin'` |
| `Platform Admins` | `role: 'platform_admin'` |

#### Filter & Search Bar

| Control | Label / Placeholder | Options / Values | Default | Behavior |
| :--- | :--- | :--- | :--- | :--- |
| Search Input | `Search name or email…` | Free text + clear `X` button | Empty | Debounced **300 ms**; matches user name or email. |
| Dropdown | Institution filter *(hidden on `Direct Platform Users` tab)* | `All institutions`, `Direct (no institution)`, plus every institution loaded from the directory | `All institutions` | Filters users by tenant or direct learner status. |
| Dropdown | Status filter | `Any status`, `active`, `inactive`, `suspended`, `pending deletion` (`pending_deletion`) | `Any status` | Filters accounts by lifecycle status. |

#### Bulk Selection Bar *(visible only when ≥ 1 user checkbox is selected)*

| Button | Exact Label | Behavior |
| :--- | :--- | :--- |
| Bulk Action | `Bulk Activate` | Opens confirm dialog: `Activate {n} selected user(s)?`. Activates all selected users. |
| Bulk Action | `Bulk Suspend` | Excludes `platform_admin` accounts and users already `suspended`. Opens danger confirm dialog: `Suspend {n} selected user(s)?` with audited reason `'Bulk administrative suspension'`. |
| Bulk Action | `Export selected CSV` | Downloads a CSV of only the selected rows named `nexlab-users-selected-{n}.csv`. |
| Clear | `Clear selection` | Unchecks all selected rows and hides the bulk bar. |

#### Directory Table Columns & Mobile Cards

| Column | Display / Content | Notes |
| :--- | :--- | :--- |
| Checkbox | `Select all visible users` (header) / row checkbox | Toggles selection for bulk actions. |
| `User` | Full name & email | Clicking the row navigates to `/admin/users/{id}`. |
| `Role` | Role badge | Displays account role (`student`, `instructor`, `institution_admin`, `platform_admin`, `platform_user`). |
| `Tenant / Direct` | Institution name or `Direct` | Shows tenant ownership. |
| `Plan` | `Pro` (if plan key includes `pro`, `plus`, or `enterprise`) or `Free` | Shown only for direct, non-`platform_admin` accounts. |
| `Status` | `● Active`, `● Inactive`, `● Suspended`, `● Pending deletion` | Color-coded status pill. |
| `Joined` | Account creation date | Formatted date string. |
| `Actions` | `360°` button + Overflow menu (`⋯` / `MoreHorizontal`) | Overflow menu is **hidden** for `platform_admin` accounts. |

#### Row Action Menu (`⋯` Overflow — non-Platform Admin rows only)

| Action Label | Visibility | Behavior |
| :--- | :--- | :--- |
| `360°` *(inline button, tooltip `View User-360`)* | All rows | Navigates to `/admin/users/{userId}`. |
| `Reset Password` | Non-`platform_admin` | Opens the **Reset password** modal. |
| `Force Logout` | Non-`platform_admin` | Opens the **Force logout** modal. |
| `Activate User` | Shown when status is `suspended` or `inactive` | Reactivates the account. |
| `Suspend User` | Shown when status is not `suspended`/`inactive` | Opens the **Suspend account** modal. |

#### Pagination

- Component: `TablePagination` (`itemLabel="users"`)
- Default page size: **`20`**
- Options: **`10`**, **`20`**, **`50`**

#### Modals & Form Fields on `/admin/users`

| Modal | Field Label / Element | Type & Default | Validation / Behavior |
| :--- | :--- | :--- | :--- |
| **Add user** | `Full name` | Text input (empty) | Required. |
| **Add user** | `Email` | Email input (empty) | Required; trimmed on submit. |
| **Add user** | `Role` | Select: `Student` (`student`), `Instructor` (`instructor`), `Institution admin` (`institution_admin`), `Direct platform user` (`platform_user`) | Default: `student`. Selecting `Direct platform user` clears and hides the Institution field. |
| **Add user** | `Institution` *(hidden for `platform_user`)* | Select: `Select an active institution` + all **active** institutions (`{name} ({code})`) | Required for all roles except `platform_user`. Error toast if omitted: `Select an institution for this account.` |
| **Add user** | Submit / Cancel | `Create account` / `Cancel` | Generates a unique one-time temporary password; opens **User created** modal. |
| **User created** | `Email` & `One-time password` | Read-only display + Copy button | Copies `Email: {email}\nTemporary password: {temp_password}`. Subtitle warns: `Password change is required on first login.` Button: `Done`. |
| **Suspend account** | `Reason (required, audited)` | Textarea (3 rows, placeholder `Why is this account being suspended?`) | **Required.** Button `Suspend user` stays disabled until non-empty. |
| **Suspend account** | `Lift automatically at (optional)` | `datetime-local` input | Optional; converted to ISO timestamp when submitted. |
| **Suspend account** | Submit / Cancel | `Suspend user` (Danger) / `Cancel` | Blocks login and revokes live sessions. |
| **Reset password** *(Step 1)* | Confirmation text | Shows user name & email | Buttons: `Cancel`, `Issue temp password`. |
| **Temporary password issued** *(Step 2)* | One-time password code block + Copy button | Read-only display | Subtitle: `Shown once — copy and share it securely with {full_name}.` Button: `Done`. |
| **Force logout** | Confirmation text | `End every active session for {full_name}? They can sign back in with their password.` | Buttons: `Cancel`, `Force logout`. |

### 1.3 Detailed Step-by-Step "How to Use" Workflows

#### A. Filter, Search, and Export Users
1. Navigate to **Users** (`/admin/users`).
2. Click a segment tab (e.g., `Instructors` or `Direct Platform Users`) to narrow the directory.
3. Type a name or email in `Search name or email…` and wait ~0.3 seconds for automatic filtering (click `X` to clear).
4. Choose an option in the Institution dropdown (when visible) and/or Status dropdown (`active`, `inactive`, `suspended`, `pending deletion`).
5. Adjust rows per page at the bottom (`10`, `20`, or `50`).
6. Click `Export CSV` in the top-right header to download the full `nexlab-users.csv` report.

#### B. Create a New User Account
1. Click `Add user` in the top-right header.
2. Enter the user's `Full name` and `Email`.
3. Select the `Role` (`Student`, `Instructor`, `Institution admin`, or `Direct platform user`).
4. If you selected any role other than `Direct platform user`, choose an active tenant from the `Institution` dropdown.
5. Click `Create account`.
6. In the **User created** modal, click the Copy icon to copy the email and one-time temporary password, share it securely with the user (they will be forced to change it on first login), and click `Done`.

#### C. Suspend a Single Account
1. Locate the user in the table (must not be a `platform_admin`).
2. Click the `⋯` overflow menu on their row and select `Suspend User`.
3. In the **Suspend account** modal, enter an audit reason in `Reason (required, audited)`.
4. Optionally pick a date/time in `Lift automatically at (optional)` to auto-restore access later.
5. Click `Suspend user`. Active sessions are immediately revoked and login is blocked.

#### D. Reset a User's Password or Force Logout
1. Click the `⋯` overflow menu on a non-`platform_admin` row.
2. **For password reset:** Click `Reset Password` → `Issue temp password` → click the Copy icon next to the one-time password → share securely → click `Done`.
3. **For force logout:** Click `Force Logout` → confirm by clicking `Force logout` in the modal.

#### E. Perform Bulk Operations
1. Check the checkbox next to one or more users (or the header checkbox `Select all visible users`).
2. In the Bulk Selection Bar that appears:
   - Click `Bulk Activate` → confirm `Activate {n} selected user(s)?`.
   - Click `Bulk Suspend` → confirm `Suspend {n} selected user(s)?` (Platform Admins and already-suspended accounts are automatically excluded).
   - Click `Export selected CSV` to download `nexlab-users-selected-{n}.csv`.
3. Click `Clear selection` when finished.

### 1.4 Safety Guards, Confirmation Dialogs & Troubleshooting

| Guard / Issue | Behavior / Cause | Resolution |
| :--- | :--- | :--- |
| Overflow menu missing | Target account has role `platform_admin`. | Platform Admin accounts are protected from inline suspension, password reset, and force logout. |
| `Create account` blocked with toast | `Select an institution for this account.` | Choose an active institution, or switch `Role` to `Direct platform user`. |
| Temporary password lost after closing modal | Passwords are shown **once** for security. | Run `Reset Password` again to generate a fresh one-time password. |
| CSV downloaded as `nexlab-users-page.csv` | Server-side `/admin/analytics/export?report=users` failed, triggering client fallback. | Retry `Export CSV` or narrow filters and use `Export selected CSV`. |
| `Suspend user` button disabled | `Reason (required, audited)` field is empty. | Enter a concise audit justification. |

---

## 2. Legacy User Sub-Routes (`/admin/users/admins`, `/instructors`, `/students`, `/import`)

### 2.1 Route, Sidebar Path & Access
All four legacy sub-routes are **not standalone screens**. Each executes an immediate client-side redirect (`router.replace('/admin/users')`) when visited directly:

| Sub-Route | Source Behavior | Reason & Current Equivalent |
| :--- | :--- | :--- |
| `/admin/users/admins` | Automatic redirect to `/admin/users` | Replaced by the `Platform Admins` and `Institution Admins` segment tabs on `/admin/users`. |
| `/admin/users/instructors` | Automatic redirect to `/admin/users` | Replaced by the `Instructors` segment tab on `/admin/users`. |
| `/admin/users/students` | Automatic redirect to `/admin/users` | Replaced by the `Students` segment tab on `/admin/users`. |
| `/admin/users/import` | Automatic redirect to `/admin/users` | Bulk CSV user import is **institution-level** (performed by each Institution Admin with per-row error reporting). Platform Admins use `/admin/users` for search and single-account creation. |

---

## 3. User-360 Profile, Impersonation & Moderation (`/admin/users/[userId]`)

### 3.1 Route, Sidebar Path & Access
- **Route:** `/admin/users/[userId]`
- **Sidebar Path:** **Users** → click any row or its `360°` button
- **Access:** Platform Administrators only.
- **Navigation:** `Back to Users` button returns to `/admin/users`.
- **Slow-Load Safeguard:** If loading exceeds **10 seconds**, a banner appears: `This profile is taking longer than usual to load.` with a `Retry` button.

### 3.2 Complete UI & Options Reference Table

#### Banners & Alerts

| Banner | When Shown | Controls |
| :--- | :--- | :--- |
| Impersonation Active Banner | After starting an audited impersonation session | Displays `Audited read-only session active ({expires_in_minutes}m)` + `End session` button. |
| Suspension Banner | When account is suspended | Displays `Suspended: {reason} · lifts {until}`. |
| One-Time Password Banner | After clicking `Reset password` | Displays `Temp password (shown once):` followed by the temporary password. |
| Pending Password Banner | When `must_change_password` is active | Displays `Password change pending`. |

#### Identity Header Card & Action Buttons

- Displays: avatar initials, `full_name`, role pill, status pill, plan pill (`NexLab Pro`, `Free`, `Institution Managed`), tenant badge (`Direct Learner` or `institution_name`), email, `Joined`, and `Last login`.

| Header Button | Protection / Guard | Confirmation / Modal | Behavior |
| :--- | :--- | :--- | :--- |
| `Activate` / `Suspend` | Disabled for `platform_admin` | `Suspend`: `promptDialog` requiring audited reason | Toggles account suspension; revokes sessions on suspend. |
| `Reset password` | Disabled for `platform_admin` | `confirmDialog` | Revokes active sessions and issues a one-time temporary password shown in a banner. |
| `Force logout` | Disabled for `platform_admin` | `confirmDialog` | Terminates all active user sessions. |
| `Impersonate` | Disabled for `platform_admin` | **Start audited impersonation** modal | Opens a server-audited, read-only session without storing credentials in browser storage. |
| `GDPR Export` | Available | Immediate trigger | Queues a GDPR data export and shows a toast with the expiry date. |

> **Important Note on Role Changes & 2FA:** There is **no direct role-change dropdown** and **no 2FA reset button** on `/admin/users/[userId]`. Role and institution transfers must be submitted through the dual-admin workflow at **Access Approvals** (`/admin/approvals` → `User Role/Tenant Changes`).

#### KPI Strip (4 Cards)

| KPI Card | Metrics Displayed |
| :--- | :--- |
| `XP & Level` | Total XP & level |
| `Streak & Solves` | Current streak & solved problems |
| `AI Usage (30d)` | Tokens used, total calls, and estimated `$cost` (4 decimal places) |
| `Certificates` | Total issued certificates |

#### 4 Tabs on User-360

1. **`Overview & Profile` (`overview`)**
   - **Identity Summary:** `User ID` (with Copy button), `Account Type`, `Current Plan`, `Public Profile` (`Public` / `Hidden`), `Joined`, `Shared Playgrounds`, `Study Plans`.
   - **Activity Timeline (Audit Trail):** Table with columns `Event`, `Source` (`Admin action` / `By user`), `Severity`, `When`.

2. **`Subscription & Plan` (`subscription`)**
   - **Current Subscription** read-only summary card.
   - **Override Subscription** form:

| Field Label | Control & Options | Default / Validation |
| :--- | :--- | :--- |
| `Plan key` | Select: `individual_free`, `individual_pro`, `institution_managed` | Loaded from current subscription |
| `Status` | Select: `active`, `trialing`, `past_due`, `cancelled` | Loaded from current subscription |
| `Billing cycle` | Select: `monthly`, `yearly` | Loaded from current subscription |
| `Custom AI daily calls (blank = default)` | Number input (`min=0`) | Blank uses plan default |
| `Enable auto-renew` | Checkbox | Boolean toggle |
| Submit Button | `Save subscription override` | Applies override immediately |

3. **`Learning Progress & Certificates` (`learning`)**
   - Header controls: link `Certificates registry` → `/admin/certificates`, button `Issue Certificate` (opens Quick Issue Certificate modal).
   - **Course Progress** table: `Course`, `Completion`, `XP`, `Cert Eligible`.
   - **Recent Practice Submissions** table: problem title, `language` (code pill), `status` (`Accepted` green / `Wrong Answer` amber / other red), `passed/total_cases`, `submitted_at`.
   - **Certificates** table: `Course`, `Certificate ID` (clickable link to `/verify/{certificate_id}`).

4. **`Gamification & Moderation` (`moderation`)**

| Card | Field Label / Control | Validation / Behavior |
| :--- | :--- | :--- |
| **Adjust XP** | `XP Delta` (number input, required) | Must be a **non-zero integer**; negative values deduct XP. |
| **Adjust XP** | `Reason (required, audited)` (text input, placeholder `Contest reward, correction, etc.`) | Required; button `Apply XP adjustment` disabled until filled. |
| **Grant / Revoke Badge** | `Badge ID / slug` (text input, placeholder `e.g. streak-30`) | Required to enable buttons. |
| **Grant / Revoke Badge** | `Reason` (text input, placeholder `Optional audit note`) | Optional audit note. |
| **Grant / Revoke Badge** | Buttons: `Grant badge` (Primary) / `Revoke badge` (Danger) | Also displays `Earned Badges ({count})` pill list below. |
| **Moderation Controls** | `Public Leaderboard / Showcase` (`Hide profile` / `Make public`) | Toggles public visibility. |
| **Moderation Controls** | `Shared Playgrounds` (`Unshare all`) | Disabled when `shared_playgrounds_count` is `0`. |

#### Modals on `/admin/users/[userId]`

| Modal | Fields | Validation & Behavior |
| :--- | :--- | :--- |
| **Start audited impersonation** | `Audit reason (required)` textarea (3 rows, placeholder `Support ticket #, bug investigation, etc.`) | Button `Start session` disabled until non-empty. Starts a read-only, server-audited session. |
| **Issue Certificate** | `Course / Credential Title` (text input, placeholder `e.g. Python Mastery`, required); `Track Type` select (`Manual` / `Course` / `Study Plan` / `Contest`) | Button `Issue certificate` disabled until title is non-empty. |

### 3.3 Detailed Step-by-Step "How to Use" Workflows

#### A. Start and End an Audited Impersonation Session
1. Open the user's profile at `/admin/users/[userId]`.
2. Click `Impersonate` in the Identity Header Card.
3. In **Start audited impersonation**, enter a justification in `Audit reason (required)` (e.g., ticket number or bug report ID).
4. Click `Start session`.
5. Confirm the banner reads `Audited read-only session active ({expires_in_minutes}m)`.
6. When finished, click `End session` on the banner.

#### B. Override a User's Subscription
1. Select the `Subscription & Plan` tab.
2. Choose `Plan key`, `Status`, and `Billing cycle`.
3. Optionally enter a numeric override in `Custom AI daily calls (blank = default)`.
4. Toggle `Enable auto-renew` as required.
5. Click `Save subscription override`.

#### C. Issue a Certificate Directly from User-360
1. Select the `Learning Progress & Certificates` tab.
2. Click `Issue Certificate`.
3. Enter `Course / Credential Title` and pick `Track Type` (`Manual`, `Course`, `Study Plan`, or `Contest`).
4. Click `Issue certificate`. The new credential appears in the `Certificates` table with a link to `/verify/{certificate_id}`.

#### D. Adjust XP, Manage Badges, or Moderate Public Visibility
1. Select the `Gamification & Moderation` tab.
2. **Adjust XP:** Enter a positive or negative integer in `XP Delta`, fill `Reason (required, audited)`, and click `Apply XP adjustment`.
3. **Grant or revoke a badge:** Type the `Badge ID / slug`, optionally enter `Reason`, and click `Grant badge` or `Revoke badge`.
4. **Hide profile / unshare playgrounds:** Click `Hide profile` (or `Make public`) under `Public Leaderboard / Showcase`, or click `Unshare all` under `Shared Playgrounds`.

#### E. Request a GDPR Export
1. On the Identity Header Card, click `GDPR Export`.
2. Wait for the confirmation toast showing the download expiry date.

### 3.4 Safety Guards, Confirmation Dialogs & Troubleshooting

| Guard / Issue | Behavior / Cause | Resolution |
| :--- | :--- | :--- |
| Action buttons disabled | Account is a `platform_admin`. | By design; Platform Admin accounts cannot be suspended, impersonated, force-logged-out, or reset here. |
| `Delta must be a non-zero integer.` | `0` or non-integer entered in `XP Delta`. | Enter a positive or negative whole number (e.g., `100` or `-50`). |
| `Unshare all` disabled | User currently has `0` publicly shared playgrounds. | No action needed. |
| Slow-load banner after 10s | Backend profile aggregation timed out or is delayed. | Click `Retry` in the warning banner. |

---

## 4. Access Approvals Hub (`/admin/approvals`)

### 4.1 Route, Sidebar Path & Access
- **Route:** `/admin/approvals`
- **Sidebar Path:** **Access Approvals** (`activePage="Access Approvals"`)
- **Access:** Platform Administrators only.
- **Page Heading:** `Access Approvals` — subtitle: `Review institution plan upgrades, direct user Pro requests, role changes, pending onboarding, and custom environments.`
- **Header Button:** `Refresh` (refetches all approval queues and counts).

### 4.2 Complete UI & Options Reference Table

There are **5 unified tabs**, each displaying a live pending count badge:

| Tab Label | Internal Key | Filter Dropdown Options | Row / Card Actions (for `pending` items) |
| :--- | :--- | :--- | :--- |
| `Institution Plan Upgrades` | `plan` | `Pending (n)`, `Approved (n)`, `Rejected (n)`, `All requests` | `Reject` (optional note), `Approve Only` (optional note), `Approve & Invoice` (optional note; creates `pending` invoice) |
| `Direct User Pro Upgrades` | `individual` | `Pending (n)`, `Approved`, `Rejected`, `All requests` | `Reject` (**required** rejection reason), `Approve` (optional admin note). Shows `current_plan → requested_plan` and `₹amount_inr` if present. |
| `User Role/Tenant Changes` | `access` | `Pending (n)`, `All requests`, `Approved`, `Rejected` | Requester sees `Waiting for another platform admin`. Other Platform Admins see `Reject` (optional note) and `Approve` (danger confirm dialog; signs out active sessions). |
| `Pending Onboarding` | `onboarding` | None | Shows institutions with incomplete checklists (`Pending ({doneCount}/3)`). Button: `Review Onboarding` → `/admin/institutions/{id}`. |
| `Custom Environments` | `environments` | `Pending (n)`, `Approved (n)`, `Rejected (n)`, `All requests` | Shows `display_name`, `name`, `institution_name` / `Platform request`, `requester_name`, `docker_image` (monospace), `pip_packages`, `apt_packages`, `build_status`. Actions: `Reject`, `Approve` (optional review note). |

#### Create Form on `User Role/Tenant Changes` (`Request a role or institution change`)

| Field Label | Control & Options | Validation / Behavior |
| :--- | :--- | :--- |
| `Find user` | Debounced search input (300 ms, min 2 chars) + select dropdown | Excludes `platform_admin` accounts. |
| `Requested role` | Select: `Student`, `Instructor`, `Institution admin` | Target role after approval. |
| `Destination institution` | Select of **active** institutions | Defaults to the first active institution. |
| `Business reason (20–1000 characters)` | Textarea (`maxLength={1000}`) | Minimum **20 characters** trimmed. |
| Submit Button | `Submit for independent approval` | Disabled until `userId`, `toInstitution`, and `reason.trim().length >= 20`. |

### 4.3 Detailed Step-by-Step "How to Use" Workflows

#### A. Approve or Reject an Institution Plan Upgrade
1. Open **Access Approvals** (`/admin/approvals`) → `Institution Plan Upgrades`.
2. Leave the filter at `Pending (n)` (or switch to `Approved`, `Rejected`, `All requests`).
3. For a pending request:
   - Click `Reject` → enter an optional note → confirm.
   - Click `Approve Only` → enter an optional note → upgrades plan without generating an invoice.
   - Click `Approve & Invoice` → enter an optional note → upgrades plan and issues a `pending` invoice.

#### B. Review a Direct User Pro Upgrade Request
1. Switch to `Direct User Pro Upgrades`.
2. Review the user's `current_plan → requested_plan` and `₹` amount.
3. Click `Approve` (optional admin note) or `Reject` (**required** rejection reason).

#### C. Submit & Independently Approve a Role or Tenant Change (Dual-Control)
1. Switch to `User Role/Tenant Changes`.
2. **To submit a request:** Type at least 2 characters in `Find user` and select the target user → pick `Requested role` (`Student`, `Instructor`, or `Institution admin`) → select `Destination institution` → write a `Business reason (20–1000 characters)` → click `Submit for independent approval`.
3. **To review a request (must be a DIFFERENT Platform Admin):** Click `Reject` (optional note) or `Approve` → confirm in the danger dialog. Upon approval, the user's role/tenant updates and all active sessions are signed out, forcing a fresh login.

#### D. Complete Pending Onboarding or Review Custom Environments
1. **Onboarding:** Open `Pending Onboarding` and click `Review Onboarding` on any card (`Pending ({doneCount}/3)`) to jump to `/admin/institutions/{id}`.
2. **Custom Environments:** Open `Custom Environments`, inspect `docker_image`, `pip_packages`, `apt_packages`, and `build_status`, then click `Approve` or `Reject` (optional review note).

### 4.4 Safety Guards, Confirmation Dialogs & Troubleshooting

| Guard / Issue | Behavior / Cause | Resolution |
| :--- | :--- | :--- |
| `Waiting for another platform admin` shown instead of Approve/Reject | You are the admin who created the role/tenant change request (dual-control enforcement). | Ask a second Platform Admin to review it. Attempting self-approval triggers `'A different platform admin must review this request.'` |
| `Submit for independent approval` disabled | Missing user, destination institution, or business reason under 20 characters. | Ensure a user is selected, an active institution is picked, and the reason is 20–1,000 characters. |
| Platform admin role change needed | Platform Admin accounts are excluded from `Find user`. | Warning note explains: platform-admin role changes require out-of-band approval. |
| Direct Pro rejection blocked | Rejection reason is empty. | Enter a required reason before submitting rejection. |

---

## 5. Billing & Plans (`/admin/billing`)

### 5.1 Route, Sidebar Path & Access
- **Route:** `/admin/billing` (supports deep-link query params: `?tab=catalog`, `?tab=users`, `?tab=requests`, `?tab=individual-requests`, `?tab=invoices`, `?tab=gateways`)
- **Sidebar Path:** **Billing & Plans** (`activePage="Billing & Plans"`)
- **Access:** Platform Administrators only.
- **Page Heading:** `Billing & Plans` — subtitle: `Manage plan catalog, revenue metrics, upgrade requests, invoices, trials, and payment gateways`
- **Header Buttons:** `Refresh`, `Create Plan` (Primary — opens the Plan Tier modal using the active `planScope`).

### 5.2 Complete UI & Options Reference Table

#### Revenue & Billing KPI Strip (6 Cards)

| KPI Card | Subtitle / Breakdown |
| :--- | :--- |
| `MRR` | Combined institution + individual MRR; `{billed}/{total} paid inst · ₹{indiv} indiv` |
| `ARR` | `Annualized run rate` (`MRR × 12`) |
| `Collected` | `Paid invoices` |
| `Pending` | `Awaiting settlement` |
| `Overdue` | `{overdue_count} overdue invoices` |
| `Expiring Trials` | `Ending within 14 days` |

#### 5 Workspace Tabs

| Tab Label | Query Param | Key Sub-controls |
| :--- | :--- | :--- |
| `Plan Catalog` | `?tab=catalog` | Segmented toggle: `Institution Plans` / `Direct Individual Plans`. Cards show price, limits, AI quotas, compute specs, up to 6 features, `Edit`, and `Delete` buttons. |
| `User Subscriptions` | `?tab=users` | Search (`Search user name or email…`, 300 ms debounce), segmented toggle (`All Learners`, `Direct Users`, `Inst. Students`), Plan dropdown (`All Plans`, `Basic (Free)`, `Pro`, `Ultimate`), Status dropdown (`All Statuses`, `Active`, `Trialing`, `Cancelled`, `Expired`). Table + mobile cards with `Manage` button. Pagination: fixed `20` per page. |
| `Upgrade Requests` *(with pending count badge)* | `?tab=requests` / `?tab=individual-requests` | Segmented toggle: `Institution Plan Requests` / `Direct Individual Pro Requests`. Status dropdown: `Pending Requests`, `Approved`, `Rejected`, `All`. |
| `Global Invoices & Trials` | `?tab=invoices` | Search (`Search invoice #, institution, or plan…`, 300 ms debounce), Scope dropdown (`All Scopes`, `Institutional`, `Individual`), Status dropdown (`All Statuses`, `Pending Invoices`, `Paid`, `Void`, `Failed`), checkbox `Overdue only`, button `Extend Trial`. Row actions: `Mark Paid` (for `pending`), `Void` (for non-`void`). Pagination: `20` per page. |
| `Payment Gateways` | `?tab=gateways` | Info notice explaining live SDK calls are not executed from the admin console. One card per provider (`stripe`, `razorpay`, `manual`) with `Save` button. |

#### Modals & Form Fields on `/admin/billing`

1. **Create / Edit Plan Tier Modal (`Create New Plan Tier` / `Edit Plan: {name}`)**

| Field Label | Type / Default | Validation / Behavior |
| :--- | :--- | :--- |
| `Plan Name *` | Text input | Required. |
| `Plan Key *` | Text input | Required on create; **disabled** on edit. Regex: `^[a-z0-9][a-z0-9_-]{1,48}$` (2–49 lowercase letters, digits, hyphens, underscores). |
| `Currency` | Text input (default `INR`) | Uppercased on save. |
| `Description` | Text input | Short summary shown on pricing cards. |
| `Monthly Price` | Number (`min=0`, `step=0.01`) | Blank = `Custom`. |
| `Yearly Price (per mo)` | Number (`min=0`, `step=0.01`) | Blank = `Custom`. |
| `Custom Price Label` | Text input (placeholder `e.g. Contact Sales`) | Overrides numeric price display when set. |
| `Students Limit` *(Institution scope only)* | Number (`min=0`) | Blank = Unlimited (`∞`). |
| `Instructors Limit` *(Institution scope only)* | Number (`min=0`) | Blank = Unlimited (`∞`). |
| `Subjects Limit` *(Institution scope only)* | Number (`min=0`) | Blank = Unlimited (`∞`). |
| `AI Daily Calls` | Number (`min=0`, default `50`) | Clamped ≥ 0. |
| `AI Monthly Tokens` | Number (`min=0`, default `500000`) | Clamped ≥ 0. |
| **Compute & Sandbox Allocation** | `CPU Cores / Run` (`min=0.1, step=0.1`), `RAM (MB) / Run` (`min=64, step=64`), `Storage (GB)` (`min=0, step=0.5`), `Exec Timeout (sec)` (`min=1, step=1`), `Max Concurrent Runs` (`min=1, step=1`), `Daily Exec Runs` (`min=1, step=1`) | Blank = platform default. |
| `Features (one per line)` | Textarea (4 rows) | Each non-empty line becomes one feature bullet. |
| Checkboxes | `Public (visible on pricing)` (default `true`), `Active` (default `true`) | Controls visibility and availability. |

2. **Manage User Subscription Modal**

| Field Label | Options / Type | Default |
| :--- | :--- | :--- |
| `Plan Tier` | `Basic (Free)` (`basic`), `Pro` (`pro`), `Ultimate` (`ultimate`) | Row's current plan |
| `Status` | `Active`, `Trialing`, `Cancelled`, `Expired` | Row's current status |
| `Billing Cycle` | `Monthly`, `Yearly` | Row's current cycle |
| `Expires On (optional)` | Date picker | Current expiry date (or blank) |
| `Admin Billing Notes` | Textarea (2 rows, placeholder `e.g. Scholarship grant, promotional comp, or payment reference`) | Existing notes |
| Submit Button | `Save Subscription` | Immediately updates learner subscription |

3. **Approve Plan Upgrade Modal (Institution)**

| Field Label | Options / Type | Default |
| :--- | :--- | :--- |
| `Issue invoice upon approval` | Checkbox | `true` (checked) |
| `Billing Cycle` | `Monthly`, `Yearly` | Mirrors request |
| `Custom Invoice Amount (₹)` *(when invoicing)* | Number (`min=0, step=0.01`, placeholder `Plan default`) | Blank (uses plan default) |
| `Invoice Status` *(when invoicing)* | `Pending`, `Paid` | `Pending` |
| `Due Date` *(when invoicing)* | Date picker | 14 days from today |
| `Review Note (optional)` | Textarea (2 rows) | Empty |
| Submit Button | `Approve & Issue Invoice` (or `Approve Upgrade` if unchecked) | Applies upgrade |

4. **Approve / Reject Individual Pro Request Modal**

| Field Label | Behavior |
| :--- | :--- |
| `Amount INR (optional)` *(Approve mode only)* | Number (`min=0`, placeholder `e.g. 499`) |
| `Admin Note` | Optional when approving; **required** when rejecting. |
| Submit Button | `Approve` (Primary) or `Reject` (Danger, disabled until note non-empty). |

5. **Extend Institution Trial Modal**

| Field Label | Options / Type | Default |
| :--- | :--- | :--- |
| `Institution *` | Select (`{name} ({code})`) | Empty (required) |
| `Days to Extend` | Number (`min=1`, `max=365`) | `14` |
| `Reason (optional)` | Textarea (2 rows) | Empty |
| Submit Button | `Extend Trial` | Sets status to `trialing` and extends end date |

6. **Payment Gateway Cards (`Payment Gateways` Tab)**

| Provider | Fields Shown | Options / Behavior |
| :--- | :--- | :--- |
| All providers | `Accept payments via {display_name}` checkbox, `Currencies` footer, `Save` button | Toggles enabled status. |
| `stripe` / `razorpay` | `Mode` (`Test / Sandbox` / `Live / Production`), `Public Key Hint (masked)`, `Webhook URL` | Stores masked hints and webhook metadata only. |
| `manual` | `Payment Instructions` textarea (4 rows) | Shown on manual invoices (bank transfer / NEFT / RTGS / PO instructions). |

> **Scope Note:** The Billing console does **not** include a Coupons tab or a live Webhook Delivery Log viewer. Gateway cards store metadata and masked key hints only.

### 5.3 Detailed Step-by-Step "How to Use" Workflows

#### A. Create or Edit a Plan Tier
1. Open **Billing & Plans** (`/admin/billing`) → `Plan Catalog`.
2. Toggle `Institution Plans` or `Direct Individual Plans` to pick the scope.
3. Click `Create Plan` (or `Edit` on an existing plan card).
4. Fill in `Plan Name *`, `Plan Key *` (create only), pricing, limits, AI quotas, compute/sandbox limits, and one-per-line features.
5. Verify `Public (visible on pricing)` and `Active` checkboxes, then click `Create Plan` / `Save Changes`.

#### B. Manage an Individual Learner's Subscription
1. Switch to `User Subscriptions`.
2. Filter with the search box, `All Learners` / `Direct Users` / `Inst. Students`, Plan, and Status dropdowns.
3. Click `Manage` on the learner's row.
4. Update `Plan Tier`, `Status`, `Billing Cycle`, `Expires On (optional)`, and `Admin Billing Notes`, then click `Save Subscription`.

#### C. Approve or Reject an Upgrade Request
1. Switch to `Upgrade Requests` and pick `Institution Plan Requests` or `Direct Individual Pro Requests`.
2. **Institution:** Click `Review & Approve` → choose whether to `Issue invoice upon approval`, set billing cycle / amount / status / due date / note → click `Approve & Issue Invoice` (or `Approve Upgrade`). Or click `Reject` → enter optional note.
3. **Individual:** Click `Approve` (optional `Amount INR` and note) or `Reject` (required note).

#### D. Manage Invoices or Extend an Institution Trial
1. Switch to `Global Invoices & Trials`.
2. Filter by search query, Scope, Status, or `Overdue only`.
3. Click `Mark Paid` on any `pending` invoice, or click `Void` → confirm `Void invoice {invoice_number}?` (danger).
4. To extend a trial, click `Extend Trial` → select `Institution *` → set `Days to Extend` (`1–365`, default `14`) → enter optional `Reason` → click `Extend Trial`.

#### E. Configure Payment Gateways
1. Switch to `Payment Gateways`.
2. Toggle `Accept payments via {display_name}` on the target card (`Stripe`, `Razorpay`, or `Manual`).
3. For Stripe/Razorpay, select `Mode` (`Test / Sandbox` or `Live / Production`) and enter `Public Key Hint (masked)` and `Webhook URL`. For Manual, enter `Payment Instructions`.
4. Click `Save` on that card.

### 5.4 Safety Guards, Confirmation Dialogs & Troubleshooting

| Guard / Issue | Behavior / Cause | Resolution |
| :--- | :--- | :--- |
| Plan deletion fails | Plan is currently assigned to one or more institutions. | Confirm dialog warns: `This fails if institutions are currently assigned.` Reassign institutions first or uncheck `Active` / `Public`. |
| `Key must be 2–49 lowercase letters, digits, hyphens, or underscores.` | Invalid `Plan Key` format. | Use lowercase alphanumeric characters, `-`, or `_` starting with a letter/digit. |
| Void invoice warning | `This cannot be easily undone.` | Double-check the invoice number and customer before clicking `Void Invoice`. |
| Live gateway charges not processing from admin UI | Admin console only stores masked key hints & webhook metadata. | Configure real secret keys in backend deployment secrets. |

---

## 6. Certificates Registry & Templates (`/admin/certificates`)

### 6.1 Route, Sidebar Path & Access
- **Route:** `/admin/certificates`
- **Sidebar Path:** **Certificates** (`activePage="Certificates"`)
- **Access:** Platform Administrators only.
- **Page Heading:** `Certificates` — subtitle: `Manage issued credentials, public verification codes, and reusable certificate templates.`
- **Header Buttons:** `Refresh`, plus contextual primary CTA: `Issue Certificate` (on **Issued Registry** tab) or `New Template` (on **Certificate Templates** tab).

### 6.2 Complete UI & Options Reference Table

#### KPI Strip (4 Cards)

| KPI Card | Subtitle |
| :--- | :--- |
| `Total Issued` | `All credentials` |
| `Active` | `Valid & verifiable` |
| `Revoked` | `Invalidated` |
| `Templates` | `Reusable layouts` |

#### 2 Tabs

| Tab Label | Controls / Filters |
| :--- | :--- |
| `Issued Registry ({count})` | Search (`Search code, recipient, course…`, 300 ms debounce), Track dropdown (`All tracks`, `Course`, `Study Plan`, `Contest`, `Manual`), Status dropdown (`All statuses`, `Active`, `Revoked`). Pagination: `10`, `20` (default), `50` (`itemLabel="certificates"`). |
| `Certificate Templates ({count})` | Grid of template cards showing accent banner, `name`, `slug`, `Default` badge, `Active`/`Inactive` badge, `Issuer`, `Signatory`, layout style label + hex color, `Edit` button, and Delete icon button. |

#### Registry Table Columns & Row Actions

- Columns: `Verification Code` (monospace), `Recipient`, `Course / Title`, `Track`, `Issued Date`, `Status` (`● Active` green / `● Revoked` red), `Actions`.
- Row Actions:
  - `Copy Link` — copies `{origin}/verify/{code}` to clipboard.
  - External link icon — opens `/verify/{code}` in a new tab.
  - `Reissue` *(desktop table)* — confirm dialog: `Issue a new verification code for {recipient_name} ({course_title})?`.
  - `Revoke` *(shown for `active`/`valid`/`issued` statuses)* — opens **Revoke Certificate** modal.

#### Modals & Form Fields on `/admin/certificates`

1. **Issue Certificate Modal**

| Field Label | Type / Options | Validation |
| :--- | :--- | :--- |
| `User ID (required)` | Text input (placeholder `User UUID`) | Required. |
| `Course / Credential Title (required)` | Text input (placeholder `e.g. Data Structures & Algorithms`) | Required. |
| `Track Type` | Select: `Manual` (`manual`), `Course` (`course`), `Study Plan` (`study_plan`), `Contest` (`contest`) | Default: `manual`. |
| `Template` | Select: `Default template` + all templates | Optional. |
| `Course Slug (optional)` | Text input | Optional. |
| `Recipient Name override` | Text input | Optional. |
| `Notes (optional metadata)` | Textarea (2 rows) | Optional metadata. |

2. **Revoke Certificate Modal**
   - Header shows `{certificate_code} · {recipient_name}`.
   - Field: `Revocation Reason (required, shown publicly on verify page)` (textarea, 3 rows).
   - Button: `Revoke Certificate` (Danger, disabled until reason is non-empty).

3. **New / Edit Certificate Template Modal**

| Field Label | Type / Options | Default / Validation |
| :--- | :--- | :--- |
| `Template Name` | Text input (placeholder `NexLab Gold`) | Required. |
| `Slug` | Text input (placeholder `nexlab-gold`) | Required on create; **disabled** on edit. |
| `Issuer Name` | Text input | Default: `NexLab`. |
| `Accent Color` | HTML color picker | Default: `#7c3aed`. Automatically updated when selecting a layout style. |
| `Executive Layout Style` | 4 selectable cards (see below) | Default: `Executive Parchment` (`executive_parchment`). |
| `Subtitle / Body Description` | Textarea (2 rows) | Optional. |
| `Signatory Name` | Text input | Optional. |
| `Signatory Title` | Text input | Optional. |
| Checkboxes | `Default template` (`false`), `Active` (`true`) | Controls default assignment and availability. |

**Executive Layout Style Options (`frontend/lib/certificate-variants.ts`):**

| Style Label | Key | Default Accent | Description |
| :--- | :--- | :--- | :--- |
| `Executive Parchment` | `executive_parchment` | `#5b21b6` | Classic cream parchment with navy & brushed gold seal |
| `Obsidian Sovereign` | `obsidian_sovereign` | `#f3d87c` | Executive dark slate with champagne gold framing |
| `Academic Royal` | `academic_royal` | `#1e3a8a` | University-grade ivory & royal cobalt double border |
| `Minimalist Swiss` | `minimalist_swiss` | `#7c3aed` | Crisp editorial grid with precision indigo hairline |

### 6.3 Detailed Step-by-Step "How to Use" Workflows

#### A. Search, Copy Verification Link, or Open Public Verify Page
1. Open **Certificates** (`/admin/certificates`) → `Issued Registry`.
2. Search by code, recipient, or course, and filter by Track or Status.
3. Click `Copy Link` to copy `/verify/{code}` or click the external-link icon to preview the public verification page.

#### B. Manually Issue a Certificate
1. Click `Issue Certificate` in the top-right header.
2. Copy the target user's UUID from `/admin/users/[userId]` (`Overview & Profile` → `User ID` copy button) and paste it into `User ID (required)`.
3. Enter `Course / Credential Title (required)`.
4. Select `Track Type` and optionally choose a `Template`, `Course Slug`, `Recipient Name override`, and `Notes`.
5. Click `Issue Certificate`.

#### C. Reissue or Revoke a Certificate
1. **Reissue:** Click `Reissue` on the row → confirm `Reissue certificate?` to generate a new verification code.
2. **Revoke:** Click `Revoke` on an active row → enter a clear explanation in `Revocation Reason (required, shown publicly on verify page)` → click `Revoke Certificate`.

#### D. Create, Edit, or Delete a Certificate Template
1. Switch to `Certificate Templates`.
2. Click `New Template` (or `Edit` on a template card).
3. Enter `Template Name`, `Slug` (create only), `Issuer Name`, and choose one of the 4 `Executive Layout Style` cards (optionally adjust `Accent Color`).
4. Fill in `Subtitle / Body Description`, `Signatory Name`, and `Signatory Title`, toggle `Default template` and `Active`, then click `Create template` / `Save changes`.
5. To delete, click the Trash icon and confirm `Delete template?`.

### 6.4 Safety Guards, Confirmation Dialogs & Troubleshooting

| Guard / Issue | Behavior / Cause | Resolution |
| :--- | :--- | :--- |
| Empty state after filtering | `No certificates match these filters.` | Click `Clear filters` to reset search, track, and status. |
| `Revoke Certificate` button disabled | Revocation reason is blank. | Enter a public-facing revocation reason. Remember: it is shown on `/verify/{code}`. |
| Template deletion fails | Confirm dialog warns: `Templates in use cannot be deleted.` | Uncheck `Active` instead of deleting templates linked to issued credentials. |
| Need a user's UUID for manual issuance | `Issue Certificate` requires `User ID` (UUID). | Open `/admin/users`, click the user's `360°` button, and click the Copy button beside `User ID`. |

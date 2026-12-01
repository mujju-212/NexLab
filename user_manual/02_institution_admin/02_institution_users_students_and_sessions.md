# Institution Admin Manual — Chapter 02: Users, Students, Sessions & Environments

This chapter is a complete, page-by-page, option-by-option, click-by-click operational reference for managing users, reviewing 360° student dossiers, orchestrating live/scheduled/recurring/historical lab sessions, and reviewing custom runtime environment requests in the NexLab Institution Admin portal.

Every UI label, tab, filter option, button, modal field, validation rule, CSV column, and troubleshooting note below is documented directly from the live portal pages.

---

## Quick Navigation Index

| Page / Module | Route | Sidebar Path | Primary Purpose |
| :--- | :--- | :--- | :--- |
| **User Management** | `/institution/users` | **Users** | Create, search, filter, import/export, bulk-manage, edit, reset passwords, change roles, and deactivate/delete users |
| **User Profile Detail** | `/institution/users/[id]` | **Users** → click name / **View Profile** | Inspect a single user's identity, role-specific scope/enrollments/teaching assignments, and perform account actions |
| **Student 360° Dossier** | `/institution/students/[id]` | **Analytics** (or **Users** → **View 360° Student Analytics**) | Deep academic, assessment, practice, attendance, risk, and proctoring dossier with CSV export and print view |
| **Lab Sessions & Timetable** | `/institution/sessions` | **Sessions** | Monitor **Live** labs, manage **Calendar** views, track **Upcoming** labs, automate **Planner** recurring plans/conflicts/templates, and audit **History** |
| **Custom Environments** | `/institution/environments` | **Environments** | Review custom runtime profile requests and understand current deployment runtime limitations |

---

## 1. User Management (`/institution/users`)

### 1.1 Route, Sidebar Path & Access
- **Route:** `/institution/users`
- **Sidebar Path:** **Users** (`activePage="Users"`)
- **Access:** Authenticated **Institution Admin**
- **Header:** Title **`User Management`**, subtitle *`"Manage students and instructors across your institution."`*, primary CTA button **`Add User`**
- **URL Query Parameter Sync:** Supports deep-linking and browser history via:
  - `?role=student|instructor|institution_admin`
  - `?search=<query>`
  - `?department_id=<id>`

---

### 1.2 Complete UI & Options Reference Table

#### Top KPI Cards (Clickable Filter Shortcuts)

| Card Label | Displayed Value & Subtext | Click Behavior |
| :--- | :--- | :--- |
| **Total Users** | Total count; monthly delta or `"No users yet"` / `"0 this month"` | Resets role tab/filter to **All Users** (`all`) |
| **Students** | Count of student accounts | Filters list to `student` role |
| **Instructors** | Count of instructor accounts | Filters list to `instructor` role |
| **Active Accounts** | Active count; `% active` + `N inactive` (or `"100% active"`) | Toggles Status filter between **Active** (`active`) and **All Statuses** (`all`) |

#### Role Tabs (`role="tablist"`) & Right Toolbar

| Control | Exact Labels / Options | Default | Behavior |
| :--- | :--- | :--- | :--- |
| **Role Tabs** | `All Users (N)`, `Students (N)`, `Instructors (N)`, `Admins (N)` *(Admins tab appears only when `counts.admin > 0`)* | `All Users` | Filters directory by role and updates URL query parameter |
| **Import CSV** button | `Import CSV` (hidden `<input type="file" accept=".csv">`) | — | Opens **Add New User** modal switched to **Bulk CSV Import** or triggers CSV upload |
| **Export** button | `Export` (tooltip: `"Export Users CSV"`) | — | Downloads a CSV of users matching the active filters |
| **Layout Toggle** | `Table View` / `Grid View` | `Table View` | Switches between paginated table rows and card grid layout |

#### Search & Filter Row

| Control | Exact Label / Placeholder | Options / Behavior | Default |
| :--- | :--- | :--- | :--- |
| **Search Box** | Placeholder: `"Search by name, email or roll number..."` | `300ms` debounce; syncs to `?search=` | Empty |
| **Status Dropdown** | `All Statuses` / `Active` / `Inactive` | Internal values: `all`, `active`, `inactive` | `All Statuses` (`all`) |
| **Department Dropdown** | `All Departments` + institution departments | Syncs to `?department_id=` | `All Departments` (`all`) |
| **More Filters** button | `More Filters` | Toggles summary strip showing `"Showing X of Y matching users."` + **`Reset All Filters`** button | Collapsed |

#### Bulk Actions Floating Bar *(Visible when 1+ rows are checked)*

| Button | Behavior |
| :--- | :--- |
| **Reactivate** | Opens confirmation dialog (`confirmDialog`) and reactivates all selected accounts |
| **Deactivate** | Opens confirmation dialog and deactivates all selected accounts |
| **Force Logout** | Opens confirmation dialog and revokes active login sessions for all selected accounts |
| **Clear Selection** | Unchecks all selected rows |

> **Selection Guard:** Changing any filter or switching pages automatically clears the active bulk selection so you never accidentally act on hidden users.

#### Table View (`PAGE_SIZE = 8` rows/page) & Mobile View (`≤768px`)

| Column | Content / Format | Notes |
| :--- | :--- | :--- |
| **Checkbox** | Select individual row or select all on current page | Triggers Bulk Actions Floating Bar |
| **USER** | Avatar initials, full name (link → `/institution/users/[id]`), email, `roll_number` or `staff_id` | Clicking row (outside links/actions) opens **User Profile Popup** |
| **ROLE** | Badge: `Student`, `Instructor`, or `Admin` | Color-coded by role |
| **DEPARTMENT** | Department name | Shows department assignment |
| **BATCH / SECTION** | Batch and section name | Student placement |
| **STATUS** | Badge: `Active` or `Inactive` | Reflects account status |
| **JOINED** | Date formatted in `en-GB` | Account creation date |
| **ACTIONS** | 3-dot menu (`⋮`): `View Profile`, `Edit User`, `Reset Password`, `Change Role`, `Force Logout`, `Deactivate` / `Activate`, `Delete User` | Action label flips dynamically based on current active status |

- **Mobile (`≤768px`):** Table collapses into a stacked card list with a profile chevron button to navigate to `/institution/users/[id]`.
- **Grid View:** Responsive cards showing avatar initials, name link (`/institution/users/[id]`), status dot, `Role`, `ID`, `Dept`, `batch_section_name`, and joined date.

#### Modals on `/institution/users` *(All close on `Escape` or backdrop click)*

| Modal | Tabs / Mode | Exact Fields, Options & Validation | Actions / Output |
| :--- | :--- | :--- | :--- |
| **User Profile Popup** | Triggered by clicking a user row | Displays `Contact Information`, `Academic Placement`, 4 metric chips (`Sessions`, `Experiments`, `Grade`, `Attendance`), `Enrolled Sections` | Toolbar: `Reset Password`, `Edit Profile`, `Force Logout`, `Deactivate`/`Activate`, `Close` |
| **Add New User** | **Single User** | `Full Name *`, `Email Address *`, `Initial / Temporary Password` (`Generate Random` button, show/hide eye toggle; blank auto-generates), `Role *` (`Student`, `Instructor`), `Department`, `Roll No.` (student) / `Staff ID` (instructor), `Phone Number`, `Location / City`. **Student-only:** `Batch / Section`, `Year of Study` (`1st`–`4th Year`), `Semester` (`Semester 1`–`8`) | Opens **Account Created!** modal on success |
| **Add New User** | **Bulk CSV Import** | Required/supported CSV columns: `email`, `full_name`, `role`, `roll_number`, `staff_id`, `department_code`, `year_of_study`, `semester`, `phone` | Runs async background job with polling (`maxAttempts=60`, `2s` interval). Opens **Bulk Import Completed!** modal |
| **Bulk Import Completed!** | Summary modal | Previews first **50** generated user credentials | **`Download Credentials CSV`** (includes CSV formula-injection escaping) |
| **Account Created!** | Confirmation modal | Shows login email, temporary password, and `/login` URL instructions | **`Copy`** (password) and **`Copy Full Details`** buttons |
| **Edit User Profile** | Form modal | `Full Name *`, `Email Address *`, `Phone Number`, `Location / City`, `Roll Number / USN` (student) or `Staff / Employee ID` (instructor), `Department`. **Student-only:** `Batch / Section`, `Year of Study`, `Semester` | Saves changes directly to user record |
| **Reset User Password** | Form + success state | Auto-generates `Nx-<12 chars>`; `Generate Random`, show/hide eye toggle. Validation: **min 8 chars, uppercase, lowercase, digit**. Checkbox: `Require user to change password on first login` (**default checked**) | **`Apply Password Reset`**. Success state displays `Force Logout: Active sessions revoked` + **`Copy Full Credentials`** |
| **Change User Role** | Form modal | `New Role` dropdown: `Student`, `Instructor`, `Institution Admin` | **`Save Role`** (disabled when selected role equals current role) |
| **Delete User Account** | Destructive confirmation | Red warning banner noting active users with submitted experiments or graded sessions must be **deactivated** instead of deleted | Confirms permanent deletion if eligible |

---

### 1.3 Detailed Step-by-Step "How to Use" Workflows

#### A. Create a Single User (Student or Instructor)
1. Navigate to **Users** (`/institution/users`) and click **`Add User`**.
2. Confirm the **`Single User`** tab is active.
3. Enter **`Full Name *`** and **`Email Address *`**.
4. In **`Initial / Temporary Password`**, either click **`Generate Random`**, type a custom password, or leave it blank to auto-generate one. Use the eye icon to inspect it.
5. Select **`Role *`** (`Student` or `Instructor`).
6. Choose **`Department`**, then fill **`Roll No.`** (for Students) or **`Staff ID`** (for Instructors), plus optional **`Phone Number`** and **`Location / City`**.
7. If creating a **Student**, select **`Batch / Section`**, **`Year of Study`** (`1st`–`4th Year`), and **`Semester`** (`Semester 1`–`8`).
8. Submit the form. In the **`Account Created!`** modal, click **`Copy Full Details`** (or **`Copy`**) to share login email, temporary password, and `/login` instructions securely with the user.

#### B. Bulk Import Users via CSV
1. Prepare a `.csv` file with the exact header columns:
   `email,full_name,role,roll_number,staff_id,department_code,year_of_study,semester,phone`
2. Click **`Import CSV`** in the right toolbar (or click **`Add User`** → **`Bulk CSV Import`**).
3. Upload the `.csv` file and start the import job.
4. Wait while NexLab polls the background import job (up to `60` attempts at `2`-second intervals, i.e., ~2 minutes max).
5. When **`Bulk Import Completed!`** appears, review the preview of up to the first **50** credentials.
6. Click **`Download Credentials CSV`** immediately to archive the generated passwords safely before closing the modal.

#### C. Bulk Reactivate, Deactivate, or Force Logout
1. Filter or search the user list to locate the target accounts (e.g., click **`Students`** tab and pick a **`Department`**).
2. Check individual row checkboxes—or the header checkbox to select all **8** users on the current page.
3. In the floating **Bulk Actions Bar**, click **`Reactivate`**, **`Deactivate`**, or **`Force Logout`**.
4. Confirm the action in the `confirmDialog` prompt.
5. Click **`Clear Selection`** if you wish to deselect manually afterward.

#### D. Reset a User's Password
1. In the user row's **ACTIONS** (`⋮`) menu, click **`Reset Password`** (or click **`Reset Password`** inside the **User Profile Popup**).
2. Keep the auto-generated `Nx-<12 chars>` password, click **`Generate Random`**, or enter a custom password meeting all 4 rules (min 8 chars, uppercase, lowercase, digit).
3. Keep **`Require user to change password on first login`** checked (recommended default).
4. Click **`Apply Password Reset`**.
5. Verify the success message confirms **`Force Logout: Active sessions revoked`**, then click **`Copy Full Credentials`**.

#### E. Change a User's Role or Delete an Account
1. Open the **ACTIONS** (`⋮`) menu for the user.
2. **To change role:** Click **`Change Role`**, choose **`New Role`** (`Student`, `Instructor`, or `Institution Admin`), and click **`Save Role`** (only enabled when the new role differs from the current one).
3. **To delete:** Click **`Delete User`**, read the red warning banner, and confirm. If deletion is blocked due to academic history, cancel and choose **`Deactivate`** instead.

---

### 1.4 Edge Cases, Guards & Troubleshooting

| Symptom / Guard | Cause | Resolution |
| :--- | :--- | :--- |
| **`Admins (N)` tab is missing** | No users with `institution_admin` role count above `0` in the current dataset | Normal behavior; the tab renders only when `counts.admin > 0` |
| **Delete User fails / red warning appears** | User has submitted experiments or graded sessions | Use **`Deactivate`** from the `⋮` menu instead to preserve academic audit history |
| **`Save Role` button is disabled** | Selected `New Role` matches the user's current role | Pick a different role from the dropdown |
| **Bulk selection suddenly disappears** | User changed a filter, search query, or pagination page | Intentional safety guard; re-select rows on the new filtered view |
| **Reset Password rejected** | Password fails complexity validation | Ensure password has ≥8 characters, 1 uppercase, 1 lowercase, and 1 digit (or click **`Generate Random`**) |
| **Bulk CSV import times out after ~2 min** | Client reached `maxAttempts=60` (`2s` polling interval) on a very large CSV | Refresh the page to check newly added users, and split oversized CSV files into smaller batches |

---

## 2. User Profile Detail (`/institution/users/[id]`)

### 2.1 Route, Sidebar Path & Access
- **Route:** `/institution/users/[id]`
- **Sidebar Path:** **Users** → click a user's name or **ACTIONS (`⋮`) → `View Profile`**
- **Access:** Authenticated **Institution Admin**
- **Header:** Dynamic subtitle by role (`Student Profile`, `Institution Admin Profile`, or `Instructor Profile`) + **`Back to Users`** button
- **Error State:** Shows **`Back to Users`** and **`Retry`** buttons if fetching the profile fails

---

### 2.2 Complete UI & Options Reference Table

#### Left Column Cards

| Card | Exact Elements / Fields | Role-Specific Behavior |
| :--- | :--- | :--- |
| **Identity Card** | Avatar with role-coded color (purple `#9333ea` = Student, orange `#ea580c` = Admin, green `#10b981` = Instructor), full name, role badge, `Email`, `Phone`, `Roll No.` *(students only)*, `Status` | `Roll No.` field displays only for students |
| **Actions Card** | `View 360° Student Analytics` *(students only → `/institution/students/[id]`)*, `Reset Password`, `Deactivate Account` / `Activate Account`, `Force Logout` | Analytics shortcut is hidden for instructors and admins |

#### Right Column Cards (Role-Dependent)

| User Role | Section Title | Contents / Table Columns |
| :--- | :--- | :--- |
| **`institution_admin`** | **Administrative Access & Scope** | 4 capability cards: **User & Role Governance**, **Academic & Lab Operations**, **Analytics & AI Quotas**, **Billing & Security** |
| **`student`** | **Academic Enrollment** | Enrolled sections list showing section, batch, and program details |
| **`instructor`** | **Teaching Assignments** + **Sessions Conducted** | Assigned subjects (names, codes, sections, co-instructor). **Sessions Conducted** table: `Session`, `Status`, `Date` (paginated **10/page**) |
| *All roles* | **Member Since** | Account creation date formatted in `en-IN` |

#### Reset Password Modal (Detail Page)
- Button **`Generate Random`** (format: `Nx-<8>!XX`), show/hide toggle
- Validation: min 8 chars, uppercase, lowercase, digit
- Checkbox: **`Require user to change password on first login`**
- Submit: **`Apply Password Reset`** → Success view shows **`Active sessions revoked`** + **`Copy Full Credentials`**

---

### 2.3 Detailed Step-by-Step "How to Use" Workflows

1. **Open a user's full profile:** From `/institution/users`, click the user's name link (or `⋮` → **`View Profile`**).
2. **Jump to Student 360° analytics:** On a student's profile, click **`View 360° Student Analytics`** in the left **Actions** card to open `/institution/students/[id]`.
3. **Audit an instructor's load:** Review **Teaching Assignments** for co-instructors and sections, then paginate through **Sessions Conducted** (10 rows/page) to verify completed/scheduled sessions.
4. **Perform immediate account security actions:** Use **`Reset Password`**, **`Force Logout`**, or **`Deactivate Account`** / **`Activate Account`** directly from the left **Actions** card.

---

### 2.4 Edge Cases, Guards & Troubleshooting

| Symptom / Guard | Cause | Resolution |
| :--- | :--- | :--- |
| **Profile fails to load** | Invalid user ID or transient network error | Click **`Retry`** or **`Back to Users`** and re-open the profile |
| **No `View 360° Student Analytics` button** | Viewing an `instructor` or `institution_admin` profile | Expected; 360° dossiers exist only for `student` accounts |
| **No `Roll No.` shown** | Viewing a non-student account | Expected; `Roll No.` applies exclusively to students |

---

## 3. Student 360° Dossier (`/institution/students/[id]`)

### 3.1 Route, Sidebar Path & Access
- **Route:** `/institution/students/[id]`
- **Sidebar Path:** **Analytics** (`activePage="Analytics"`) → select student, or **Users** → Student Profile → **`View 360° Student Analytics`**
- **Subtitle:** `Student 360 Dossier · {department_name}`
- **Top Utility Bar:** **`Back`**, **`Export grades CSV`** *(shown only when `grades.length > 0`)*, **`Print dossier`**
- **URL-Synced Tabs:** `?tab=overview|history|subjects|assessments|practice|attendance`

---

### 3.2 Complete UI & Options Reference Table

#### Executive Dossier Header

| Element | Details |
| :--- | :--- |
| **Identity & Status** | Avatar, full name, `Active`/`Inactive` pill, email |
| **Academic Standing Badge** | Displays `Insufficient data` or computed risk band label + reason + `% signals tracked` + delta pts |
| **Risk Dial** | Numeric score `0–100` (or `—` when insufficient data) |
| **4-Cell Meta Strip** | `Roll number`, `Department`, `Current section & batch`, `Academic year & term` |

#### All 6 Dossier Tabs

| Tab (`?tab=`) | Sections, KPI Tiles, Charts & Table Columns | Pagination / Controls |
| :--- | :--- | :--- |
| **Overview** (`overview`) | **4 KPI Tiles:** `Weighted grade avg`, `Campus standing`, `Lab completion`, `Attendance rate`. **Visuals:** `Concept mastery map` (radar chart), `Risk factor breakdown` (bar chart), `Performance trajectory` (latest **30** snapshots: `Grade avg`, `Mastery`, `Attendance`, `Risk score`). **Preview Cards:** `Active & past subjects` (top 4 + `View all`), `Individual practice & courses` (level/XP/streak + top 3 courses + `Full profile`) | `View all` jumps to **Subjects**; `Full profile` jumps to **Practice** |
| **Academic History** (`history`) | `Enrollment & academic year timeline`: cards comparing `Current enrollment` vs `Previous term`, batch, program, enrolled date, and subject chips with assigned instructor | Chronological timeline view |
| **Subjects** (`subjects`) | `Per-subject performance matrix` table: `Subject`, `Term & section`, `Instructor`, `Lab progress`, `Lab avg`, `Exam avg`, `Attendance` | Paginated **10/page** |
| **Assessments** (`assessments`) | **Curriculum lab & assessment grades** (`DataTable`): `Assessment`, `Type`, `Final score`, `Auto`, `Viva`, `Result` (`Passed` / `Needs review`), `Graded`. **Standalone timed exams** table: `Exam`, `Type`, `Score`, `Points`, `Outcome` (`Passed` / `Below X%`), `Submitted` | Search box & CSV export on `DataTable`; standalone exams paginated **10/page** |
| **Practice** (`practice`) | **4 KPI Tiles:** `Practice level & XP`, `Coding streak`, `Problems solved` (with Easy/Medium/Hard split bar), `Competitive rating`. **Cards:** `Self-paced platform courses` grid, `Study plans` progress cards, `Earned badges` grid | Responsive grids |
| **Attendance & Integrity** (`attendance`) | **Lab session attendance:** Status chips (`Present`, `Late`, `Partial`, `Absent`), weighted attendance rate, and attendance table. **Proctoring & integrity log:** Monitored count, flagged events count, integrity `%`, event rows with severity pill | Attendance table paginated **10/page** |

---

### 3.3 Detailed Step-by-Step "How to Use" Workflows

1. **Review student risk & standing quickly:** Open `/institution/students/[id]`, inspect the **Academic standing** badge, **Risk** dial (`0–100`), and **Performance trajectory** (latest 30 snapshots) on the **`Overview`** tab.
2. **Audit curriculum & exam grades:** Switch to **`Assessments`** (`?tab=assessments`). Use the search bar in **`Curriculum lab & assessment grades`** to filter assessments, check `Auto` vs `Viva` breakdowns, and review **`Result`** (`Passed` / `Needs review`). Scroll down to inspect **`Standalone timed exams`**.
3. **Export or print a dossier for academic review:** Click **`Export grades CSV`** in the top utility bar to download raw grade records, or click **`Print dossier`** to generate a clean print/PDF view.
4. **Investigate integrity flags:** Switch to **`Attendance & Integrity`** (`?tab=attendance`). Compare the weighted attendance rate against the **Proctoring & integrity log** (monitored count, flagged events, integrity %, and severity pills).

---

### 3.4 Edge Cases, Guards & Troubleshooting

| Symptom / Guard | Cause | Resolution |
| :--- | :--- | :--- |
| **`Export grades CSV` button is hidden** | `grades.length === 0` (student has no graded entries yet) | Expected; button appears once at least one grade exists |
| **Risk dial shows `—` / `Insufficient data`** | Too few academic/attendance signals tracked for scoring | Check `% signals tracked` on the Academic standing badge; signals populate after labs and attendance are recorded |
| **Trajectory shows fewer than 30 points** | Student is newer or has fewer snapshots | Displays up to the latest 30 snapshots available |

---

## 4. Lab Sessions & Timetable Operations (`/institution/sessions`)

### 4.1 Route, Sidebar Path & Access
- **Route:** `/institution/sessions`
- **Sidebar Path:** **Sessions**
- **Access:** Authenticated **Institution Admin**
- **5 URL-Synced Tabs (`?tab=`):**
  1. **`Live`** (`live`) — Real-time monitoring of active lab sessions
  2. **`Calendar`** (`calendar`) — Day / Week / Month / Agenda schedule & slot booking
  3. **`Upcoming`** (`upcoming`) — Grouped list of scheduled future sessions
  4. **`Planner`** (`planner`) — Recurring timetable plans, generated sessions, conflict detection & templates
  5. **`History`** (`history`) — Completed, cancelled & rescheduled sessions with analytics charts and attendance rosters

---

### 4.2 Tab 1: Live (`/institution/sessions?tab=live`)

#### Complete UI & Options Reference Table

| Area | Control / Element | Exact Labels / Options | Behavior |
| :--- | :--- | :--- | :--- |
| **Header** | Status badge + Primary CTA | `Live` or `Idle · 0 Live`; **`Start New Session`** button | Opens **Schedule / Start Lab Session Modal** |
| **4 KPI Cards** | Live metrics | `Live Sessions`, `Students Online` (with progress bar), `Instructors Active`, `Total Live Duration` (Today) | Auto-updates from live session telemetry |
| **5-Filter Strip** | Dropdowns | `Academic Year`, `Department`, `Batch`, `Section`, `Subject` | Filters live session cards/rows |
| **Toolbar** | Search, Refresh, View Toggle | Search: `"Search live sessions..."`; **`Refresh`**; **`Cards`** / **`List`** toggle | Switches between visual cards and compact table |
| **Cards View** | Card actions | **`Open Session`** (opens `/instructor/sessions/[id]/live` in new tab), **`View Students`** (opens Live Roster Modal), **`End Session`** (`confirmDialog`) | Live session oversight |
| **List View** | Table columns | `Subject & Lab`, `Class & Section`, `Instructor`, `Students Online`, `Elapsed`, `Room`, `Actions` | Paginated **10/page** |
| **Recent Activity** | Activity table | `Time`, `Event`, `Session`, `Details`; link **`View All Logs`** → `/institution/audit-log` | Paginated **10/page** |

#### Step-by-Step Workflows
1. **Monitor an active lab:** Click the **`Live`** tab, filter by **Department / Section / Subject** if needed, and inspect **`Students Online`**. Click **`View Students`** to open the live roster modal showing online/left/absent status and reconnect counts.
2. **Jump into a live lab room:** Click **`Open Session`** to launch `/instructor/sessions/[id]/live` in a new browser tab (`noopener,noreferrer`).
3. **End a live session:** Click **`End Session`** on the card or row and confirm in the dialog.

---

### 4.3 Tab 2: Calendar (`/institution/sessions?tab=calendar`)

#### Complete UI & Options Reference Table

| Area | Control / Element | Exact Labels / Options | Behavior |
| :--- | :--- | :--- | :--- |
| **Header Actions** | Toolbar buttons | **`Export`** (downloads CSV), **`Schedule Session`** | Opens **Schedule / Start Lab Session Modal** |
| **7-Filter Bar (2 rows)** | Dropdowns | `Academic Year`, `Department`, `Batch`, `Section`, `Subject`, `Instructor`, `Lab` (`All Labs`, `Lab 1`, `Lab 2`, `Lab 3`) | Filters displayed calendar sessions & virtual recurring projections |
| **Navigation & View Modes** | View pills + date nav | `Day`, `Week`, `Month`, `Agenda`; Prev (`<`), Next (`>`), **`Today`** | Switches calendar granularity and navigates dates |
| **Week View** | Time-grid table | Dynamic hour range (`minH`–`maxH`) across weekdays; click any empty slot cell to call `openScheduleSlot` | Tooltip: `"Click to schedule a session in this slot"` |
| **Color Legend Bar** | Status dots | `Scheduled` (`#7c3aed`), `Live` (`#22c55e`), `Completed` (`#2563eb`), `Cancelled` (`#ef4444`) | Explains chip border accents |
| **Day View** | Vertical cards | Displays weekday date header and cards with room, section, instructor, start time, duration | Clicking card opens **Session Details Modal** |
| **Month View** | 35–42 cell grid | Shows up to **2** session pills per day + `+{N} more` link; clicking a day cell switches to **Day View** for that date | Clicking a session pill opens **Session Details Modal** |
| **Agenda View** | Grouped week list | Lists week's sessions grouped by day; empty state shows **`+ Schedule Session`** | Clicking card opens **Session Details Modal** |
| **Unscheduled Slots Banner** | Quick-book free slots | Title **`Unscheduled Slots`**, **`View All Free Slots →`** button, 3 preset free slot cards (`Lab 1 (Main Block)`, `Lab 2 (Network Lab)`, `Lab 3 (Data Lab)`) each with **`+ Schedule`** | Pre-fills the Start/Schedule modal with that date, time, and lab room |
| **Sidebar Widget 1** | **Mini Calendar** | Monthly date picker with Prev/Next month arrows, event dots, and status legend (`Scheduled`, `Live`, `Completed`, `Cancelled`) | Clicking any date updates the main calendar view |
| **Sidebar Widget 2** | **Next Session** | Live countdown badge, subject/code, time range, room, section, instructor, student count, **`View Details`** button | Opens **Session Details Modal** |
| **Sidebar Widget 3** | **Today's Summary** | 4 stat boxes: `Total Sessions`, `Instructors`, `Total Students`, `Conflicts`; **`View All`** switches to Agenda View | At-a-glance daily load |
| **Sidebar Widget 4** | **Quick Actions** | **`Schedule Session`**, **`Manage Recurring`** (→ Planner tab), **`Check Conflicts`**, **`Export Calendar`** | 1-click administrative shortcuts |

> **Virtual Recurring Projections:** The Calendar tab projects occurrences from active recurring plans (`projectRecurringOccurrences`). Clicking a virtual occurrence opens the **Session Details Modal** showing **`Recurring Plan Projection (Virtual occurrence)`** and an **`Instantiate / Customize`** button to convert it into an editable real session.

#### Step-by-Step Workflows
1. **Book a session directly into an empty slot:** Switch to **`Week`** view, locate an empty hour/day cell, and click it to open the **Schedule Lab Session** modal pre-filled with that date and time.
2. **Inspect a specific day from Month view:** Switch to **`Month`** view and click any date cell to drill into **`Day`** view for that day.
3. **Export the filtered timetable:** Apply any combination of the 7 filters, then click **`Export`** (top bar) or **`Export Calendar`** (sidebar **Quick Actions**).
4. **Instantiate a virtual recurring occurrence:** Click a projected recurring chip → click **`Instantiate / Customize`** → adjust title, room, instructor, or sections → click **`Schedule Session`**.

---

### 4.4 Tab 3: Upcoming (`/institution/sessions?tab=upcoming`)

#### Complete UI & Options Reference Table

| Area | Control / Element | Exact Labels / Options | Behavior |
| :--- | :--- | :--- | :--- |
| **2-Row Filter Grid** | Row 1 | `Academic Year` (`2026 - 2027`, `2025 - 2026`, `All Years`), `Department` (`All Departments` + list), `Batch` (`All Batches` + list), `Section` (`All Sections` + list) | Popover filter buttons |
| **2-Row Filter Grid** | Row 2 | `Subject` (`All Subjects` + list), `Instructor` (`All Instructors` + list), `Date Range` (`All Dates`, `Today`, `This Week`), `Status` (`All Status`, `Scheduled`, `Active`), **`Apply Filters`**, **`Clear`** | Filters upcoming session list |
| **View Switcher & Export** | Controls | **`List View`**, **`Calendar View`** (switches to Calendar tab), **`Export`** (tooltip: `"Export Upcoming Sessions to CSV"`) | View toggle and CSV download |
| **4 KPI Metric Cards** | Stats | `Total Upcoming Sessions`, `Today`, `This Week`, `Instructors Involved` | Reflects filtered upcoming counts |
| **List Header** | Search & Sort | Search: `"Search by subject, instructor or lab..."`; Sort dropdown (`Sort by:`): `Date (Earliest)` (`earliest`), `Date (Latest)` (`latest`), `Subject (A-Z)` (`subject`), `Duration (Longest)` (`duration`) | Live client-side search and ordering |
| **Grouped Session Card** | Row fields & actions | Time range, subject icon & title, chips (`subject_code`, `room`, `Section {name}`), instructor avatar/name/batch/student count, countdown badge, **`Edit`** (opens EditModal), **`Cancel`** (`cancelUpcoming`), **`More Options` (`…`)** popover: `View Details`, `Open Live Lab` (`/instructor/sessions/[id]/live`) | Grouped chronologically by date header with session count pill |
| **Sidebar Widget 1** | **Mini Calendar** | Monthly date picker with dot indicators for upcoming sessions; clicking a date filters to that day; **`Clear Filter ✕`** resets | Single-day quick filter |
| **Sidebar Widget 2** | **Next Session** | Time range, countdown badge (`In Xd Yh` / `In Xh Ym` / `In Xm` / `Starting soon`), subject/code/section, instructor, room/dept/students, **`View Details`** button, **`View All →`** (→ Calendar) | Highlights nearest scheduled lab |
| **Sidebar Widget 3** | **Quick Actions** | **`Schedule New Session`**, **`View Calendar`**, **`Manage Recurring Sessions`** | Shortcut list |

#### Step-by-Step Workflows
1. **Find and edit an upcoming lab:** Use the 2-row filter grid (e.g., **Date Range** → `This Week`, **Status** → `Scheduled`) or search box, then click **`Edit`** on the session card.
2. **Filter to one specific day:** Click a dotted day on the right-hand **Mini Calendar**. Click **`Clear Filter ✕`** when finished.
3. **Cancel a scheduled session:** Click **`Cancel`** on the session card to cancel it via `cancelUpcoming`.
4. **Export upcoming schedule:** Click **`Export`** above the KPI cards to download a CSV of upcoming sessions.

---

### 4.5 Tab 4: Planner (`/institution/sessions?tab=planner`)

#### Complete UI & Options Reference Table

| Area | Control / Element | Exact Labels / Options | Behavior |
| :--- | :--- | :--- | :--- |
| **Sub-Nav Pills** | 4 Sub-Tabs | **`Recurring Plans`** (`recurring`), **`Generated Sessions`** (`generated`), **`Conflicts`** (`conflicts`), **`Templates`** (`templates`) | Switches Planner workspace mode |
| **Top Actions** | Buttons | **`Import from Template`** (opens Template Import Modal), **`Create New Plan`** (opens 4-step Drawer) | Starts recurring plan creation |
| **4 KPI Cards** | Metrics | `Active Plans` (*Across all departments*), `Sessions Generated` (*This semester*), `Sections Covered` (*In current plans*), `On Track` (`—` when 0 plans, else `%`, *No conflicts*) | Timetable health overview |
| **Single-Row Filter Bar** | 6 Controls | `Academic Year` (`All academic years` + list), `Department` (`All Departments` + list), `Batch` (`All Batches` + list), `Section` (`All Sections`, `Section A`, `Section B`, `Section C`), `Status` (`All Status`, `Active`, `Draft`, `Paused`), Search (`"Search plans..."`) | Filters Recurring Plans table |

#### Sub-Tab 1: Recurring Plans (`recurring`)
- **Table Columns:** `PLAN NAME` (icon squircle, name, description), `DEPARTMENT` (code), `BATCH`, `SECTIONS` (badges), `SUBJECT(S)` (clickable pill opening `ASSIGNED SUBJECTS` popover), `SCHEDULE` (days + `start_time`), `DATE RANGE`, `STATUS` (`Active`, `Draft`, `Paused`), `ACTIONS`:
  - Inline icon buttons: **`Edit Plan`**, **`Duplicate Plan`**, **`More Options` (`…`)**
  - Popover menu items: **`Generate Sessions`**, **`Pause Plan`** / **`Activate Plan`**, **`Delete Plan`**
- **Pagination footer:** Page number buttons + Prev/Next arrows.

#### Create / Edit Recurring Plan Drawer (4-Step Wizard)

| Step | Section Title | Exact Fields, Options & Validation | Footer Buttons |
| :--- | :--- | :--- | :--- |
| **1. Basic Info** | `Basic Information` | `Plan Name *` (`"e.g. CSE Core Labs"`), `Department *` (resets dependent fields on change), `Batch *`, `Section(s) *` (toggle chips `Sec {name}` filtered by batch), `Academic Year *`, `Plan Description (Optional)` (textarea, **`maxLength={200}`** with `X/200` counter) | `Cancel`, `Next →` *(validates non-empty `Plan Name`)* |
| **2. Schedule** | `Schedule & Timing` | `Recurring Days *` (toggle chips: `Mon`, `Tue`, `Wed`, `Thu`, `Fri`, `Sat`, `Sun`), `Start Time *` (`type="time"`, default `09:00`), `Duration` (`45 mins`, `1 hour (60 mins)`, `1.5 hours (90 mins)`, `2 hours (120 mins)`, `3 hours (180 mins)`), `Start Date *`, `End Date *`, `Lab Room / Venue` (`"e.g. Lab 1 (Main Block)"`) | `Back`, `Next →` |
| **3. Subjects** | `Subjects & Faculty` | `Select Lab Subject(s) *` (scrollable checkbox list filtered by department), `Instructor / Faculty` (`Default Faculty` + instructors list), `Initial Plan Status` toggle: **`Active (Auto-generate)`** vs **`Save as Draft`** | `Back`, `Next →` |
| **4. Review** | `Review & Confirm` | Summary of `Plan Name`, `Schedule`, `Sections`, `Subjects`, `Date Range`; green reminder banner to check **Conflicts** tab | `Back`, **`✓ Create & Activate`** *(submits plan & generates sessions)* |

#### Sub-Tab 2: Generated Sessions (`generated`)
- Header: `Generated Lab Sessions (N)` + **`Open in Calendar View`** button
- Table columns: `SESSION TITLE`, `SECTION`, `SCHEDULED TIME`, `DURATION`, `INSTRUCTOR`, `ROOM`, `STATUS` (`Scheduled`)
- Paginated via `TablePagination` component.

#### Sub-Tab 3: Conflicts (`conflicts`)
- Header when clashes exist: `{N} Timetable Conflict(s) Detected` + **`Re-scan Conflicts`** button
- Conflict cards show `reason`, `session_1` vs `session_2` times, and clash pill: **`Instructor Clash`** or **`Section Clash`**
- Empty/clean state: Green check circle (`No Recurring Plans Scheduled Yet` or `No Timetable Conflicts Detected`) + **`Back to Recurring Plans`** button.

#### Sub-Tab 4: Templates (`templates`) & Template Import Modal
- Displays pre-configured blueprint cards showing `schedule_days`, `start_time`, `name`, `description`, `duration_minutes`, and **`Use Template`** button (pre-populates the 4-step drawer at Step 1 and switches back to `recurring`).
- **`Import from Template`** modal provides the same blueprint list inside a scrollable modal with **`Select`** and **`Cancel`** buttons.

#### Step-by-Step Workflows
1. **Create a recurring lab plan:** Click **`Create New Plan`** → complete Steps 1–3 (`Basic Info`, `Schedule`, `Subjects`) → review in Step 4 → click **`✓ Create & Activate`**.
2. **Start from a blueprint:** Click **`Import from Template`** (or open the **`Templates`** sub-tab) → click **`Select`** / **`Use Template`** → pick your department, batch, sections, and subjects in the drawer → save.
3. **Check and resolve clashes:** Click the **`Conflicts`** sub-tab to auto-scan. Review every **`Instructor Clash`** or **`Section Clash`**, then edit the conflicting plan or individual session and click **`Re-scan Conflicts`**.
4. **Pause or duplicate a plan:** In **`Recurring Plans`**, click **`Duplicate Plan`** icon to clone a plan for another section, or click **`…` → `Pause Plan`** to stop auto-generation.

---

### 4.6 Tab 5: History (`/institution/sessions?tab=history`)

#### Complete UI & Options Reference Table

| Area | Control / Element | Exact Labels / Options | Behavior |
| :--- | :--- | :--- | :--- |
| **Header** | Title, Date Range, Export | `Lab Session History`; Date Range dropdown: `Last 7 Days`, `Last 30 Days`, `Last 60 Days`, `Last 90 Days`, `All Time`; **`Export`** button | Downloads history CSV and updates period |
| **4 KPI Cards** | Metrics | `Total Sessions` (*All time*), `Completed` (*↑ X% success rate* or *No sessions yet*), `Cancelled` (*X% of total*), `Rescheduled` (*X% of total*) | Summarizes historical outcomes |
| **3 Analytics Charts** | Interactive SVGs | 1. **Session Attendance** line chart (`HistoryAttendanceChart` with hover tooltips + `Avg. Attendance %`). 2. **Sessions by Subject** donut (`HistoryDonut`). 3. **Session Status** donut (`HistoryDonut`) | Hover segments/points for exact values |
| **5-Filter Row** | Dropdowns | `Department`, `Batch`, `Section`, `Subject`, `Instructor` (`All …` default each) | Immediately reloads history table |
| **Search & View Row** | Controls | Search: `"Search sessions, subjects, instructors..."` (Enter key triggers reload), **`Filter`**, **`Clear All`**, View switcher: **`Table`** / **`Calendar`** (switches to Calendar tab) | Filters and resets history queries |
| **History Table (10 cols)** | Columns | Checkbox (select all), `DATE & TIME`, `SESSION TITLE` (title + topic), `SUBJECT` (code badge), `SECTION`, `INSTRUCTOR`, `DURATION` (`X hrs`), `ATTENDANCE` (`attended/total`, `%`, progress bar), `STATUS` (`Completed`, `Cancelled`, `Rescheduled`), `ACTIONS` (`View Details` eye icon + `More Options` `…`: **`Attendance Roster`**, **`Edit Session`**, **`Delete Session`**) | Clicking any row opens **Session Details Drawer** on the right |
| **Pagination Footer** | Controls | Showing `X–Y of Z sessions`, page buttons (`1`–`5` + `...` + last), rows-per-page dropdown: `7 / page`, `10 / page`, `20 / page`, `50 / page` | Server-paginated history |
| **Session Details Drawer** *(right split panel)* | Fields & actions | Hero box (`clean_title`, `topic`, `subject_code`, status pill), metadata list (`Date & Time`, `Department`, `Batch`, `Section`, `Instructor` + email, `Lab`, `Duration`), **Attendance** widget + **`View Attendance List →`**, optional **Session Notes**, optional **Resources** (PDF/archive download links validated via `safeResourceUrl`), footer: **`Edit Session`**, **`Delete`** | Opens when a table row is selected |
| **Attendance Roster Modal** | Columns | `ROLL NUMBER`, `STUDENT NAME`, `EMAIL`, `CHECK-IN`, `CHECK-OUT`, `STATUS` (`Present` / `Absent`), compact `TablePagination`, **`Close`** | Triggered from drawer or row `…` menu |

---

### 4.7 Shared Modals Across `/institution/sessions`

| Modal | Trigger | Exact Fields, Options & Actions |
| :--- | :--- | :--- |
| **Schedule / Start Lab Session** | `Start New Session`, `Schedule Session`, empty calendar slot, or `Instantiate / Customize` | `Session Title *`, **`Sections *`** (multi-select chip preview + `Select All` / `Clear All` + scrollable checkbox list), `Subject *` *(auto-fills title to `{subject.name} Lab Session` on change)*, `Instructor (optional)` (`Default assigned instructor` + list), `Scheduled Date & Time *` (`datetime-local`, hidden when `Start Immediately` checked), `Duration (minutes)` (`30 mins`, `45 mins`, `1 hour`, `1.5 hours`, `2 hours`, `3 hours`), `Lab Room / Venue`, checkbox **`Start Immediately`** (*Launch as LIVE session right now*). Footer: `Cancel`, **`Schedule Session`** / **`● Launch Live Session`** |
| **Edit Session Modal (`EditModal`)** | `Edit` / `Edit Session` from Calendar, Upcoming, History, or Details | `Title`, `Date & Time` (`datetime-local`), `Duration (minutes)` (`30 mins`, `45 mins`, `1 hour`, `1.5 hours`, `2 hours`, `3 hours`). Footer: `Cancel`, **`Save Changes`**. Closes on `Escape` |
| **Session Details Modal** | Click session chip/card in Calendar or `View Details` in Upcoming | Shows `Recurring Plan Projection (Virtual occurrence)` banner when virtual; `Status`, `Scheduled Time`, `Duration`, `Class / Section`, `Instructor`, `Venue / Room`. Footer buttons: **`Open Live Lab`** (if `active`), **`Edit Session`** (if `scheduled` and non-virtual), **`Instantiate / Customize`** (if virtual), **`Close`** |
| **View Students Live Roster Modal** | `View Students` on Live tab | Live header (`X online of Y enrolled students`), search (`"Search student by name, email, or roll number…"`), table: `Student`, `Roll Number`, `Status` (`Online`, `Left`, `Absent`), `Joined At`, `Reconnects`. Footer: **`Close`** |

---

### 4.8 Edge Cases, Guards & Troubleshooting

| Symptom / Guard | Cause | Resolution |
| :--- | :--- | :--- |
| **`Edit Session` button missing in Session Details Modal** | Session is a virtual recurring projection (`is_recurring_projection`) or already completed/live | Click **`Instantiate / Customize`** to create a real editable session from the virtual slot |
| **Scheduled Date & Time field disappears in Start modal** | **`Start Immediately`** checkbox is ticked | Uncheck **`Start Immediately`** to schedule for a future date/time |
| **Section list empty inside Planner Drawer Step 1** | No **Batch** has been selected yet | Select a **Department**, then select a **Batch** so its sections populate |
| **Subject list empty inside Planner Drawer Step 3** | Selected **Department** has no assigned lab subjects | Return to Step 1 and pick a department with configured subjects |
| **On Track KPI shows `—` / `No plans yet`** | Institution has zero recurring plans (`total_plans === 0`) | Create your first plan in **Planner → `Create New Plan`** |
| **Resource download button missing in History Drawer** | Resource URL did not pass `safeResourceUrl` validation | Contact the instructor/support to re-upload using a valid `https://` URL |

---

## 5. Custom Runtime Environments (`/institution/environments`)

### 5.1 Route, Sidebar Path & Access
- **Route:** `/institution/environments`
- **Sidebar Path:** **Environments** (`activePage="Environments"`)
- **Access:** Authenticated **Institution Admin**
- **Header:** Title **`Environments`**, subtitle *`"Request custom runtime profiles for platform review"`*

> **Important Runtime Limitation Banner (`role="note"`):**
> *"Runtime limitation: requests can be reviewed and recorded, but this deployment has no image builder. Approved custom images are not built, selected, or run; execution uses the standard runtime."*

---

### 5.2 Complete UI & Options Reference Table

#### `Request a profile` Form

| Field Label | Constraints / Attributes | Placeholder | Required |
| :--- | :--- | :--- | :--- |
| **Short name (lowercase slug) \*** | `maxLength={40}`, `pattern="[a-z0-9][a-z0-9-]{1,39}"` | `"e.g., data-science"` | Yes |
| **Display name \*** | `maxLength={120}` | `"e.g., Data Science Lab"` | Yes |
| **Image reference \*** | `maxLength={255}` | `"e.g., registry.example.org/team/image:tag"` | Yes |
| **Python packages (optional, comma-separated)** | Free text | `"e.g., numpy==1.26, pandas"` | No |
| **System packages (optional, comma-separated)** | Free text | `"e.g., build-essential, libpq-dev"` | No |
| **Submit Button** | Label: **`Image Builder Unavailable`** *(**disabled** in this deployment; tooltip: `"Custom image building is disabled in this deployment"`)* | — | — |

#### `Profiles and requests` List

| Element | Details |
| :--- | :--- |
| **Header Control** | **`Refresh`** button |
| **Empty State** | `"No environment profiles yet"` |
| **Pagination** | Cards paginated at **`pageSize = 8`** (options: **`8`**, **`16`**, **`32`**) |
| **Profile Card Fields** | Origin badge (`Platform default` vs `Institution request`), status badge (`active` / `approved` = green, `rejected` / `failed` = red, other/pending = amber), `docker_image`, Python & system packages, optional **`Platform Review Note:`** |
| **Row Action** | **`Cancel Request`** button *(shown ONLY when `!profile.is_platform_default && profile.build_status === 'pending'`)* → opens confirm modal **`"Cancel environment request?"`** |

---

### 5.3 Detailed Step-by-Step "How to Use" Workflows

1. **Inspect existing profiles and requests:** Open **Environments** (`/institution/environments`), review the runtime limitation banner, and browse cards under **`Profiles and requests`**. Adjust page size (`8`, `16`, `32`) or click **`Refresh`** to fetch the latest review notes.
2. **Cancel a pending institution request:** On a card showing **`Institution request`** with a pending status, click **`Cancel Request`**, then confirm in the **`"Cancel environment request?"`** dialog.
3. **Requesting a custom image (when builder is enabled):** In a deployment with an image builder active, fill **`Short name`**, **`Display name`**, **`Image reference`**, and optional comma-separated Python/system packages. In the current deployment, all lab executions run on the standard runtime.

---

### 5.4 Edge Cases, Guards & Troubleshooting

| Symptom / Guard | Cause | Resolution |
| :--- | :--- | :--- |
| **`Image Builder Unavailable` button is disabled** | This deployment has no image builder configured | Expected; lab execution uses the standard runtime. Contact platform ops if a specialized runtime is required |
| **`Cancel Request` button missing on a card** | Profile is a **`Platform default`** or its `build_status` is no longer `pending` | Only pending institution-submitted requests can be cancelled |
| **Short name validation error** | Contains uppercase letters, spaces, underscores, or starts with a hyphen | Match regex `[a-z0-9][a-z0-9-]{1,39}` (2–40 lowercase alphanumeric/hyphen characters) |

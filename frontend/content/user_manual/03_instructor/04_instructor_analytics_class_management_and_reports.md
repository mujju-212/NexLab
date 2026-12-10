# Chapter 04: Instructor Analytics, Class Management, Reports & Preferences

> **Audience:** Faculty & Lab Instructors  
> **Portal Scope:** `/instructor/analytics`, `/instructor/management`, `/instructor/classes`, `/instructor/students`, `/instructor/reports`, `/instructor/announcements`, `/instructor/settings`, `/instructor/profile`  
> **Purpose:** Exhaustive, page-by-page, option-by-option, click-by-click operational manual grounded directly in the NexLab Instructor Portal interface.

---

## Table of Contents

1. [Legacy & Convenience Redirect Routes (`/instructor/classes` & `/instructor/students`)](#1-legacy--convenience-redirect-routes)
2. [Instructor Analytics (`/instructor/analytics`)](#2-instructor-analytics-instructoranalytics)
3. [Class Management (`/instructor/management`)](#3-class-management-instructormanagement)
4. [Custom Reports & Academic Dossier Studio (`/instructor/reports`)](#4-custom-reports--academic-dossier-studio-instructorreports)
5. [Announcements (`/instructor/announcements`)](#5-announcements-instructorannouncements)
6. [Teaching Settings & Defaults (`/instructor/settings`)](#6-teaching-settings--defaults-instructorsettings)
7. [My Profile (`/instructor/profile`)](#7-my-profile-instructorprofile)

---

## 1. Legacy & Convenience Redirect Routes

Two legacy instructor URLs automatically redirect to their unified destinations. Bookmark the target routes instead of the legacy URLs.

### 1.1 `/instructor/classes`

1. **Route, Sidebar Path & Access**
   - **URL:** `/instructor/classes`
   - **Sidebar Path:** Redirects automatically — use **Management** in the left sidebar.
   - **Access:** Authenticated Instructor role.
   - **Behavior:** Server-side redirect directly to `/instructor/management`.

2. **Complete UI & Options Reference Table**
   | Element | Exact Label / Behavior | Notes |
   | :--- | :--- | :--- |
   | Automatic Redirect | Server redirect → `/instructor/management` | No intermediate page or UI is rendered. |

3. **Detailed Step-by-Step "How to Use" Workflows**
   1. Navigate to `/instructor/classes` via a bookmark or external link.
   2. NexLab immediately forwards your browser to `/instructor/management` where you can manage cohorts, interventions, deadline relief, and attendance.

4. **Edge Cases, Guards & Troubleshooting Table**
   | Symptom | Cause | Resolution |
   | :--- | :--- | :--- |
   | Browser lands on `/instructor/management` | Expected server-side redirect | Update any saved bookmarks to `/instructor/management`. |

### 1.2 `/instructor/students`

1. **Route, Sidebar Path & Access**
   - **URL:** `/instructor/students`
   - **Sidebar Path:** Redirects automatically — use **Analytics → Students** in the left sidebar.
   - **Access:** Authenticated Instructor role.
   - **Behavior:** Client-side router replacement to `/instructor/analytics?tab=students`.

2. **Complete UI & Options Reference Table**
   | Element | Exact Label / Behavior | Notes |
   | :--- | :--- | :--- |
   | Automatic Redirect | Client `replace` → `/instructor/analytics?tab=students` | Displays a minimal transition screen until the Analytics Students tab loads. |

3. **Detailed Step-by-Step "How to Use" Workflows**
   1. Navigate to `/instructor/students` via a saved link.
   2. Wait briefly for the client router to replace the URL with `/instructor/analytics?tab=students`.
   3. Use the **Students** tab inside Instructor Analytics for roster inspection, filtering, and opening individual Student 360° dossiers.

4. **Edge Cases, Guards & Troubleshooting Table**
   | Symptom | Cause | Resolution |
   | :--- | :--- | :--- |
   | URL changes to `/instructor/analytics?tab=students` | Expected client-side redirect | Bookmark `/instructor/analytics?tab=students` directly to skip the redirect flash. |
   | Back button does not return to `/instructor/students` | Uses `router.replace` to avoid redirect loops | Use the sidebar tabs to navigate between instructor views. |

---

## 2. Instructor Analytics (`/instructor/analytics`)

### 2.1 Route, Sidebar Path & Access
- **URL:** `/instructor/analytics`
- **Supported Query Parameters:**
  - `?tab=` — Active tab ID (`today` / alias `overview`, `students`, `experiments`, `trends`, `mastery`, `engagement`, `integrity`, `rankings`, `ai-usage`)
  - `?ss=` — Preselected section-subject scope ID
  - `?days=` — Time window in days (`7`, `14`, `30`, `60`, `90`, `3650`)
  - `?exp=` — Preselected experiment ID
- **Sidebar Path:** **Analytics** (`InstructorShell` active item: `Analytics`).
- **Access:** Authenticated Instructor role (scoped strictly to sections and subjects assigned to the logged-in instructor).
- **Dynamic Page Header:**
  - Title displays **Students** when `tab=students`; otherwise displays **Instructor Analytics**.
  - Subtitle updates dynamically based on the active tab (`students`, `integrity`, `engagement`, `mastery`, `trends`, or default overview subtitle).

### 2.2 Complete UI & Options Reference Table

#### Primary Navigation Tabs (`TABS`)
| Tab Label | Query Value (`?tab=`) | Purpose |
| :--- | :--- | :--- |
| **Overview** | `today` (alias: `overview`) | Default landing snapshot of cohort performance, risk alerts, and daily lab activity. |
| **Students** | `students` | Full student directory and individual performance view. Hides the 5-step cascading filter bar. |
| **Experiments** | `experiments` | Experiment-by-experiment score averages, completion rates, and difficulty breakdown. |
| **Trends** | `trends` | Longitudinal performance and activity curves across the selected time window. |
| **Mastery** | `mastery` | Concept-level mastery scores, strengths, and weak-area diagnostics. |
| **Engagement** | `engagement` | Active coding time, submission cadence, and session participation metrics. |
| **Integrity** | `integrity` | Proctoring alerts, tab-switch flags, copy/paste events, and plagiarism/AST review queue. |
| **Rankings** | `rankings` | Cohort leaderboard and comparative percentile standings. |
| **AI Usage** | `ai-usage` | Socratic AI hint requests, frequency per student/experiment, and hint strictness patterns. |

#### 5-Step Cascading Filter Bar *(Hidden on the `Students` tab)*
On mobile viewports, the filter bar collapses into a summary bar showing **Filters ({n})** / **Close**.

| Filter Order | Exact Label | Default Value | Option Format / Behavior |
| :--- | :--- | :--- | :--- |
| 1 | **Academic Year** | `All Years` | `All Years` + years derived from your assigned sections. Changing this resets downstream selections if incompatible. |
| 2 | **Department** | `All Departments` | `All Departments` + `{Department Name} ({Code})`. |
| 3 | **Section** | `All Sections ({count})` | `All Sections ({count})` + `Section {Name} ({count} Students)`. |
| 4 | **Subject** | `All Subjects` (or `All {Section} Subjects`) | Dynamically filtered to subjects assigned within the selected section. |
| 5 | **Experiment / Lab** | `All Experiments` (or `All {Subject} Experiments`) | Dynamically filtered to experiments belonging to the selected subject. |

#### Secondary Control & Action Bar
| Control / Button | Exact Label | Options / Default | Behavior |
| :--- | :--- | :--- | :--- |
| Scope Pills | Active Scope indicators | Hidden when all filters are `All` | Displays chips for every active filter dimension. |
| Reset Button | **Reset Filters** | Shown only when at least one filter is active | Clears all 5 cascading filters back to their default `All` values. |
| Time Window | **Window:** dropdown | `Last 7 Days` (`7`), `Last 14 Days` (`14`), **`Last 30 Days` (`30`, default)**, `Last 60 Days` (`60`), `Last 90 Days` (`90`), `All Time (Archived)` (`all_time` / `3650`), `Custom Range` (`custom`) | Selecting `Custom Range` reveals **Start** and **End** date inputs. Syncs to `?days=`. |
| Refresh Button | **Refresh** | Always visible | Invalidates and re-fetches data for the **currently active tab only** (does not reload unrelated tabs). |
| Export Button | **Export Report** | Always visible | Triggers a tab-aware CSV download matching the current filter scope and active tab data. |
| Student Slide-Over | **Student360Drawer** | Available on all tabs except `Students` | Opens when clicking any student name/row in charts or tables. Displays full academic, attendance, and risk summary without leaving the page. |

### 2.3 Detailed Step-by-Step "How to Use" Workflows

#### Workflow A: Narrowing Analytics to a Specific Section, Subject, and Lab
1. Open **Analytics** from the sidebar (`/instructor/analytics`).
2. Confirm you are **not** on the **Students** tab (the 5-step filter bar is hidden on `Students`).
3. Select **Academic Year** → **Department** → **Section** → **Subject** → **Experiment / Lab** from left to right.
   - On mobile screens, tap **Filters** (or **Filters ({n})**) first to expand the ribbon, make your selections, then tap **Close**.
4. Review the **Active Scope** pills below the ribbon to verify which cohort slice is loaded.
5. To clear all selections at once, click **Reset Filters**.

#### Workflow B: Changing the Reporting Time Window
1. Click the **Window:** dropdown in the secondary bar.
2. Choose a preset window (`Last 7 Days`, `Last 14 Days`, `Last 30 Days`, `Last 60 Days`, `Last 90 Days`, or `All Time (Archived)`).
3. To inspect a specific academic period:
   - Select **Custom Range**.
   - Pick the **Start** date and **End** date in the inputs that appear.
4. Wait for the active tab's charts and tables to update.

#### Workflow C: Investigating Proctoring Flags & AI Hint Usage
1. Click the **Integrity** tab (`?tab=integrity`) to inspect proctoring events, tab switches, or flagged submissions.
2. Click the **AI Usage** tab (`?tab=ai-usage`) to review Socratic AI hint consumption across students and labs.
3. Click any student's name in either view to open the **Student360Drawer** and inspect their overall attendance, mastery, and recent attempts side-by-side.

#### Workflow D: Refreshing or Exporting the Active Tab
1. Configure your desired filters and **Window:**.
2. Click **Refresh** to force a fresh fetch of the active tab's live backend metrics.
3. Click **Export Report** to download a CSV file scoped specifically to the active tab and selected filters.

### 2.4 Edge Cases, Guards & Troubleshooting Table

| Symptom | Cause | Resolution |
| :--- | :--- | :--- |
| 5-step cascading filter bar disappears | You are viewing the **Students** tab | Switch to `Overview`, `Experiments`, `Trends`, `Mastery`, `Engagement`, `Integrity`, `Rankings`, or `AI Usage` to use the cascading filter bar. |
| Downstream filter dropdown looks empty | Parent filter (Year / Department / Section) has no matching assignments | Click **Reset Filters** and re-select top-down starting with **Academic Year**. |
| Older archived sessions do not show | Default **Window:** is `Last 30 Days` | Change **Window:** to `Last 90 Days`, `All Time (Archived)`, or `Custom Range`. |
| `Refresh` doesn't update another tab's cached view | By design, `Refresh` invalidates only the active tab's query key | Switch to the other tab and click **Refresh** there if you need fresh data. |
| Clicking a link with `?tab=overview` works | `overview` is an accepted alias for `today` | Both `?tab=today` and `?tab=overview` open the **Overview** tab. |

---

## 3. Class Management (`/instructor/management`)

### 3.1 Route, Sidebar Path & Access
- **URL:** `/instructor/management`
- **Supported Query Parameters:** `?tab=` (`overview`, `students`, `concept-mastery`, `early-warnings`, `interventions`, `deadline-relief`, `attendance`, `analytics`).
- **Sidebar Path:** **Management** (`InstructorShell` active item: `Management`).
- **Access:** Authenticated Instructor role (scoped strictly to assigned sections and subjects).
- **Header:** Dynamic title and subtitle per active tab, plus a **Term badge** showing the currently selected Academic Year.

### 3.2 Complete UI & Options Reference Table

#### 5-Level `CascadingFilterBar`
On mobile viewports, collapses to a summary bar displaying `Scope: ...` and a **Filters ({n})** / **Close** toggle.

| Level | Exact Label | Default | Options |
| :--- | :--- | :--- | :--- |
| 1 | **Department** | `All Departments ({n})` | All Departments + assigned departments |
| 2 | **Academic Year** | Auto-defaults to **latest year** | `All Years` + available academic years |
| 3 | **Batch** | `All Batches ({n})` | All Batches + matching batches |
| 4 | **Section** | `All Sections ({n})` | All Sections + matching sections |
| 5 | **Subject** | `All Subjects ({n})` | All Subjects + matching subjects |

#### 8 Management Tabs (`TabNavigation`)
| Tab Label | Query Value (`?tab=`) | Exact KPI Cards, Charts, Controls & Actions |
| :--- | :--- | :--- |
| **Overview** | `overview` | **5 KPI Cards:** `Total Students`, `At Risk` (with `critical · high · watch` breakdown), `Class Average` (with delta badge & graded student count), `Attendance (Live Labs)`, `Average Completion`.<br>**3-Column Lower Grid:** `Risk Distribution` donut chart (auto-adds `Unassessed` slice if counts don't reconcile with total students), `Performance Trend` line chart (`Class average` vs `At-risk average`), `Recent Interventions` (latest 4 records with `Open`/`Closed` badge and **View All** button jumping to Interventions tab). |
| **Students** | `students` | **Search Box:** `Search by name, roll number or email...`<br>**Segment Pills:** `All ({n})`, `At Risk ({n})` (critical + high), `Needs Attention ({n})` (watch), `Performing Well ({n})` (ok/low).<br>**Sort Dropdown (`Sort students`):** `Sort: Name (A–Z)` (default), `Sort: Highest Score`, `Sort: Lowest Score`, `Sort: Lowest Attendance`, `Sort: Highest Progress`.<br>**Button:** **Export CSV** (downloads `class-students.csv`; disabled when filtered list is empty).<br>**Table Columns:** `#`, `Student`, `Risk`, `Overall Progress`, `Attendance`, `Avg. Score`, `Last Active`, `Actions`.<br>**Row Actions:** **Intervene**, **Relief**, **View** (opens `Student360Drawer`). Mobile cards show **Dossier 360° →**. |
| **Concept Mastery** | `concept-mastery` | **Left Pane (`Concepts`):** `Mastery rate` label, **Search concepts...** input, clickable concept list showing `%` and `(mastered/total)` ratio.<br>**Right Pane (`Student × Experiment Heatmap`):** Selected concept pill, **Filter experiments** dropdown (`All Experiments ({n})`, `Exp 1 – 4`, `Exp 5 – 8` when >4 experiments exist), **Show All ({n})** / **Show Top 10** toggle (shown when >10 students).<br>**Color Legend:** `High (> 75%)`, `Medium (50–74%)`, `Low (< 50%)`, `Not Attempted`. Clicking any student name opens `Student360Drawer`. |
| **Early Warnings** | `early-warnings` | **5 Risk Metric Banners:** `At Risk Students` (critical+high+watch), `Critical Risk` (`Immediate review needed`), `High Risk` (`Declining performance`), `Watch` (`Early subtle triggers`), `Needs Attention` (critical+high `Actionable student cohort`).<br>**Table Columns:** `#`, `Student`, `Risk`, `Warning Signals` (tags), `Details`, `Trend` (mini SVG sparkline), `Actions`.<br>**Row Actions:** **Intervene**, **Relief**, **View**. Mobile cards show **Log Intervention** and **Dossier 360° →**. |
| **Interventions** | `interventions` | **Search Box:** `Search student, roll number, or action...`<br>**Status Filter:** `All Status`, `Open`, `Closed`.<br>**Primary Button:** **+ Add Intervention** (opens `AddInterventionModal`).<br>**4 KPI Cards:** `Open Interventions`, `Pending Follow-up` (open records whose follow-up date has arrived), `Closed This Term`, `Success Rate` (% of closed marked `improved`).<br>**Inline Resolve Panel** (opens on **Resolve**): **Intervention outcome** dropdown (`Improved`, `No Change`, `Worsened`), `Optional outcome note...` input, **Confirm**, **Cancel**.<br>**Table Columns:** `#`, `Student`, `Action Type`, `Assigned To`, `Target Date`, `Status`, `Outcome`, `Actions` (**Resolve** for open items, **View** for closed items). |
| **Deadline Relief** | `deadline-relief` | **Search Box:** `Search students or experiments...`<br>**Experiment Filter:** `All Experiments ({n})` + all experiments.<br>**Status Filter:** `All Status`, `Active`, `Expired`.<br>**Primary Button:** **+ Grant Relief** (opens `GrantReliefModal`).<br>**Table Columns:** `#`, `Student`, `Experiment`, `Type` (`Excused Absence` or `Extension`), `Original Deadline`, `New Deadline`, `Reason`, `Status` (`Active`/`Expired`), `Actions` (**View**, **Revoke**). |
| **Attendance** | `attendance` | **2 Visual Summary Cards:** `Overall Attendance` (% + progress bar) and `Attendance Status Distribution` (donut chart + legend grid + **Export CSV** button downloading `cohort-attendance.csv`).<br>**Table Columns:** `#`, `Student`, `Attendance %` (green ≥75%, amber 60–74%, red <60%), `Present`, `Absent`, `Excused`, `Actions` (**View**). |
| **Analytics** | `analytics` | **4 Charts (derived strictly from live cohort heatmap/trends):** `Performance Trend` (`Class avg`, `At-risk avg`, `Top 25%`), `Attendance Trend` (`Mean % per Lab`), `Grade Distribution` (`0-20`, `20-40`, `40-60`, `60-80`, `80-100` score buckets), `Concept Difficulty` (`Struggle / Fail rate` — % of students scoring `< 40` on each experiment, horizontal bar chart, top 8). |

#### Modals & Drawers
| Modal / Drawer | Exact Field Labels | Values / Defaults / Validation | Buttons |
| :--- | :--- | :--- | :--- |
| **`AddInterventionModal`** | **Student** | Required dropdown of students in scope | **Cancel**, **Save Intervention** |
| | **Action Type** | `1:1 Diagnostic Review` (`1_on_1_review`), `Remedial Practice Assigned` (`practice_assignment`), `Targeted Deadline Extension` (`deadline_extension`), `Guardian Contact` (`contacted_guardian`), `Academic Counseling` (`counseling`), `Peer Tutor / TA Pairing` (`peer_tutoring`), `Direct Mentorship Talk` (`talked_to_student`), `Curated Study Resources` (`resources_shared`) | |
| | **Target / Follow-up Date** | HTML `date` picker | |
| | **Intervention Notes / Plan** | Multi-line textarea | |
| | **Notify student immediately via Notification Bell** | Checkbox (default: **Checked / `true`**) | |
| **`GrantReliefModal`** | **Student** | Required dropdown of students in scope | **Cancel**, **Grant Relief** |
| | **Experiment / Lab** | Required dropdown of experiments | |
| | **New Extended Deadline** | Required `datetime-local` picker | |
| | **Primary Reason** | **`Medical Leave` (default)**, `Health Issue`, `Exam Conflict`, `Personal Issue`, `Family Event`, `Technical Difficulty`, `Academic Accommodations`, `Other` (reveals **Specify Reason** text input) | |
| | **Mark as Excused Absence / Penalty Waiver** | Checkbox (default: **Unchecked / `false`**) | |
| **`Student360Drawer`** | Global slide-over | Opens from any student name, **View**, or **Dossier 360° →** button | Close icon |

### 3.3 Detailed Step-by-Step "How to Use" Workflows

#### Workflow A: Filtering Your Class Roster & Exporting CSV
1. Open **Management** (`/instructor/management`). Note that **Academic Year** automatically selects the latest year.
2. Adjust **Department**, **Academic Year**, **Batch**, **Section**, and **Subject** as needed.
3. Click the **Students** tab (`?tab=students`).
4. Optionally filter by clicking a segment pill (`All`, `At Risk`, `Needs Attention`, or `Performing Well`) or typing into **Search by name, roll number or email...**.
5. Pick a sort order from the **Sort students** dropdown (e.g., `Sort: Lowest Attendance` or `Sort: Lowest Score`).
6. Click **Export CSV** to download `class-students.csv`.

#### Workflow B: Logging & Resolving a Student Intervention
1. From **Students** or **Early Warnings**, click **Intervene** on a student row — *or* open the **Interventions** tab and click **+ Add Intervention**.
2. In **`AddInterventionModal`**:
   - Confirm or select **Student**.
   - Choose an **Action Type** (e.g., `1:1 Diagnostic Review`).
   - Pick a **Target / Follow-up Date**.
   - Write your plan in **Intervention Notes / Plan**.
   - Leave **Notify student immediately via Notification Bell** checked if you want the student alerted right away; uncheck it for internal faculty-only tracking.
   - Click **Save Intervention**.
3. Later, when ready to close the case, open **Interventions** and click **Resolve** on the open row.
4. In the inline Resolve panel:
   - Choose the **Intervention outcome** (`Improved`, `No Change`, or `Worsened`).
   - Enter an optional note in **Optional outcome note...**.
   - Click **Confirm**.

#### Workflow C: Granting & Revoking Deadline Relief
1. From **Students** or **Early Warnings**, click **Relief** on a student row — *or* open **Deadline Relief** and click **+ Grant Relief**.
2. In **`GrantReliefModal`**:
   - Select **Student** and **Experiment / Lab**.
   - Set **New Extended Deadline** (date and time).
   - Select **Primary Reason**. If you choose **Other**, fill in the **Specify Reason** input that appears.
   - Check **Mark as Excused Absence / Penalty Waiver** if late penalties should be waived and absence excused.
   - Click **Grant Relief**.
3. To cancel an extension later:
   - Go to **Deadline Relief**, locate the row, and click **Revoke**.
   - In the browser confirmation dialog (`Revoke deadline relief for <Student> on "<Experiment>"?`), click **OK**.

#### Workflow D: Inspecting Concept Mastery & Early Warnings
1. Click **Concept Mastery** (`?tab=concept-mastery`).
2. Search or click a concept on the left pane to highlight its mastery rate and `(mastered/total)` ratio.
3. On the right heatmap, use **Filter experiments** (`All Experiments`, `Exp 1 – 4`, `Exp 5 – 8`) and **Show All ({n})** / **Show Top 10** to scan scores.
4. Switch to **Early Warnings** (`?tab=early-warnings`) to review students flagged with warning signal tags and sparkline trends, and click **Intervene**, **Relief**, or **View** directly.

### 3.4 Edge Cases, Guards & Troubleshooting Table

| Symptom | Cause | Resolution |
| :--- | :--- | :--- |
| **Export CSV** button is disabled in `Students` tab | Current search/segment filter returned `0` students | Clear the search box or select the **All** segment pill. |
| **Export CSV** button is missing in `Attendance` tab | Only renders when `studentList.length > 0` | Broaden your cascading filters to include a section with attendance records. |
| `Unassessed` slice appears in `Overview` Risk Distribution donut | Some enrolled students are not yet placed in `Critical`, `High`, `Watch`, or `On Track` bands | Expected reconciliation behavior so donut counts sum to `Total Students`. |
| `Exp 5 – 8` option is missing in `Concept Mastery` | Only shown when the scope has more than 4 experiments | Normal when a subject has 4 or fewer experiments. |
| `Show All` toggle is missing in `Concept Mastery` | Only shown when `heatmapRows.length > 10` | Normal for cohorts of 10 or fewer students. |
| Empty sparkline (`—`) in `Early Warnings` | Student has fewer than 2 numeric trend points | Normal for newly enrolled students or early in the term. |
| `Revoke` asks for confirmation | Guarded by a native `window.confirm` dialog | Click **OK** to permanently revoke the extension, or **Cancel** to keep it. |
| `Attendance` donut/table has `—` instead of percentages | No live lab sessions recorded for the selected scope | Verify that live lab attendance has been recorded or check **Reports → Session Attendance Register**. |

---

## 4. Custom Reports & Academic Dossier Studio (`/instructor/reports`)

### 4.1 Route, Sidebar Path & Access
- **URL:** `/instructor/reports`
- **Sidebar Path:** **Reports** (`InstructorShell` active item: `Reports`).
- **Page Title:** `Custom Reports & Academic Dossier Studio`
- **Header Help Button:** **How to use?** (opens an interactive guide modal).
- **Access:** Authenticated Instructor role (scoped to assigned sections and subjects).

### 4.2 Complete UI & Options Reference Table

#### 5-Level Cascading Filter Bar
| Level | Exact Label | Default / Behavior |
| :--- | :--- | :--- |
| 1 | **Department** | `All Departments` |
| 2 | **Academic Year** | `All Academic Years` |
| 3 | **Batch** | `All Batches ({n})` |
| 4 | **Section** | `All Sections ({n})` |
| 5 | **Subject** | Auto-selects the first available subject |

#### 3 Studio Mode Switcher Cards
| Mode Card Label | Mode Key | Purpose |
| :--- | :--- | :--- |
| **Subject & Section Custom Reports** | `subject` | Live gradebook table, rubric breakdown toggles, batch report generator (R1–R9), and Generated Reports Queue. |
| **Individual Student Dossier** | `student` | Single-student transcript, KPI tiles, Curriculum Assessment Ledger, and Concept Mastery & Diagnostic Radar. |
| **Session Attendance Register** | `attendance` | Session-by-session turnout KPIs, attendance table, printable ledger, and audited status **Override** workflow. |

#### Mode 1: `Subject & Section Custom Reports`
| Element / Control | Exact Label | Options / Default / Behavior |
| :--- | :--- | :--- |
| Toolbar Buttons | **Settings**, **Preview**, **Print / Save PDF**, **Export PDF / Excel**, **Export CSV** | `Export PDF / Excel` queues a `gradebook` batch job. `Preview` opens the **Gradebook Print Preview** modal. `Settings` opens the **Report & Export Settings** modal. |
| Breakdown Toggle | **Include Rubric Breakdown** | Switch (default: **ON / `true`**). When ON, reveals sub-toggles: **Auto Test Cases %**, **Oral Viva %**, **Manual %**. |
| Extra Toggles | **Timestamps**, **Feedback Notes** | Toggles inclusion of submission timestamps and evaluator feedback notes. |
| Gradebook Columns | Checkboxes (`Select all students on this page`), `#`, `Student & Roll No.`, `Exp {n} ({weightage})` (with optional `TC` / `Viva` / `Man` / `Total` sub-columns), `Total Points`, `% Alloc.`, `Status`, `Actions` | Status badges: **`Good`** (`≥ 75%` / `ok`), **`Needs Improvement`** (`≥ 50%` / `watch`), **`At Risk`** (`< 50%`). Row action: **View Dossier →**. |
| Pagination | Rows per page | `5`, **`10` (default)**, `25`, `50`. |

##### Batch Report Generator & All 9 Report Types (`REPORT_REGISTRY`)
| Control | Exact Label | Options / Default |
| :--- | :--- | :--- |
| Report Type | **Report Type** | `R1`–`R9` (see registry table below) |
| Audience | **Audience** | `Internal (Department)`, `Accreditation (NBA/NAAC)`, `Student-Facing` |
| File Format | **File Format** (radios) | `PDF`, `Excel (XLSX)`, `CSV`, `All Formats` |
| Generate Button | **Generate Report Workbook** (changes to **Export {n} Selected** when rows are checked) | Submits an asynchronous generation job to the Generated Reports Queue. |

| Code | Report Name | Internal Key | Primary Purpose |
| :--- | :--- | :--- | :--- |
| **R1** | **Subject Gradebook** | `gradebook` | Full section-subject matrix of experiment scores and totals. |
| **R2** | **Experiment-wise Performance** | `experiment_performance` | Per-experiment averages, completion, and difficulty metrics. |
| **R3** | **At-Risk Roster** | `at_risk` | Filtered roster of struggling and flagged students for remediation. |
| **R4** | **Accreditation Template** | `accreditation_template` | Outcome-aligned format suitable for NBA/NAAC submissions. |
| **R5** | **Individual Student Dossier** | `student_progress` | Formal single-student progress transcript. |
| **R6** | **Attendance Register** | `session_summary` | Session-wise attendance turnout summary. |
| **R7** | **Assessment Summary** | `viva_consolidated` | Consolidated viva and manual/automated assessment scores. |
| **R8** | **Custom Report (Advanced)** | `custom_report` | Tailored column/rubric selection based on studio settings. |
| **R9** | **Overall Instructor Summary** | `overall_summary` | High-level rollup across assigned classes and subjects. |

##### Generated Reports Queue
| Element | Exact Label / Behavior | Notes |
| :--- | :--- | :--- |
| Retention Window | **Available for 7 days** | Download files before expiry or re-generate. |
| Auto-Polling | Automatic every **2 seconds (`2000ms`)** | Active while any job status is `pending` or `generating`. |
| Filter Dropdown | `All Report Types` + `R1`–`R9` | Filters queue history by report type. |
| Queue Actions | **Refresh**, format buttons (**CSV**, **XLSX**, **PDF**), **Download ↓** | Download individual formats once the job completes. |

#### Mode 2: `Individual Student Dossier`
| Element | Exact Label | Behavior |
| :--- | :--- | :--- |
| Student Search | `Search student or roll no…` | Filters the student selector dropdown. |
| Student Switcher | Student dropdown + **Prev** / **Next** buttons | Quickly step through students in the active cohort. |
| Action Buttons | **Print / Save Dossier PDF**, **Export Student CSV**, **Generate Formal Transcript** (`student_progress`) | Generates printable, CSV, or formal queued transcript outputs. |
| Hero Card | Student header + **PDF**, **XLSX**, **CSV** export buttons | Direct one-click format exports for the selected student. |
| 4 KPI Tiles | **Assessments Completed**, **Lab Attendance Rate**, **Pending Evaluations**, **Integrity & Focus** | Snapshot metrics for the selected student. |
| Detail Panels | **Curriculum Assessment Ledger**, **Concept Mastery & Diagnostic Radar** | Full lab-by-lab score ledger and visual radar chart of concept strengths. |

#### Mode 3: `Session Attendance Register`
| Element | Exact Label | Options / Behavior |
| :--- | :--- | :--- |
| Session Picker | **Select Lab Session:** dropdown | Lists live lab sessions for the selected subject/section. |
| Action Buttons | **Print Attendance Ledger**, **Export Attendance CSV** | Prints or downloads the selected session's attendance register. |
| 6 KPI Tiles | **Enrolled**, **Recorded**, **Present / Late**, **Absent**, **Unrecorded**, **Turnout Rate** | `Turnout Rate` formula: `(present + late × 0.8 + partial × 0.6) / recorded`. |
| Search & Filter | `Search name or roll no…` + Status dropdown | `All Statuses`, `Present`, `Late`, `Absent`, `Not Recorded`. |
| Table Pagination | Rows per page | `5`, **`10` (default)**, `25`, `50`, `100`. |
| Row Action | **Override** | Opens the **Override Attendance Status** modal for that student and session. |

#### Studio Modals
| Modal Title | Controls & Defaults |
| :--- | :--- |
| **How to use?** | Step-by-step usage guide overlay. |
| **Report & Export Settings** | **Default Export Format** dropdown; checkboxes for **institutional letterhead header**, **signature block**, **Auto Test Case scores**, **Viva scores**, **Manual scores**. |
| **Gradebook Print Preview** | Formatted print-ready preview matching current toggles before printing/saving PDF. |
| **Override Attendance Status** | **New Status** dropdown: `Present (Full Credit)`, `Late (Partial 80% Credit)`, `Partial Participation (60% Credit)`, `Absent (0% Credit)`.<br>**Override Reason (Audit Log)** input (default: `Verified presence in lab session`).<br>Button: **Save Override**. |

### 4.3 Detailed Step-by-Step "How to Use" Workflows

#### Workflow A: Generating a Batch Report (R1–R9)
1. Open **Reports** (`/instructor/reports`) and set the 5-level cascading filters (**Department → Academic Year → Batch → Section → Subject**).
2. Stay on the **Subject & Section Custom Reports** card.
3. Optionally check specific student rows to restrict the export (the button changes to **Export {n} Selected**).
4. In the **Batch Report Generator**:
   - Choose a **Report Type** (`R1`–`R9`).
   - Select **Audience** (`Internal (Department)`, `Accreditation (NBA/NAAC)`, or `Student-Facing`).
   - Select **File Format** (`PDF`, `Excel (XLSX)`, `CSV`, or `All Formats`).
   - Click **Generate Report Workbook** (or **Export {n} Selected**).
5. Watch the **Generated Reports Queue** below — it polls automatically every 2 seconds until complete.
6. Click **CSV**, **XLSX**, **PDF**, or **Download ↓** to save the generated file.

#### Workflow B: Customizing Letterhead & Rubric Columns Before Printing
1. In **Subject & Section Custom Reports**, toggle **Include Rubric Breakdown** ON to expose **Auto Test Cases %**, **Oral Viva %**, and **Manual %** toggles.
2. Toggle **Timestamps** and **Feedback Notes** as desired.
3. Click **Settings** to open **Report & Export Settings**.
4. Set your **Default Export Format** and toggle **institutional letterhead header**, **signature block**, **Auto Test Case scores**, **Viva scores**, and **Manual scores**.
5. Click **Preview** to inspect the **Gradebook Print Preview** modal, then click **Print / Save PDF**.

#### Workflow C: Viewing & Exporting an Individual Student Dossier
1. Click the **Individual Student Dossier** mode card (or click **View Dossier →** from any row in the Subject Gradebook).
2. Search via `Search student or roll no…` or step between learners using **Prev** / **Next**.
3. Review the 4 KPI tiles, **Curriculum Assessment Ledger**, and **Concept Mastery & Diagnostic Radar**.
4. Export using **Print / Save Dossier PDF**, **Export Student CSV**, **Generate Formal Transcript**, or the hero card's **PDF** / **XLSX** / **CSV** buttons.

#### Workflow D: Overriding a Student's Lab Attendance Status
1. Click the **Session Attendance Register** mode card.
2. Pick the session from **Select Lab Session:**.
3. Locate the student using `Search name or roll no…` or the Status filter (`All Statuses`, `Present`, `Late`, `Absent`, `Not Recorded`).
4. Click **Override** on the student's row.
5. In the **Override Attendance Status** modal:
   - Choose **New Status** (`Present (Full Credit)`, `Late (Partial 80% Credit)`, `Partial Participation (60% Credit)`, or `Absent (0% Credit)`).
   - Enter a clear justification in **Override Reason (Audit Log)** (defaults to `Verified presence in lab session`).
   - Click **Save Override**.
6. Verify that the **Turnout Rate** KPI tile and table badge update immediately.

### 4.4 Edge Cases, Guards & Troubleshooting Table

| Symptom | Cause | Resolution |
| :--- | :--- | :--- |
| Old generated report download fails or disappears | Reports expire after **7 days** | Re-run the report from the **Batch Report Generator**. |
| Job stays in `pending` / `generating` | Server queue is still building PDF/XLSX assets | Wait briefly; the queue auto-polls every 2 seconds. Click **Refresh** if needed. |
| `Turnout Rate` doesn't match raw Present % | Formula weights Late as **0.8** and Partial as **0.6** divided by `Recorded` (not `Enrolled`) | Use `Present / Late`, `Absent`, and `Unrecorded` tiles to inspect raw headcounts. |
| `Subject` auto-selects on load | Studio defaults to the first assigned subject so reports always have valid scope | Change **Department / Academic Year / Batch / Section / Subject** to target another class. |
| Sub-toggles (`Auto Test Cases %`, `Oral Viva %`, `Manual %`) are hidden | **Include Rubric Breakdown** switch is OFF | Turn **Include Rubric Breakdown** ON to reveal and toggle individual rubric columns. |

---

## 5. Announcements (`/instructor/announcements`)

### 5.1 Route, Sidebar Path & Access
- **URL:** `/instructor/announcements`
- **Sidebar Path:** **Announcements** (`InstructorShell` active item: `Announcements`).
- **Access:** Authenticated Instructor role. Receives real-time updates via Socket.IO (`new_announcement` event).

### 5.2 Complete UI & Options Reference Table

#### Left Panel: Composer Card (`Compose Class Notice` / `Edit Announcement`)
| Field / Control | Exact Label | Options / Constraints / Default |
| :--- | :--- | :--- |
| Audience | **Assigned class** dropdown | Required when creating a new notice. Lists your assigned section-subjects. |
| Priority | **Priority** chips | `Normal`, `Important`, `Urgent` |
| Category | **Category** chips | `General`, `Cancellation`, `Schedule`, `Exam`, `Event` |
| Title | **Title** | Required, **max 255 characters** |
| Message | **Message** | Required to send or schedule, **max 20,000 characters** |
| Attachment | **Attachment** | Accepts PDF, Image, Video, Audio, or Document files (enforces `MAX_ANNOUNCEMENT_FILE_MB` limit). |
| Pin Option | **Pin to top of class feed** | Checkbox |
| Scheduling | **Schedule for later** | Checkbox — when checked, reveals a `datetime-local` input. |
| Action Buttons | **Save Draft**, **Send to Class** / **Schedule Notice** / **Save Changes** / **Publish Now** / **Update Schedule** | Button label adapts dynamically based on whether you are creating, editing, saving a draft, or scheduling. |

#### Right Panel: Announcement Feed
| Control | Exact Label | Options / Behavior |
| :--- | :--- | :--- |
| Refresh | **Refresh** | Reloads the announcement feed from the server. |
| Filter Tabs | **All ({n})**, **Institution Notices**, **My Class Posts**, **Drafts & Scheduled ({n})** | Segments the feed by origin and publishing state. |
| Search Box | `Search title, message, or audience...` | Filters displayed announcement cards live. |
| Own Post Actions | **Publish** *(drafts only)*, **Pin** / **Unpin**, **Edit**, **Delete** *(danger confirm)* | Available only on notices you authored. |
| Other Posts Actions | **Like** toggle, **Mark read** | Available on notices authored by institution admins or peers. |

### 5.3 Detailed Step-by-Step "How to Use" Workflows

#### Workflow A: Posting an Immediate Class Announcement
1. Open **Announcements** (`/instructor/announcements`).
2. In **Compose Class Notice**:
   - Select the target class in **Assigned class**.
   - Click a **Priority** chip (`Normal`, `Important`, or `Urgent`).
   - Click a **Category** chip (`General`, `Cancellation`, `Schedule`, `Exam`, or `Event`).
   - Enter **Title** (≤ 255 characters) and **Message** (≤ 20,000 characters).
   - Optionally attach a file (PDF/Image/Video/Audio/Doc within the size limit).
   - Optionally check **Pin to top of class feed**.
   - Leave **Schedule for later** unchecked.
3. Click **Send to Class**.

#### Workflow B: Saving a Draft or Scheduling for Later
1. Fill out the composer fields.
2. To save as a draft: click **Save Draft**. Find it later under **Drafts & Scheduled ({n})** and click **Publish** (or **Edit** → **Publish Now**).
3. To schedule: check **Schedule for later**, choose the future date and time in the `datetime-local` field, and click **Schedule Notice**.

#### Workflow C: Editing, Pinning, or Deleting Your Post
1. Locate your notice in **My Class Posts** or **All ({n})**.
2. Click **Pin** / **Unpin** to toggle feed pinning.
3. Click **Edit** to load the notice into the left composer (`Edit Announcement`), update fields, and click **Save Changes** (or **Update Schedule** for scheduled notices).
4. Click **Delete** and confirm the danger prompt to remove the notice permanently.

#### Workflow D: Reviewing Institution Notices
1. Click the **Institution Notices** tab to filter for admin/college-wide broadcasts.
2. Click **Mark read** to acknowledge receipt, or click the **Like** toggle to react.

### 5.4 Edge Cases, Guards & Troubleshooting Table

| Symptom | Cause | Resolution |
| :--- | :--- | :--- |
| Cannot click **Send to Class** / **Schedule Notice** | Missing required **Assigned class**, **Title**, or **Message** | Ensure all three fields are populated (note: drafts require less, but sending/scheduling requires Title and Message). |
| Attachment upload rejected | File exceeds `MAX_ANNOUNCEMENT_FILE_MB` or unsupported format | Compress or convert the file to PDF, Image, Video, Audio, or standard document format. |
| **Title** or **Message** stops accepting typing | Reached max length (`255` for Title, `20,000` for Message) | Shorten the text or put extended instructions in an attached PDF. |
| Edit/Delete buttons are not shown on a card | Notice was posted by another user or an institution admin | You can only **Like** or **Mark read** on posts you did not author. |
| New notice doesn't appear on another open tab | Real-time Socket.IO event briefly disconnected | Click **Refresh** at the top of the right feed. |

---

## 6. Teaching Settings & Defaults (`/instructor/settings`)

### 6.1 Route, Sidebar Path & Access
- **URL:** `/instructor/settings`
- **Sidebar Path:** **Settings** (`InstructorShell` active item: `Settings`).
- **Page Title:** `Teaching Settings & Defaults`
- **Primary Header Button:** **Save All Changes** *(disabled whenever the 5 rubric weights do not sum to **100%**).*
- **Access:** Authenticated Instructor role.

### 6.2 Complete UI & Options Reference Table

#### 4 Quick-Jump Setting Cards
| Card | Exact Fields / Toggles | Default Values | Validation / Notes |
| :--- | :--- | :--- | :--- |
| **1. Assignments & Profile** | Profile summary + **Update Profile** modal | Current faculty details | Also displays your **Assigned Section-Subjects** table with a **View →** link to `/instructor/experiments`. |
| **2. Rubric Defaults** | **Automated Test Cases** | `60%` | All 5 weights **MUST sum to exactly `100%`** (`rubricSum === 100`). |
| | **Lab Report / Writeup** | `20%` | |
| | **Code Quality** | `10%` | |
| | **AI Viva / Oral** | `10%` | |
| | **Quiz / MCQ** | `0%` | |
| | **Default Passing Threshold** | `40%` | Minimum score to pass. |
| | **Late Submission Penalty** | `0%` | Default deduction for late work. |
| | **Maximum Retry Attempts** | `3` | Range: **`1–20`** |
| | **Grace Marks (Manual)** | `0%` | Range: **`0–50%`** |
| **3. Proctoring & AI** | **Lockdown Fullscreen Mode** | **ON** | Toggle switch |
| | **Block External Copy / Paste** | **ON** | Toggle switch |
| | **Monitor & Alert Tab Switches** | **ON** | Toggle switch |
| | **Automated Plagiarism & AST Scan** | **ON** | Toggle switch |
| | **SPARK Focus Telemetry** | **ON** | Toggle switch |
| | **LiveKit Camera Presence** | **OFF** | Toggle switch |
| | **Screen Recording (Optional)** | **ON** | Toggle switch |
| | **Browser Security Checks** | **ON** | Toggle switch |
| | **Default Session Duration** | `90` min | Range: **`10–360`** minutes |
| | **Late-Join Grace Window** | `10` min | Range: **`0–60`** minutes |
| | **Readiness Gate Pass Threshold** | `70%` | Pre-lab readiness score gate |
| | **Enable Socratic AI Hints by Default** | **ON** | Toggle switch |
| | **Hint Strictness Level** | `Balanced` | Options: `Guided`, `Balanced`, `Strict` (`Strict / Socratic`) |
| **4. At-Risk Alerts** | **Flag when Overall Mastery drops below** | `40%` | Cohort risk trigger |
| | **Minimum Attempts for Analysis** | `3` | Range: **`1–20`** |
| | **Flag when Single Concept drops below** | `20%` | Concept mastery alert trigger |
| | **Consider last `{N}` sessions** | `5` sessions | Range: **`1–30`** |
| | **6 In-App Notification Checkboxes** | Configurable | **Important:** Notice explicitly states that alerts are **in-app only — no email or SMS is sent**. |

### 6.3 Detailed Step-by-Step "How to Use" Workflows

#### Workflow A: Updating Default Rubric Weights
1. Open **Settings** (`/instructor/settings`) and jump to **Rubric Defaults**.
2. Adjust **Automated Test Cases**, **Lab Report / Writeup**, **Code Quality**, **AI Viva / Oral**, and **Quiz / MCQ**.
3. Check that the sum equals exactly **100%** (otherwise **Save All Changes** stays disabled).
4. Optionally adjust **Default Passing Threshold**, **Late Submission Penalty**, **Maximum Retry Attempts** (`1–20`), and **Grace Marks (Manual)** (`0–50%`).
5. Click **Save All Changes** in the top header.

#### Workflow B: Configuring Proctoring & Socratic AI Defaults
1. Jump to **Proctoring & AI**.
2. Toggle any of the 8 proctoring controls (`Lockdown Fullscreen Mode`, `Block External Copy / Paste`, `Monitor & Alert Tab Switches`, `Automated Plagiarism & AST Scan`, `SPARK Focus Telemetry`, `LiveKit Camera Presence`, `Screen Recording (Optional)`, `Browser Security Checks`).
3. Set **Default Session Duration** (`10–360` min), **Late-Join Grace Window** (`0–60` min), and **Readiness Gate Pass Threshold** (`%`).
4. Toggle **Enable Socratic AI Hints by Default** and choose **Hint Strictness Level** (`Guided`, `Balanced`, or `Strict`).
5. Click **Save All Changes**.

#### Workflow C: Tuning At-Risk Alert Thresholds
1. Jump to **At-Risk Alerts**.
2. Adjust **Flag when Overall Mastery drops below**, **Minimum Attempts for Analysis** (`1–20`), **Flag when Single Concept drops below**, and **Consider last `{N}` sessions** (`1–30`).
3. Check/uncheck the 6 in-app notification checkboxes as needed.
4. Click **Save All Changes**.

### 6.4 Edge Cases, Guards & Troubleshooting Table

| Symptom | Cause | Resolution |
| :--- | :--- | :--- |
| **Save All Changes** button is greyed out / disabled | The 5 **Rubric Defaults** weights do not sum to **100%** | Adjust the 5 rubric percentages until their sum equals exactly `100%`. |
| Not receiving email or SMS for at-risk alerts | By design, NexLab sends **in-app notifications only** | Check the in-app Notification Bell and **Management → Early Warnings**. |
| Numeric field snaps back or rejects entry | Value is outside allowed bounds (`Retry 1–20`, `Grace 0–50`, `Duration 10–360`, `Late-join 0–60`, `Min attempts 1–20`, `Sessions 1–30`) | Enter a number within the valid range. |

---

## 7. My Profile (`/instructor/profile`)

### 7.1 Route, Sidebar Path & Access
- **URL:** `/instructor/profile`
- **Sidebar Path:** **Profile** (`InstructorShell` active item: `Profile`).
- **Page Title:** `My Profile`
- **Top Action Button:** **Teaching Settings** (navigates to `/instructor/settings`).
- **Hero Section:** Avatar upload camera button (**PNG/JPEG/WebP, max 2 MB**) + 3 stat cards (**Department**, **Designation**, **Member Since**).
- **Bottom Summary Cards:** **Institution Information**, **Quick Actions**, **Account Security**.
- **Access:** Authenticated Instructor role.

### 7.2 Complete UI & Options Reference Table

#### 5 Profile Tabs
| Tab Label | Exact Fields / Controls | Constraints / Options / Notes |
| :--- | :--- | :--- |
| **1. Personal Information** | **Full Name \*** | Required |
| | **Email (Login ID)** | Read-only |
| | **Phone Number** | Country code selector: `+91`, `+1`, `+44`, `+61`, `+65` |
| | **Location** | Text input |
| | **Time Zone** | 7 timezone options |
| | **Language** | 7 language options |
| | **About Me / Bio** | Max **500 characters** |
| | Button: **Save Profile** | Saves personal info changes |
| | Right Cards: **Profile Picture**, **Account Status** | Badges: `Verified Faculty`, `Email Verified`, `Account Active` |
| **2. Security & Password** | **Change Account Password**: `Current Password`, `New Password` (min **8 chars**), `Confirm New Password` | Button: **Update Password** |
| | **Two-Factor Authentication** | Real TOTP setup, verification, and disable modal |
| | **Active Sessions** | Button: **View Session Info** (opens modal) |
| **3. Preferences** | **Theme Mode** | `Light Mode (Default)`, `Dark Mode`, `Follow System` |
| | **Default Editor Font Size** | `13px`, `14px`, `15px`, `16px` |
| | Button: **Save Preferences** | Saves display and editor preferences |
| **4. Professional Details** | **Designation**, **Department**, **Specialization Areas**, **Office / Consultation Hours** | Button: **Save Details** |
| **5. Linked Accounts** | **Institution Account** (`Active`) | Explicitly notes that third-party OAuth (Google Workspace, GitHub Classroom) is not enabled for this tenant. |

### 7.3 Detailed Step-by-Step "How to Use" Workflows

#### Workflow A: Updating Avatar & Personal Information
1. Open **Profile** (`/instructor/profile`).
2. To change your photo: click the camera icon on your avatar, select a **PNG**, **JPEG**, or **WebP** image (**≤ 2 MB**).
3. On the **Personal Information** tab, edit **Full Name \***, **Phone Number** (with country code), **Location**, **Time Zone**, **Language**, or **About Me / Bio** (≤ 500 chars).
4. Click **Save Profile**.

#### Workflow B: Changing Your Password & Setting Up 2FA (TOTP)
1. Click the **Security & Password** tab.
2. Under **Change Account Password**, enter **Current Password**, **New Password** (minimum 8 characters), and **Confirm New Password**, then click **Update Password**.
3. Under **Two-Factor Authentication**, launch the setup modal, scan the TOTP QR code with your authenticator app, enter the verification code to confirm, and store your setup securely.
4. Click **View Session Info** under **Active Sessions** to review your current session details.

#### Workflow C: Updating Theme, Editor Font Size & Faculty Details
1. Click the **Preferences** tab, choose **Theme Mode** (`Light Mode (Default)`, `Dark Mode`, or `Follow System`) and **Default Editor Font Size** (`13px`, `14px`, `15px`, or `16px`), then click **Save Preferences**.
2. Click the **Professional Details** tab, update **Designation**, **Department**, **Specialization Areas**, and **Office / Consultation Hours**, then click **Save Details**.

### 7.4 Edge Cases, Guards & Troubleshooting Table

| Symptom | Cause | Resolution |
| :--- | :--- | :--- |
| Cannot edit **Email (Login ID)** | Primary login ID is read-only for security | Contact your Institution/Platform Administrator to change your email address. |
| Avatar upload fails | File exceeds **2 MB** or is not PNG/JPEG/WebP | Resize/compress the image and convert it to PNG, JPEG, or WebP. |
| **Update Password** rejects new password | Shorter than **8 characters** or confirmation mismatch | Enter a matching password of at least 8 characters. |
| Google / GitHub linking buttons unavailable | Third-party OAuth is disabled for this tenant | Continue signing in with your **Institution Account**. |

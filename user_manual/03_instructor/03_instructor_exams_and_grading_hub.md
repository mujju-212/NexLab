# NexLab Instructor Manual — Chapter 03: Timed Exams, Grading Hub & Feedback Review

This chapter provides an exhaustive, page-by-page, option-by-option, click-by-click reference for Instructors managing standalone proctored timed exams, grading and integrity workflows in the Grading & Assessment Hub, and anonymous student feedback analysis.

Every route below follows the standard four-part structure:
1. **Route, Sidebar Path & Access**
2. **Complete UI & Options Reference Table**
3. **Detailed Step-by-Step "How to Use" Workflows**
4. **Edge Cases, Guards & Troubleshooting Table**

---

## Table of Contents

1. [Timed Exams Directory — `/instructor/exams`](#1-timed-exams-directory--instructorexams)
2. [Create New Exam — `/instructor/exams/new`](#2-create-new-exam--instructorexamsnew)
3. [Exam Redirect — `/instructor/exams/[examId]`](#3-exam-redirect--instructorexamsexamid)
4. [Exam Studio (Questions, Settings, Live Monitor, Results) — `/instructor/exams/[examId]/edit`](#4-exam-studio-questions-settings-live-monitor-results--instructorexamsexamidedit)
5. [Grading & Assessment Hub — `/instructor/grading`](#5-grading--assessment-hub--instructorgrading)
   - [5.1 Scope Bar & Header Controls](#51-scope-bar--header-controls)
   - [5.2 Overview Tab (`OverviewView`)](#52-overview-tab-overviewview)
   - [5.3 Students Tab (`StudentsView`)](#53-students-tab-studentsview)
   - [5.4 Assessments Tab (`AssessmentsView`)](#54-assessments-tab-assessmentsview)
   - [5.5 Rubrics Tab (`RubricsView`)](#55-rubrics-tab-rubricsview)
   - [5.6 Analytics Tab (`AnalyticsView`)](#56-analytics-tab-analyticsview)
   - [5.7 Integrity Tab (`IntegrityView`)](#57-integrity-tab-integrityview)
   - [5.8 Grading Inspector Slide-Over Drawer (`GradingInspectorDrawer`)](#58-grading-inspector-slide-over-drawer-gradinginspectordrawer)
   - [5.9 Modals (Locked Grade 409, Configure Rubric Allocation, Import Grades CSV)](#59-modals-locked-grade-409-configure-rubric-allocation-import-grades-csv)
6. [Submission Redirect — `/instructor/grading/[submissionId]`](#6-submission-redirect--instructorgradingsubmissionid)
7. [Student Feedback & Sentiment Hub — `/instructor/feedback`](#7-student-feedback--sentiment-hub--instructorfeedback)
8. [Session Feedback Detail — `/instructor/feedback/[sessionId]`](#8-session-feedback-detail--instructorfeedbacksessionid)

---

## 1. Timed Exams Directory — `/instructor/exams`

### 1.1 Route, Sidebar Path & Access

- **Route:** `/instructor/exams`
- **Source File:** `frontend/app/instructor/exams/page.tsx`
- **Sidebar / Shell:** `InstructorShell` with `activePage="Experiments"` and workspace tab `InstructorWorkspaceTabs active="timed-exams"`.
- **Page Header:** Title **`Timed Exams`**, subtitle **`Create standalone timed assessments (MCQ / coding) with an availability window and per-attempt countdown`**.
- **Access:** Authenticated Instructor (scoped to the instructor's subjects and exams).

### 1.2 Complete UI & Options Reference Table

| Category | Exact UI Label / Control | Type | Options / Values / Defaults | Behavior |
|---|---|---|---|---|
| Primary Action | **`New Exam`** | Button / Link | — | Navigates to `/instructor/exams/new`. |
| KPI Card 1 | **`Total Exams`** | Metric card | Numeric count | Displays total exams; subtext shows `<active> active · <archived> archived`. |
| KPI Card 2 | **`Published`** | Metric card | Numeric count | Displays published exam count; subtext **`Visible to students`**. |
| KPI Card 3 | **`Open Now`** | Metric card | Numeric count | Displays exams currently inside their availability window; subtext **`Inside the window`**. |
| KPI Card 4 | **`Attempts`** | Metric card | Numeric count | Displays total student submission attempts across listed exams; subtext **`Student submissions`**. |
| Filter | **`Search exams…`** | Search input | Free text | Filters exam cards client-side by title/metadata. |
| Filter | Subject dropdown | Select | **`All Subjects`** + one option per distinct subject | **Conditional:** rendered only when `subjectOptions.length > 1`. |
| Filter | Status dropdown | Select | **`All Status`** (`all`, default), **`Live Now`** (`live`), **`Published`** (`published`), **`Draft`** (`draft`), **`Archived`** (`archived`) | Filters exams by publication/window/archive state. |
| Filter | Sort dropdown | Select | **`Sort: Newest`** (`newest`, default), **`Sort: Due Soon`** (`due_soon`), **`Sort: Most Attempts`** (`attempts_desc`), **`Sort: Title A–Z`** (`title`) | Reorders the exam list. |
| Row Badge | Exam type | Badge | **`MCQ`**, **`Coding`**, **`Mixed`** | Indicates question format configured on the exam. |
| Row Badge | Lifecycle state | Badge | **`Archived`**, **`Published`**, **`Draft`** | Indicates current publication/archive status. |
| Row Badge | Window state | Badge | `open`, `upcoming`, or closed (`window_state`) | Shows availability relative to current time. |
| Row Badge | Weight | Badge (optional) | **`Weight <N>%`** | Rendered when gradebook weight is configured (> 0). |
| Row Meta | Subject & settings | Read-only text | Subject name (appends **`(Archived Subject)`** if inactive), questions count, attempts count, duration, pass %, max attempts, Window (**`Always open`** or `<from> → <due>`) | Summarizes exam configuration at a glance. |
| Row Action | **`Publish`** / **`Unpublish`** | Button | Hidden when exam is archived | Toggles `is_published` state immediately. |
| Row Action | **`Edit`** | Button / Link | Always visible | Navigates to `/instructor/exams/${e.id}/edit` (Questions tab). |
| Row Action | **`Live Monitor`** | Button / Link | Shown only when published **and** not archived | Navigates to `/instructor/exams/${e.id}/edit?tab=live`. |
| Row Action | **`Results`** | Button / Link | Always visible | Navigates to `/instructor/exams/${e.id}/edit?tab=results`. |
| Row Action | **`Clone`** | Button | Always visible | Duplicates the exam as a new draft copy. |
| Row Action | **`Archive`** | Button | Hidden when already archived | Opens `confirmDialog`; archives the exam on confirmation. |
| Row Action | Delete (trash icon) | Icon button | **Shown ONLY when `attempt_count === 0`** | Opens danger `confirmDialog`; permanently deletes the exam. |

### 1.3 Detailed Step-by-Step "How to Use" Workflows

#### Workflow A — Find and Filter Exams
1. Open **`Experiments`** in the instructor sidebar and select the **`Timed Exams`** tab (`/instructor/exams`).
2. Type a keyword into **`Search exams…`** to narrow by title.
3. If you teach multiple subjects, open the subject dropdown and select a specific subject (or **`All Subjects`**).
4. Open the status dropdown and choose **`Live Now`**, **`Published`**, **`Draft`**, or **`Archived`**.
5. Use the sort dropdown to pick **`Sort: Newest`**, **`Sort: Due Soon`**, **`Sort: Most Attempts`**, or **`Sort: Title A–Z`**.

#### Workflow B — Publish or Unpublish an Exam from the Directory
1. Locate a non-archived exam row.
2. Click **`Publish`** to make a draft exam visible to students, or **`Unpublish`** to hide it from new student access.
3. Confirm the badge transitions between **`Draft`** and **`Published`** and the **`Published`** KPI card updates.

#### Workflow C — Jump Directly to Live Monitoring or Results
1. For a currently published, non-archived exam, click **`Live Monitor`** to open `/instructor/exams/<examId>/edit?tab=live`.
2. For any exam (including drafts or archived exams with historical data), click **`Results`** to open `/instructor/exams/<examId>/edit?tab=results`.

#### Workflow D — Clone, Archive, or Delete an Exam
1. **Clone:** Click **`Clone`** on any exam row to create an editable draft duplicate.
2. **Archive:** Click **`Archive`** on a non-archived exam, review the confirmation prompt, and confirm. Archived exams retain results but hide **`Publish`/`Unpublish`**, **`Live Monitor`**, and **`Archive`**.
3. **Delete:** Only exams with **`0` attempts** display the trash-icon Delete button. Click it, review the danger confirmation dialog, and confirm permanent deletion.

### 1.4 Edge Cases, Guards & Troubleshooting Table

| Symptom / Edge Case | Cause | Resolution / Behavior |
|---|---|---|
| Delete (trash) button is missing on an exam row | `attempt_count > 0` | Exams with student attempts cannot be deleted to preserve audit records; use **`Archive`** instead. |
| **`Live Monitor`** button is hidden | Exam is either `Draft` or `Archived` | Publish the exam first if it is a draft; archived exams only expose **`Results`**, **`Edit`**, and **`Clone`**. |
| Subject dropdown does not appear | `subjectOptions.length <= 1` | Expected behavior when only one subject is present in the instructor's exam list. |
| Subject shows **`(Archived Subject)`** | The parent subject is inactive/archived | Existing exam data remains readable, but confirm before cloning/publishing against an archived subject. |

---

## 2. Create New Exam — `/instructor/exams/new`

### 2.1 Route, Sidebar Path & Access

- **Route:** `/instructor/exams/new`
- **Source File:** `frontend/app/instructor/exams/new/page.tsx`
- **Page Header:** Title **`Create Exam`**, subtitle **`Set the basics — you'll add questions on the next screen`**.
- **Back Navigation:** **`Back to Exams`** → `/instructor/exams`.
- **Access:** Authenticated Instructor.

### 2.2 Complete UI & Options Reference Table

| Category | Exact UI Label / Control | Type | Default / Options / Constraints | Validation & Behavior |
|---|---|---|---|---|
| Navigation | **`Back to Exams`** | Link / Button | — | Returns to `/instructor/exams`. |
| Metadata | **`Title *`** | Text input | Required | Must be non-empty before creating the exam. |
| Metadata | **`Subject *`** | Select | Required | Associates the exam with a subject. |
| Metadata | **`Show archived subjects`** | Checkbox | Unchecked (`false`) | **Conditional:** shown only if at least one archived subject exists; toggles archived subjects in the **`Subject *`** dropdown. |
| Metadata | **`Exam Type *`** | 3 selectable cards | **`Multiple Choice`** (`mcq`), **`Coding`** (`coding`), **`Mixed`** (`mixed`) | Controls which question types can be added on the edit screen. |
| Metadata | **`Description / Instructions`** | Textarea | Optional | Displayed to students before/during the exam. |
| Window | **`Available From`** | `datetime-local` | Optional | Start of availability window. Leaving both window fields empty keeps the exam **`Always open`**. |
| Window | **`Due At (submission deadline)`** | `datetime-local` | Optional | End of availability window. **Validated:** if both are set, `due` must be strictly later than `from`. |
| Timing | **`Duration (minutes per attempt)`** | Number input | Default **`30`**, min **`1`** | Per-attempt countdown duration. |
| Timing | **`Submission Grace Window (seconds, 0–300)`** | Number input | Default **`15`**, min **`0`**, max **`300`** | Extra seconds allowed after timer expiration for final submission transmission. |
| Policy | **`Max Attempts`** | Number input | Default **`1`**, min **`1`** | Maximum attempts allowed per student. |
| Scoring | **`Pass Threshold (%)`** | Range slider | Default **`40`**, range `0–100`, step `5` | Minimum percentage required to pass. |
| Scoring | **`Gradebook Weight (%)`** | Number / slider | Default **`0`**, range `0–100`, step `5` | Percentage contribution to the subject gradebook. |
| Proctoring | **`Focus tracking`** | Toggle / Checkbox | Default **`false`** | Tracks browser focus/tab-switch violations during an attempt. |
| Proctoring | **`Lockdown`** | Toggle / Checkbox | Default **`false`** | Enables lockdown proctoring mode. |
| Proctoring | **`Auto-submit after violations (0 = never)`** | Number input | Default **`0`** | **Conditional:** appears when proctoring policy is enabled; `0` disables automatic submission. |
| Delivery | **`Shuffle question order per attempt`** | Toggle / Checkbox | Default **`true`** | Randomizes question ordering uniquely for each attempt. |
| Action | **`Create Exam & Add Questions`** | Primary submit button | — | Saves exam as a draft and redirects to `/instructor/exams/${exam.id}/edit`. |
| Action | **`Cancel`** | Secondary button | — | Discards form and returns to `/instructor/exams`. |

### 2.3 Detailed Step-by-Step "How to Use" Workflows

#### Workflow A — Create a Standard Proctored Timed Exam
1. From `/instructor/exams`, click **`New Exam`**.
2. Enter a clear **`Title *`**.
3. Select a **`Subject *`**. (Check **`Show archived subjects`** only if you intentionally need an inactive subject.)
4. Click one of the three **`Exam Type *`** cards: **`Multiple Choice`**, **`Coding`**, or **`Mixed`**.
5. Optionally enter **`Description / Instructions`** for candidates.
6. Set **`Available From`** and **`Due At (submission deadline)`** (ensure `Due At` is after `Available From`), or leave blank for **`Always open`**.
7. Set **`Duration (minutes per attempt)`** (default `30`), **`Submission Grace Window (seconds, 0–300)`** (default `15`), and **`Max Attempts`** (default `1`).
8. Adjust **`Pass Threshold (%)`** (default `40%`) and **`Gradebook Weight (%)`** (default `0%`).
9. Configure **`Proctoring`**: enable **`Focus tracking`** and/or **`Lockdown`**, and optionally set **`Auto-submit after violations (0 = never)`**.
10. Verify **`Shuffle question order per attempt`** (defaults to enabled).
11. Click **`Create Exam & Add Questions`**. You are redirected immediately to `/instructor/exams/<examId>/edit`.

### 2.4 Edge Cases, Guards & Troubleshooting Table

| Symptom / Edge Case | Cause | Resolution / Behavior |
|---|---|---|
| Form rejects submission on schedule dates | `Due At` is earlier than or equal to `Available From` | Adjust `Due At (submission deadline)` to be strictly later than `Available From`. |
| Grace window rejects value > 300 or < 0 | Hard bounds `0–300` seconds | Enter an integer between `0` and `300`. |
| Need an exam in an archived subject | Archived subjects are hidden by default | Check **`Show archived subjects`** to reveal them in **`Subject *`**. |
| Exam not visible to students immediately after creation | Newly created exams start as **`Draft`** | Add questions on the edit screen, then click **`Publish Exam`**. |

---

## 3. Exam Redirect — `/instructor/exams/[examId]`

### 3.1 Route, Sidebar Path & Access

- **Route:** `/instructor/exams/[examId]`
- **Source File:** `frontend/app/instructor/exams/[examId]/page.tsx` (Next.js 15 Server Component).
- **Behavior:** Immediately executes a server-side redirect to `/instructor/exams/[examId]/edit`.

### 3.2 Complete UI & Options Reference Table

| Property | Value |
|---|---|
| Rendered UI | None (immediate server redirect). |
| Destination | `/instructor/exams/${examId}/edit` |

### 3.3 Detailed Step-by-Step "How to Use" Workflows

1. Opening any direct link to `/instructor/exams/<examId>` automatically lands you on the **Questions** tab of the Exam Studio (`/instructor/exams/<examId>/edit`).

### 3.4 Edge Cases, Guards & Troubleshooting Table

| Symptom / Edge Case | Cause | Resolution / Behavior |
|---|---|---|
| Direct bookmark redirects to `/edit` | Canonical exam studio route is `/edit` | Expected behavior; append `?tab=live` or `?tab=results` to `/edit` to target other tabs directly. |

---

## 4. Exam Studio (Questions, Settings, Live Monitor, Results) — `/instructor/exams/[examId]/edit`

### 4.1 Route, Sidebar Path & Access

- **Route:** `/instructor/exams/[examId]/edit` (supports deep-link query params `?tab=live` and `?tab=results`).
- **Source File:** `frontend/app/instructor/exams/[examId]/edit/page.tsx`
- **Access:** Authenticated Instructor owning the exam.

### 4.2 Complete UI & Options Reference Table

#### Header Controls & Primary Tabs

| Category | Exact UI Label / Control | Type | Visibility / Options | Behavior |
|---|---|---|---|---|
| Header | **`Back to Exams`** | Link / Button | Always visible | Navigates back to `/instructor/exams`. |
| Header | **`Clone Draft`** | Button | Always visible | Creates a draft copy of the current exam. |
| Header | **`Archive`** | Button | Hidden when archived | Archives the exam (with confirmation). |
| Header | **`Publish Exam`** / **`Unpublish`** | Button | Hidden when archived | Toggles exam publication state. |
| Tab 1 | **`Questions`** | Tab button | Default tab | Manage, reorder, add, edit, and delete exam questions. |
| Tab 2 | **`Settings`** | Tab button | Always visible | Edit metadata, exam type, schedule, timing, scoring, proctoring, and shuffle settings. |
| Tab 3 | **`Live Monitor`** | Tab button | Accessible via click or `?tab=live` | Real-time attempt monitoring (auto-refreshes every **5 seconds**). |
| Tab 4 | **`Results`** | Tab button | Accessible via click or `?tab=results` | Student results summary, per-attempt drill-down, answers, code, test cases, and violations. |

#### Tab 1 — `Questions` & Question Editor Modal

| Category | Exact UI Label / Control | Type | Options / Defaults / Limits | Behavior |
|---|---|---|---|---|
| Add Action | **`Add MCQ`** | Button | Shown for `mcq` or `mixed` exams | Opens Question Editor Modal in MCQ mode. |
| Add Action | **`Add Coding`** | Button | Shown for `coding` or `mixed` exams | Opens Question Editor Modal in Coding mode. |
| List Action | **`↑`** / **`↓`** | Icon buttons | Per question row | Reorders questions up or down in the exam sequence. |
| List Action | **`Edit`** | Button | Per question row | Opens Question Editor Modal pre-populated with the question. |
| List Action | **`Delete`** | Button | Per question row | Deletes the question from the exam. |
| Modal Field | **`Prompt *`** | Textarea | Required | Question stem shown to students. |
| Modal Field | **`Points`** | Number input | Default **`1`**, min **`0`**, step **`0.5`** | Point value for the question. |
| Modal (MCQ) | **`Options`** | Text inputs | Starts with **4** options | Answer choices for MCQ questions. |
| Modal (MCQ) | **`Add Option`** | Button | Max **6** options | Appends an additional choice row (disabled/capped at 6). |
| Modal (MCQ) | Radio (`correct_answer`) | Radio button | One selected option | Marks the correct answer choice. |
| Modal (Coding) | **`Language`** | Select | **`python`**, **`cpp`**, **`c`**, **`java`** | Execution language for the coding question. |
| Modal (Coding) | **`Starter Code`** | Code textarea | Optional | Boilerplate code pre-loaded in the student editor. |
| Modal (Coding) | **`Test Cases`** | Dynamic list | Repeatable rows | Each row contains **`Hidden`** checkbox, **`Weight`** (number, min **`1`**), **`Input (stdin)`**, **`Expected output`**, and delete button. |
| Modal (Coding) | **`Add Test Case`** | Button | — | Adds a new test case row. |
| Modal Field | **`Explanation (shown to students after submission)`** | Textarea | Optional | Post-submission rationale/solution note. |
| Modal Action | **`Cancel`** | Button | — | Closes modal without saving. |
| Modal Action | **`Add Question`** / **`Save Changes`** | Primary button | Context-sensitive label | Persists the question to the exam. |

#### Tab 2 — `Settings`

| Category | Exact UI Label / Control | Type | Options / Defaults | Behavior |
|---|---|---|---|---|
| Field | **`Exam Type`** | Select | **`Multiple Choice`** (`mcq`), **`Coding`** (`coding`), **`Mixed`** (`mixed`) | Allows changing exam type after creation. |
| Fields | All metadata, window, timing, pass %, weight %, proctoring, and shuffle fields | Inputs / Toggles | Identical to `/instructor/exams/new` | Updates existing exam configuration. |
| Action | **`Save Settings`** | Primary button | — | Saves all changes in the Settings tab. |

#### Tab 3 — `Live Monitor` (`?tab=live`)

| Category | Exact UI Label / Control | Type | Behavior |
|---|---|---|---|
| Auto-refresh | Polling loop | Automatic | Refreshes live attempt data every **5 seconds**. |
| Filter | **`Flagged / Attention only`** | Checkbox | Filters the live table to students flagged for attention/violations. |
| Action | **`Refresh`** | Button | Triggers an immediate manual refresh. |
| Action | **`Force Submit All (N)`** | Danger button | **Conditional:** shown when `active_count > 0`. Opens danger `confirmDialog` to terminate and submit all in-progress attempts. |
| KPI Card 1 | **`Enrolled`** | Metric card | Total enrolled students. |
| KPI Card 2 | **`Active Now`** | Metric card | Students currently taking the exam. |
| KPI Card 3 | **`Submitted`** | Metric card | Completed/submitted attempts. |
| KPI Card 4 | **`Needs Attention`** | Metric card | Students flagged with violations or needing review. |
| Table Columns | **`Student`**, **`Status`**, **`Progress`**, **`Time Left`** (or **`In Grace Window`**), **`Violations`**, Action | Data table | Row action **`Force Submit`** appears for each in-progress attempt. |

#### Tab 4 — `Results` (`?tab=results`)

| Category | Exact UI Label / Control | Type | Behavior |
|---|---|---|---|
| Responsive View | Desktop table + mobile card feed | Table / Cards | Adapts automatically to viewport width. |
| Columns | **`Student`**, **`Attempts`**, **`Best Score`**, **`Result`**, **`Violations`**, **`Last Activity`**, Action | Data table | Displays aggregated best-attempt summary per student. |
| Expand Action | **`View attempts (N)`** / **`Hide`** | Toggle button | Expands or collapses individual attempt rows for the student. |
| Detail Block | `AttemptDetailBlock` | Expanded panel | Shows: (1) proctoring violations box, (2) MCQ student answer vs. correct answer, (3) coding source code + **`Case N (hidden): PASS/FAIL`** pills. |

### 4.3 Detailed Step-by-Step "How to Use" Workflows

#### Workflow A — Add an MCQ Question
1. Open the **`Questions`** tab in `/instructor/exams/<examId>/edit`.
2. Click **`Add MCQ`**.
3. Enter the **`Prompt *`** and set **`Points`** (e.g., `1`, `2.5`).
4. Fill in the default **4** **`Options`**. Click **`Add Option`** if needed (up to **6** total).
5. Select the radio button next to the single **`correct_answer`**.
6. Optionally enter **`Explanation (shown to students after submission)`**.
7. Click **`Add Question`**.

#### Workflow B — Add a Coding Question with Weighted Hidden Test Cases
1. Open the **`Questions`** tab and click **`Add Coding`**.
2. Enter the **`Prompt *`** and **`Points`**.
3. Select **`Language`** (`python`, `cpp`, `c`, or `java`) and optionally paste **`Starter Code`**.
4. For each test case under **`Test Cases`**:
   - Set **`Weight`** (minimum `1`).
   - Check **`Hidden`** if the case should stay concealed from students during the exam.
   - Enter **`Input (stdin)`** and **`Expected output`**.
5. Click **`Add Test Case`** for additional test cases.
6. Optionally fill **`Explanation (shown to students after submission)`** and click **`Add Question`**.

#### Workflow C — Monitor a Live Exam & Force-Submit Attempts
1. Click the **`Live Monitor`** tab (or navigate to `?tab=live`).
2. Watch the **`Enrolled`**, **`Active Now`**, **`Submitted`**, and **`Needs Attention`** KPI cards (auto-refreshed every **5 seconds**).
3. Toggle **`Flagged / Attention only`** to isolate students with violations.
4. Click **`Refresh`** anytime for an instant poll.
5. To end one student's attempt immediately, click **`Force Submit`** on their in-progress row.
6. To end **all** active attempts simultaneously (e.g., when a room session concludes), click **`Force Submit All (N)`** and confirm the danger dialog.

#### Workflow D — Inspect Student Results & Attempt Details
1. Open the **`Results`** tab (or `?tab=results`).
2. Review **`Attempts`**, **`Best Score`**, **`Result`**, **`Violations`**, and **`Last Activity`**.
3. Click **`View attempts (N)`** on a student row to expand every attempt.
4. Inspect the expanded `AttemptDetailBlock` for proctoring violations, MCQ student vs. correct answers, submitted coding source code, and **`Case N (hidden): PASS/FAIL`** pills.
5. Click **`Hide`** to collapse the row.

### 4.4 Edge Cases, Guards & Troubleshooting Table

| Symptom / Edge Case | Cause | Resolution / Behavior |
|---|---|---|
| **`Add MCQ`** or **`Add Coding`** button is missing | Exam type restricts question format (`coding` hides `Add MCQ`; `mcq` hides `Add Coding`) | Switch **`Exam Type`** to **`Mixed`** in the **`Settings`** tab and click **`Save Settings`**. |
| Cannot add more than 6 MCQ options | Hard cap of **6** options per MCQ | Remove an existing option or split into two questions. |
| **`Force Submit All (N)`** button is hidden | `active_count === 0` | Appears only while at least one student has an active, unsubmitted attempt. |
| Student timer displays **`In Grace Window`** | Per-attempt countdown reached `0` and attempt is inside the `0–300s` grace buffer | Wait for auto-submission when the grace window ends, or click **`Force Submit`** manually. |
| Publishing fails or header lacks **`Publish Exam`** | Exam is already **`Archived`** | Archived exams cannot be republished directly; click **`Clone Draft`** to create a fresh editable draft. |

---

## 5. Grading & Assessment Hub — `/instructor/grading`

### 5.1 Scope Bar & Header Controls

#### Route, Sidebar Path & Access
- **Route:** `/instructor/grading`
- **Source File:** `frontend/app/instructor/grading/page.tsx` + 7 sub-components in `frontend/components/instructor/grading/`
- **Deep-Link Query Parameters:** `?submissionId=<id>`, `?studentId=<id>` (or `?student=<id>`), `?experimentId=<id>` (or `?experiment=<id>`).
- **Page Title:** **`Grading & Assessment Hub`**

#### Complete UI & Options Reference Table (Header & Scope Bar)

| Category | Exact UI Label / Control | Type | Options / Defaults | Behavior |
|---|---|---|---|---|
| Header Action | **`Import Grades`** | Button | Always visible | Opens the **Import Grades CSV** modal. |
| Header Action | **`Export CSV`** | Button | Always visible | Downloads the currently scoped gradebook as CSV. |
| Header Action | **`+ Create Assessment`** | Button / Link | Always visible | Navigates to `/instructor/experiments/new`. |
| Mobile Toggle | **`Filters`** / **`Hide Filters`** | Button | Mobile viewports | Expands or collapses the cascading scope bar. |
| Scope 1 | **`Department`** | Select | **`All Departments`** + departments | Filters downstream Year/Batch/Section/Subject options. |
| Scope 2 | **`Year`** | Select + Checkbox | **`All Years`** + academic years; **`Archived`** checkbox (default **`true`**) | Controls whether archived academic years are included. |
| Scope 3 | **`Batch`** | Select | **`All Batches (N)`** + batches | Cascades from Department and Year. |
| Scope 4 | **`Section`** | Select | **`All Sections (N)`** + sections | Cascades from Batch. |
| Scope 5 | **`Subject`** | Select | Subjects (auto-prefers **`CS102`** if present) | Scopes assessments, rubric, analytics, and students. |
| Scope 6 | **`View`** | Select | **`Full Gradebook`** or a specific experiment | Switches between aggregate gradebook and single-experiment grading. |
| Secondary Tabs | **`Overview`**, **`Students`**, **`Assessments`**, **`Rubrics`**, **`Analytics`**, **`Integrity`** | Tab strip | Supports `ArrowLeft` / `ArrowRight` keyboard navigation | Switches active Hub view. |

#### Step-by-Step Workflow — Scope Your Gradebook
1. Open `/instructor/grading`.
2. (On mobile, tap **`Filters`** to reveal the scope bar.)
3. Narrow from left to right: **`Department`** → **`Year`** (uncheck **`Archived`** to hide inactive years) → **`Batch`** → **`Section`** → **`Subject`**.
4. Choose **`Full Gradebook`** or an individual experiment in the **`View`** dropdown.
5. Click any secondary tab (or focus the tab bar and use `ArrowLeft`/`ArrowRight`).

---

### 5.2 Overview Tab (`OverviewView`)

- **Component:** `frontend/components/instructor/grading/OverviewView.tsx`

| Category | Exact UI Label / Control | Type | Behavior |
|---|---|---|---|
| KPI Card 1 | **`Class average`** | Metric card | Mean score across graded submissions in current scope. |
| KPI Card 2 | **`Graded submissions`** | Metric card | Count of graded submissions. |
| KPI Card 3 | **`Pending review`** | Metric card | Submissions awaiting manual review/override. |
| KPI Card 4 | **`Not submitted`** | Metric card | Enrolled students with no submission yet. |
| Card Action | **`Assessment progress`** → **`Manage Assessments`** | Progress bar + link | Switches to the **`Assessments`** tab. |
| Chart | **`Grade distribution`** → **`View Details`** | Histogram + link | Buckets: **`0-40`**, **`40-60`**, **`60-75`**, **`75-90`**, **`90-100`**. **`View Details`** opens **`Analytics`**. |
| Card Action | **`Recent activity`** → **`View All`** | Activity list + link | Displays latest grading/submission events. |
| Card | **`Subject insights`** | Stat card | Shows **`Live Lab Attendance`**, **`Average completion`**, and **`Avg. hint usage`** (currently rendered as **`—`** placeholder values). |

---

### 5.3 Students Tab (`StudentsView`)

- **Component:** `frontend/components/instructor/grading/StudentsView.tsx`

| Category | Exact UI Label / Control | Type | Options / Defaults | Behavior |
|---|---|---|---|---|
| Search | **`Search by name, roll number, or email...`** | Search input | Free text | Filters student rows instantly. |
| Filter | Risk dropdown | Select | **`All Risk Levels`**, `critical`, `high`, `watch`, `ok` | Filters by calculated risk status. |
| Filter | Section dropdown | Select | **`All Sections (N)`** + sections | Filters by section within current scope. |
| Filter | Status dropdown | Select | **`All Status`**, `graded`, `needs_review`, `not_started`, `flagged` | Filters by grading/submission status. |
| Action | **`Filters`** | Reset button | — | Clears active table filters. |
| Action | **`Actions`** | Button | — | Exports the filtered student rows to CSV. |
| Pagination | Rows per page | Select | **`8`**, **`10`**, **`15`**, **`25`** | Controls table/card page size. |
| Row Action | **`View`** / **`Grade & Dossier →`** | Button | Desktop table / mobile card | Opens `GradingInspectorDrawer` for that student. |

**How to Use:**
1. Click the **`Students`** tab.
2. Search by student name, roll number, or email, or filter by Risk (`critical`/`high`/`watch`/`ok`), Section, and Status (`graded`/`needs_review`/`not_started`/`flagged`).
3. Click **`View`** (desktop) or **`Grade & Dossier →`** (mobile) to open the slide-over Grading Inspector drawer.
4. Click **`Actions`** to export the visible student dataset as CSV, or **`Filters`** to reset.

---

### 5.4 Assessments Tab (`AssessmentsView`)

- **Component:** `frontend/components/instructor/grading/AssessmentsView.tsx`

| Category | Exact UI Label / Control | Type | Options / Defaults | Behavior |
|---|---|---|---|---|
| Status Pills | **`All (N)`**, **`Published (N)`**, **`Draft (N)`**, **`Not started (N)`** | Filter tabs | — | Filters assessments by lifecycle/submission state. |
| Search | **`Search assessments...`** | Search input | Free text | Filters by assessment title. |
| Action | **`Filters`** | Reset button | — | Resets search/status filters. |
| Action | **`Create Assessment`** | Primary button | — | Navigates to `/instructor/experiments/new`. |
| Row Actions | **`View`**, **`Edit`**, **`Setup`** | Buttons | Desktop table + mobile cards | Inspect submissions, edit assessment, or configure setup. |

---

### 5.5 Rubrics Tab (`RubricsView`)

- **Component:** `frontend/components/instructor/grading/RubricsView.tsx`

| Category | Exact UI Label / Control | Type | Options / Defaults / Constraints | Behavior |
|---|---|---|---|---|
| Action | **`Copy from Existing`** | Button | Loads preset **`40 / 20 / 15 / 15 / 10`** | Populates default weights across the 5 components. |
| Action | **`Save Rubric`** | Primary button | **Weights MUST sum to `100%`** | Persists rubric allocation to the backend. |
| Action | **`Preview Rubric`** | Button | Opens preview modal | Shows student-facing breakdown summary. |
| Component 1 | **`Test Cases`** | Toggle + % input + **`Edit`** | Enabled toggle + `0–100%` | Automated test case scoring weight. |
| Component 2 | **`Lab Report`** | Toggle + % input + **`Edit`** | Enabled toggle + `0–100%` | Lab report scoring weight. |
| Component 3 | **`Code Quality`** | Toggle + % input + **`Edit`** | Enabled toggle + `0–100%` | Code style/quality weight. |
| Component 4 | **`Oral Viva`** | Toggle + % input + **`Edit`** | Enabled toggle + `0–100%` | Viva/oral evaluation weight. |
| Component 5 | **`Pre/Post Quiz`** | Toggle + % input + **`Edit`** | Enabled toggle + `0–100%` | Quiz scoring weight. |
| Test Cases Panel | **`Public test cases weight`** | Number input | Default **`60`** | Percentage of Test Cases score from public tests. |
| Test Cases Panel | **`Hidden test cases weight`** | Number input | Default **`40`** | Percentage of Test Cases score from hidden tests. |
| Test Cases Panel | **`Pass/Fail criteria`** | Select | **`none`**, **`50pct`**, **`all_public`**, **`100pct`** | Threshold rule for pass/fail determination. |
| Test Cases Panel | **`Apply execution time limits`** | Checkbox | Default **`true`** | Enforces runtime limit penalties/timeouts. |

**How to Use:**
1. Open the **`Rubrics`** tab.
2. Click **`Copy from Existing`** to start from the `40/20/15/15/10` template, or toggle individual components on/off and set percentages manually.
3. Configure **`Test Cases`** sub-rules (**`Public test cases weight`**, **`Hidden test cases weight`**, **`Pass/Fail criteria`**, **`Apply execution time limits`**).
4. Ensure total enabled weights equal **`100%`**, click **`Preview Rubric`** to verify, then click **`Save Rubric`**.

---

### 5.6 Analytics Tab (`AnalyticsView`)

- **Component:** `frontend/components/instructor/grading/AnalyticsView.tsx`

| Category | Exact UI Label / Control | Type | Behavior |
|---|---|---|---|
| KPI Card 1 | **`Class average`** | Metric card | Mean grade across current scope. |
| KPI Card 2 | **`Median score`** | Metric card | 50th percentile score. |
| KPI Card 3 | **`Pass rate (>=50)`** | Metric card | Percentage of graded submissions scoring `>= 50`. |
| KPI Card 4 | **`Top performers (>=90)`** | Metric card | Count/rate scoring `>= 90`. |
| KPI Card 5 | **`At-Risk`** | Metric card | Count of at-risk students. |
| Action | **`Export CSV`** | Button | Exports analytics summary data. |
| Chart 1 | **`Grade distribution`** | Histogram | Score bucket counts (`0-40`, `40-60`, `60-75`, `75-90`, `90-100`). |
| Chart 2 | **`Submission & Grading Coverage`** | Coverage chart | Compares submitted, graded, pending, and unsubmitted counts. |

---

### 5.7 Integrity Tab (`IntegrityView`)

- **Component:** `frontend/components/instructor/grading/IntegrityView.tsx`

| Category | Exact UI Label / Control | Type | Options / Values | Behavior |
|---|---|---|---|---|
| Filter | Assessment dropdown | Select | **`All Assessments`** + assessments | Scopes integrity flags by assessment. |
| Filter | Risk dropdown | Select | **`All Risk Levels`**, **`high`**, **`medium`**, **`low`** | Filters by severity. |
| Filter | Status dropdown | Select | **`All Status`**, **`Pending`** (labeled `Under Review`), **`pending`** (labeled `Pending`), **`Cleared`** (labeled `Reviewed`) | Filters by plagiarism review state. |
| Search | **`Search by student name or roll number...`** | Search input | Free text | Filters flagged submissions. |
| KPI Card 1 | **`Flagged submissions`** | Metric card | Count | Total flagged submissions in scope. |
| KPI Card 2 | **`High similarity (>80%)`** | Metric card | Count | Submissions exceeding 80% similarity. |
| KPI Card 3 | **`Moderate similarity (50-80%)`** | Metric card | Count | Submissions between 50% and 80% similarity. |
| KPI Card 4 | **`Suspicious patterns`** | Metric card | Count | Behavioral/anomaly flags. |
| Row Action | **`View`** | Button | Per flagged row | Opens `GradingInspectorDrawer` directly on the **`Integrity`** sub-tab. |

---

### 5.8 Grading Inspector Slide-Over Drawer (`GradingInspectorDrawer`)

- **Component:** `frontend/components/instructor/grading/GradingInspectorDrawer.tsx`
- **Close Behavior:** Click **`Close`**, backdrop, or press **`Escape`**.

| Category | Exact UI Label / Control | Type | Behavior |
|---|---|---|---|
| Header Nav | **`‹`** / **`›`** | Buttons | Cycles to previous / next student in the list without closing the drawer. |
| Header Nav | Assessment selector | Select | Switches which assessment submission is being graded for the current student. |
| Score Header | Score bar | Read-only display | Shows calculated score, **`Assessed Weight`**, and **`Hint Deduction`**. |
| Sub-tab 1 | **`Overview`** | Tab | Shows 5 rubric component score inputs (`0–100`) with include checkboxes, submission timeline stepper (**Opened → First Run → Submitted**), **Total Runs / Hints / LOC** metrics, **`Draft AI Feedback`** button, and feedback textarea. |
| Sub-tab 2 | **`Test Cases`** | Tab | Detailed automated test case pass/fail output. |
| Sub-tab 3 | **`Lab Report`** | Tab | Student-submitted lab report content for manual review. |
| Sub-tab 4 | **`Code`** | Tab | Submitted source code viewer. |
| Sub-tab 5 | **`Viva`** | Tab | Oral viva scoring/notes area. |
| Sub-tab 6 | **`Quiz`** | Tab | Pre/post quiz breakdown. |
| Sub-tab 7 | **`Integrity`** | Tab | Similarity/plagiarism and suspicious-pattern evidence. |
| Footer | **`Close`** / **`Save Grade`** | Buttons | Closes drawer or saves score overrides and feedback (triggers **Locked Grade 409 modal** if student already viewed their grade). |

**How to Use — Grade & Override a Submission:**
1. Open the drawer from **`Students` → `View`**, **`Integrity` → `View`**, or a deep link `?submissionId=<id>`.
2. Confirm the right student (or use **`‹`** / **`›`**) and assessment in the header selector.
3. On **`Overview`**, inspect the timeline (**Opened → First Run → Submitted**) and **Total Runs / Hints / LOC**.
4. Review **`Test Cases`**, **`Lab Report`**, **`Code`**, **`Viva`**, **`Quiz`**, and **`Integrity`** sub-tabs as needed.
5. On **`Overview`**, adjust any rubric component score (`0–100`) and ensure its include checkbox is checked.
6. Click **`Draft AI Feedback`** to generate an editable feedback draft, or type feedback manually.
7. Click **`Save Grade`**. If the student has already viewed this grade, the **Grade is Locked (409)** modal will prompt you to **`Cancel`** or **`Override & Save`**.

---

### 5.9 Modals (Locked Grade 409, Configure Rubric Allocation, Import Grades CSV)

| Modal Title | Trigger | Controls & Exact Behavior |
|---|---|---|
| **`Grade is Locked`** (HTTP **409**) | Clicking **`Save Grade`** on a submission the student has already viewed | Buttons: **`Cancel`** (aborts save) and **`Override & Save`** (retries with `force=true`). |
| **`Configure Rubric Allocation`** | Clicking **`Edit`** / rubric config trigger | Weight inputs for `test_cases`, `lab_report`, `code_quality`, `viva`, and `quiz`. **Validation:** weights must sum to **`100%`**. |
| **`Import Grades CSV`** | Clicking **`Import Grades`** in the Hub header | Upload a `.csv` file **or** paste CSV text matching format **`roll_number,grade,feedback`**. Uses an RFC-4180 parser, validates each grade is `0–100`, and displays summary counts of **skipped**, **unmatched**, and **locked** rows after import. |

**How to Use — Bulk Import Grades via CSV:**
1. Click **`Import Grades`** in `/instructor/grading`.
2. Prepare a CSV with columns `roll_number,grade,feedback` (grades between `0` and `100`).
3. Upload the `.csv` file or paste rows into the text area.
4. Submit and review the import summary for any **skipped**, **unmatched**, or **locked** rows.

### 5.10 Edge Cases, Guards & Troubleshooting Table (`/instructor/grading`)

| Symptom / Edge Case | Cause | Resolution / Behavior |
|---|---|---|
| **`Save Rubric`** fails or is blocked | Component weights do not sum to **`100%`** | Adjust enabled component percentages until the total is exactly `100%`. |
| **`Grade is Locked`** modal appears on save | Student has already viewed the published grade (HTTP `409`) | Click **`Cancel`** to leave unchanged, or **`Override & Save`** to force-update with `force=true`. |
| CSV import reports **unmatched** or **skipped** rows | Unknown `roll_number`, malformed CSV, or grade outside `0–100` | Fix the flagged rows in your CSV and re-import. |
| **`Subject insights`** shows **`—`** | Live Lab Attendance / Average completion / Avg. hint usage metrics are placeholder slots in `OverviewView` | Expected current UI state; use **`Analytics`** and **`GradingInspectorDrawer`** for per-student hint/run counts. |
| Scope defaults to `CS102` | Auto-selection preference when `CS102` exists in the instructor's subjects | Manually switch the **`Subject`** dropdown in the scope bar. |

---

## 6. Submission Redirect — `/instructor/grading/[submissionId]`

### 6.1 Route, Sidebar Path & Access

- **Route:** `/instructor/grading/[submissionId]`
- **Source File:** `frontend/app/instructor/grading/[submissionId]/page.tsx` (Next.js 15 Server Component).
- **Behavior:** Immediately performs a server-side redirect to `/instructor/grading?submissionId=<submissionId>`.

### 6.2 Complete UI & Options Reference Table

| Property | Value |
|---|---|
| Rendered UI | None (immediate server redirect). |
| Destination | `/instructor/grading?submissionId=${submissionId}` (automatically opens `GradingInspectorDrawer`). |

### 6.3 Detailed Step-by-Step "How to Use" Workflows

1. Navigate to `/instructor/grading/<submissionId>` (e.g., from a notification or bookmarked link). You are redirected to `/instructor/grading?submissionId=<submissionId>` with the inspector drawer opened to that submission.

### 6.4 Edge Cases, Guards & Troubleshooting Table

| Symptom / Edge Case | Cause | Resolution / Behavior |
|---|---|---|
| URL changes to `?submissionId=` | Canonical route consolidates grading inside the Hub | Expected behavior. |

---

## 7. Student Feedback & Sentiment Hub — `/instructor/feedback`

### 7.1 Route, Sidebar Path & Access

- **Route:** `/instructor/feedback`
- **Source File:** `frontend/app/instructor/feedback/page.tsx`
- **Page Title:** **`Student Feedback & Sentiment Hub`**
- **Access:** Authenticated Instructor.

### 7.2 Complete UI & Options Reference Table

#### 2-Row Cascading Filter Bar

| Filter / Button | Exact UI Label | Options / Values / Defaults | Behavior |
|---|---|---|---|
| Filter 1 | **`Department`** | Department list | Cascades downstream academic filters. |
| Filter 2 | **`Academic Year`** | Year list | Cascades to Batch. |
| Filter 3 | **`Batch`** | Batch list | Cascades to Section. |
| Filter 4 | **`Section`** | Section list | Narrows sessions/feedback. |
| Filter 5 | **`Subject`** | Subject list | Filters to subject experiments. |
| Filter 6 | **`Session Type`** | **`all`**, **`completed`**, **`live`** | Filters by session lifecycle. |
| Filter 7 | **`Experiment`** | Experiment list | Filters to a single experiment. |
| Filter 8 | **`Date Range`** | **`30d`**, **`90d`**, **`180d`**, **`all`** | Restricts feedback time window. |
| Action | **`Reset`** | Button | Clears filter selections. |
| Action | **`Apply Filters`** | Primary button | **Required:** changes take effect only after clicking **`Apply Filters`**. |

#### KPI Cards, Charts & Tables

| Section | Exact UI Label / Control | Type | Options / Behavior |
|---|---|---|---|
| KPI Card 1 | **`Overall Satisfaction`** | Metric (`/ 5`) | Mean overall rating across filtered responses. |
| KPI Card 2 | **`Experiment Clarity`** | Metric (`/ 5`) | Mean clarity rating. |
| KPI Card 3 | **`Session Pacing`** | Metric (`/ 5`) | Mean pacing rating. |
| KPI Card 4 | **`AI Hint Helpfulness`** | Metric (`/ 5`) | Mean AI hint usefulness rating. |
| Chart 1 | **`Feedback Trends`** | Line chart | Toggleable series: **`Overall`**, **`Clarity`**, **`Pacing`**, **`AI Help`**. |
| Chart 2 | **`Rating Distribution (Overall)`** | Bar chart (`1–5`) | Clicking any star bar filters the anonymous comments view. |
| Chart 3 | **`Feedback Coverage`** | Donut chart | Share of students who submitted feedback. |
| Table | **`Session Feedback Summary`** | Table + mobile cards | Search input, sort (**`date_desc`**, **`rating_desc`**, **`rating_asc`**, **`responses_desc`**), **`Export CSV`**, page sizes **`5`**, **`8`**, **`15`**, **`25`**, row action **`View`** → `/instructor/feedback/${session_id}`. |
| Feed | **`Recent Anonymous Feedback`** | Comment feed | Search input, sort (**`latest`**, **`helpful`**, **`highest`**), sentiment pills (**`All (N)`**, **`Positive (4.5+)`**, **`Neutral (3.0 - 4.4)`**, **`Needs Attention (< 3.0)`**), upvote **`ThumbsUp`** button, page sizes **`4`**, **`6`**, **`10`**, **`20`**. |

### 7.3 Detailed Step-by-Step "How to Use" Workflows

1. Open `/instructor/feedback`.
2. Adjust any combination of the 8 filters (**`Department`**, **`Academic Year`**, **`Batch`**, **`Section`**, **`Subject`**, **`Session Type`**, **`Experiment`**, **`Date Range`**).
3. Click **`Apply Filters`** to execute the query (or **`Reset`** to clear).
4. Toggle series pills (**`Overall`**, **`Clarity`**, **`Pacing`**, **`AI Help`**) on **`Feedback Trends`**.
5. Click a star bar (`1–5`) on **`Rating Distribution (Overall)`** to jump to comments of that rating.
6. In **`Session Feedback Summary`**, sort, search, click **`Export CSV`**, or click **`View`** to open `/instructor/feedback/<sessionId>`.
7. In **`Recent Anonymous Feedback`**, filter with **`Positive (4.5+)`**, **`Neutral (3.0 - 4.4)`**, or **`Needs Attention (< 3.0)`**, sort by **`latest`/`helpful`/`highest`**, and click the **`ThumbsUp`** button to upvote helpful feedback.

### 7.4 Edge Cases, Guards & Troubleshooting Table

| Symptom / Edge Case | Cause | Resolution / Behavior |
|---|---|---|
| Changing dropdowns does not refresh KPIs or charts | Filter bar is batched | Click **`Apply Filters`** after changing any filter dropdown. |
| Student identities are missing from comments | Feedback is strictly anonymous by design | No student name, email, or roll number is ever exposed in feedback views. |

---

## 8. Session Feedback Detail — `/instructor/feedback/[sessionId]`

### 8.1 Route, Sidebar Path & Access

- **Route:** `/instructor/feedback/[sessionId]`
- **Source File:** `frontend/app/instructor/feedback/[sessionId]/page.tsx`
- **Breadcrumb:** **`Student Feedback > Session Details`**
- **Header:** Session title, status badge, and response rate progress bar.
- **Default Active Tab:** **`Detailed Ratings`** (`ratings`).
- **Access:** Authenticated Instructor.

### 8.2 Complete UI & Options Reference Table

#### Primary Tabs

| Tab Label | Internal Key | Default | Purpose |
|---|---|---|---|
| **`Overview`** | `overview` | No | Summary KPIs, rating distribution, comparison bars, **`Key Automated Insights`**, and paginated **`Recent Student Comments`** stream. |
| **`Detailed Ratings`** | `ratings` | **Yes (default)** | Deep metric breakdown, subject benchmarks, multi-session trend chart, CSV export, and interactive stacked bars. |
| **`Feedback (N)`** | `feedback` | No | Full anonymous comment stream with sentiment pills, star filter, search, sort, mini-rating boxes, and upvotes. |
| **`Session Context`** | `context` | No | Session overview tiles, experiment metadata, description, learning objectives, and provided resources. |

#### Tab 1 — `Overview`

| Element | Exact UI Label / Control | Behavior |
|---|---|---|
| KPI Cards | 4 metric cards | Overall Satisfaction, Experiment Clarity, Session Pacing, AI Hint Helpfulness. |
| Chart | **`Rating Distribution (Overall)`** | 1–5 star distribution. |
| Chart | **`Rating Comparison`** | Horizontal/vertical comparison across the 4 metrics. |
| Card | **`Key Automated Insights`** | Displays system-generated insight cards styled by type (`positive`, `warning`, `purple`, info) with icons (`trending-up`, `clock`, `book-open`, `bot`, or sparkles fallback). |
| Stream | **`Recent Student Comments`** | Shows `<N> total` comments with sentiment avatar (green `>=4.5`, yellow `>=3`, red `<3`), comment text (or `No text provided`), `★ <rating>/5`, `time_ago`, upvote **`ThumbsUp`** button, and **`Prev` / `Next`** pagination (`Page X of Y`). |

#### Tab 2 — `Detailed Ratings` (Default)

| Element | Exact UI Label / Control | Behavior |
|---|---|---|
| KPI Cards | 4 metric cards | Session averages across Overall, Clarity, Pacing, and AI Hint Helpfulness. |
| Chart | **`Overall Rating Distribution`** | Clickable 1–5 bars; clicking a bar filters comments by that star rating. |
| Chart | **`This Session vs Subject Average`** | Benchmarks current session scores against the subject mean. |
| Chart | **`Rating Trends (Last 5 Sessions)`** | Toggleable trend lines comparing the last 5 sessions. |
| Card / Action | **`Response Summary`** → **`Export Feedback Responses`** | Downloads session feedback responses as CSV. |
| Breakdown | **`Detailed Rating Breakdown`** | Interactive stacked bars for Overall, Clarity, Pacing, and AI Hints; **clicking a segment jumps directly to the `Feedback` tab filtered by that star rating**. |

#### Tab 3 — `Feedback (N)`

| Element | Exact UI Label / Control | Options / Behavior |
|---|---|---|
| Banner | **`100% Anonymous Feedback`** | Shield banner confirming responder anonymity. |
| Sentiment Pills | `All`, `Positive (4.5+)`, `Neutral (3.0 - 4.4)`, `Needs Attention (< 3.0)` | Filters comment cards by rating band. |
| Search | Comment search input | Filters comment text client-side. |
| Sort | Sort dropdown | **`latest`**, **`helpful`**, **`highest`**, **`lowest`**. |
| Star Filter | Star dropdown | **`all`**, **`5`**, **`4`**, **`3`**, **`2`**, **`1`**. |
| Comment Card | Rich card | Displays comment text, Clarity / Pacing / AI Hints mini-rating boxes, timestamp, and upvote **`ThumbsUp`** button. |
| Pagination | Page size selector | **`4`**, **`6`**, **`10`**, **`20`** per page. |

#### Tab 4 — `Session Context`

| Element | Exact UI Label / Control | Behavior |
|---|---|---|
| Overview | Session overview | 4 stat tiles summarizing session delivery. |
| Table | **`Experiment Information`** | Structured metadata table for the linked experiment. |
| Card / Link | **`Experiment Description`** → **`View Full Experiment Details`** | Navigates to `/instructor/content`. |
| List | **`Learning Objectives`** | Bullet list of configured experiment objectives. |
| List | **`Resources Provided`** | Safe URL download/reference links attached to the experiment. |

### 8.3 Detailed Step-by-Step "How to Use" Workflows

1. Open a session from `/instructor/feedback` → **`View`** (lands on **`Detailed Ratings`** by default).
2. Compare **`This Session vs Subject Average`** and toggle lines in **`Rating Trends (Last 5 Sessions)`**.
3. Click **`Export Feedback Responses`** under **`Response Summary`** to download raw anonymized CSV data.
4. Click any star segment inside **`Detailed Rating Breakdown`** (or a bar in **`Overall Rating Distribution`**) to jump straight to **`Feedback (N)`** filtered to that star rating.
5. In **`Feedback (N)`**, combine sentiment pills, search, sort (**`latest`**, **`helpful`**, **`highest`**, **`lowest`**), and the star filter (`all`, `5`–`1`), and click **`ThumbsUp`** to highlight actionable comments.
6. Switch to **`Overview`** to review **`Key Automated Insights`** and page through **`Recent Student Comments`** (**`Prev`** / **`Next`**).
7. Switch to **`Session Context`** to verify **`Experiment Information`**, **`Learning Objectives`**, **`Resources Provided`**, or click **`View Full Experiment Details`** (`/instructor/content`).

### 8.4 Edge Cases, Guards & Troubleshooting Table

| Symptom / Edge Case | Cause | Resolution / Behavior |
|---|---|---|
| Comment shows italic **`No text provided`** | Student submitted star ratings without a written comment | Normal behavior; the star ratings still contribute to KPIs and charts. |
| **`Prev` / `Next`** pagination missing in **`Overview`** | `filteredFeedback.length <= overviewPageSize` | Pagination controls render only when comments exceed one page. |
| Clicking a rating bar switches tabs unexpectedly | Intentional cross-filtering | Clicking a bar in **`Detailed Rating Breakdown`** jumps to **`Feedback (N)`** filtered to that star; reset the star filter to **`all`** to see all responses again. |

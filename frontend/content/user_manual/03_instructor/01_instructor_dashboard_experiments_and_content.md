# Chapter 1: Instructor Dashboard, Experiments, Content Studio & Authoring Tools (Exhaustive Manual)

This chapter is the complete, page-by-page, option-by-option, click-by-click reference for the NexLab Instructor Portal entry route, navigation shell, dashboard, subjects & experiments catalog, experiment creation wizard, experiment editor, Content Studio (all 12 block types + Question Bank + AI Viva), SPARK checkpoints & rubrics, student responses panel, legacy content redirects, standalone compiler, and viva redirect.

> **Access Guard:** All `/instructor/*` routes are wrapped in `PortalAuthGuard` (`requiredRole="instructor"`, loading label `Loading instructor studio…`). Accounts with `must_change_password === true` are blocked by `PasswordGate` until the temporary password is replaced.

---

## 1. Instructor Shell & Navigation (`InstructorShell` & `InstructorWorkspaceTabs`)

**Sources:** `frontend/components/layout/InstructorShell.tsx`, `frontend/components/layout/InstructorWorkspaceTabs.tsx`

### 1.1 Desktop Sidebar Navigation
| Group | Exact Label | Route | Purpose |
| :--- | :--- | :--- | :--- |
| **TEACHING WORKSPACE** | `Dashboard` | `/instructor/dashboard` | Daily class, session, alert, and grading overview. |
| **TEACHING WORKSPACE** | `Experiments & Exams` | `/instructor/experiments` | Subjects, experiments, templates, and subject-scoped timed exams. |
| **TEACHING WORKSPACE** | `Sessions` | `/instructor/sessions` | Schedule and manage live lab sessions. |
| **TEACHING WORKSPACE** | `Compiler` | `/instructor/compiler` | Standalone multi-language code playground. |
| **TEACHING WORKSPACE** | `Live Conductor` | `/instructor/live-lab` | Real-time classroom orchestration and monitoring. |
| **TEACHING WORKSPACE** | `Grading Hub` | `/instructor/grading` | Submission queue, code grading, and viva reviews. |
| **TEACHING WORKSPACE** | `Analytics Pulse` | `/instructor/analytics` | Class performance, student progress, and concept mastery. |
| **CLASS & INSIGHTS** | `Class Management` | `/instructor/management` | Manage enrolled sections and rosters. |
| **CLASS & INSIGHTS** | `Student Feedback` | `/instructor/feedback` | Review student ratings and feedback. |
| **CLASS & INSIGHTS** | `Announcements` | `/instructor/announcements` | Post announcements to assigned classes. |
| **CLASS & INSIGHTS** | `Reports Studio` | `/instructor/reports` | Build and export teaching reports. |
| **ACCOUNT** | `My Profile` | `/instructor/profile` | Manage instructor profile details. |
| **ACCOUNT** | `Teaching Settings` | `/instructor/settings` | Configure default experiment and teaching settings. |
| **ACCOUNT** | `Sign Out` | *(Action)* | Calls `authService.logout()`, clears auth, navigates to `/login`. |

### 1.2 Top Header Controls & Mobile Navigation
| Control | Exact Label / Placeholder | Shortcut / Behavior |
| :--- | :--- | :--- |
| **Collapse Sidebar** | `Toggle Sidebar` | Collapses/expands left sidebar rail. |
| **Global Search** | `Search students, experiments, sessions, or reports...` *(mobile: `Search students, experiments, sessions...`)* | `Ctrl+K` quick jump across portal entities. |
| **Ask AI Button** | `Ask AI` (`title="Ask AI Copilot — Ctrl+/"`) | Dispatches `nexlab:toggle-copilot` to open docked AI Copilot. |
| **Notifications / Profile Menu** | `ShellNotifications`, `ShellProfileMenu` | Alerts + links to `/instructor/profile` and `/instructor/settings`. |
| **Mobile Bottom Tab Bar** | `Home`, `Sessions`, `Grading`, `Classes`, `More` | Fixed bottom navigation on small viewports (`More` opens sheet). |
| **Workspace Tabs (`InstructorWorkspaceTabs`)** | `Experiments` → `/instructor/experiments` · `Timed Exams` → `/instructor/exams` | Shared switcher (`aria-label="Experiments and exams"`). |

---

## 2. Instructor Root Entry (`/instructor`)

**Source:** `frontend/app/instructor/page.tsx`

### 2.1 Route, Sidebar Path & Access
- **URL:** `/instructor`
- **Access:** Authenticated `instructor` role.
- **Behavior:** Server-side redirect (`redirect('/instructor/dashboard')`). No interactive UI controls.

---

## 3. Instructor Dashboard (`/instructor/dashboard`)

**Source:** `frontend/app/instructor/dashboard/page.tsx`

### 3.1 Route, Sidebar Path & Access
- **URL:** `/instructor/dashboard` (supports `?subject_id=<id>` query filter)
- **Sidebar Path:** `TEACHING WORKSPACE` → `Dashboard`
- **Access:** `instructor` role. Loads `sessionService.getDashboard(subjectId)` and `experienceService.dashboardAttention()`.

### 3.2 Complete UI & Options Reference Table
| Region / Control | Exact Label / Values | Default / Options | Action / Behavior |
| :--- | :--- | :--- | :--- |
| **Greeting Hero** | `Good morning,` / `Good afternoon,` / `Good evening,` + `{instructorName}` | Dynamic by clock | Shows tagline `Teaching {sections_taught} section(s) · {student_count} enrolled students`. |
| **Live Lab Active Banner** *(visible when `active_session_count > 0`)* | `{title}` (fallback `Live Lab Session Active`), `Started {m}m ago`, `Joined: {joined}/{enrolled}`, `Avg Focus: {pct}%`, `Checkpoints: {pct}%`, `Alerts: {count}`, button **`Open Conductor`** | Hidden if 0 active sessions | Opens `/instructor/sessions/{active_session_id}/live` (fallback `/instructor/live-lab`). |
| **Subject Filter Dropdown** | `Subject:` | `All Assigned Subjects ({count})` + each assigned subject | Updates `?subject_id=` in URL and re-queries dashboard KPIs. |
| **Clear Filter** | `Clear` *(visible when filtered)* | — | Removes `subject_id` filter. |
| **Refresh Button** | `Refresh` (`Syncing…` while fetching) | — | Re-fetches dashboard and attention alerts. |
| **KPI Card 1** | `My Students` | Count | Links to `/instructor/analytics?tab=students`. |
| **KPI Card 2** | `My Experiments` | Count | Links to `/instructor/experiments`. |
| **KPI Card 3** | `Active Sessions` | Count | Links to active Conductor or `/instructor/sessions`. |
| **KPI Card 4** | `Pending Grading` | Count + `+{n} in last 24h` or `All graded` | Links to `/instructor/grading`. |
| **Attention Needed Strip** | Up to **4** severity-coded action chips (levels `1–3`) | From `dashboardAttention()` | Each chip navigates directly to its target route. |
| **Upcoming Sessions** *(Desktop main)* | Header links `View all →`, `Schedule` | Up to **4** upcoming sessions | Displays upcoming lab sessions. |
| **Student Performance Donut** *(Desktop main)* | Categories: `Excellent`, `Good`, `Needs Support`, `At Risk` | Insight callout | Displays `insufficient graded records` note if `< 5` graded students or `< 50%` of enrolled students are graded. |
| **Recent Submissions** *(Desktop main)* | Link `Grade Queue →` | Up to **5** submissions | Shows `passed/total` pill, `{grade} pts`, relative time; opens `/instructor/grading?experiment=...&student=...`. |
| **Calendar** *(Desktop right rail)* | `Today`, `Previous Week`, `Next Week`, `+ Schedule a Session` | Weekly picker | Session dots mark days with scheduled labs. |
| **Quick Actions** *(Desktop right rail)* | `New Experiment`, `Open Conductor` / `Start Session`, `Grade Queue ({n})`, `View Reports` | 4 buttons | Direct shortcuts to common workflows. |
| **Concept Mastery** *(Desktop right rail)* | Link `Analytics →` | Mastery bars | Top/weakest concepts across scope. |
| **Recent Activity** *(Desktop right rail)* | Link `View all →` | Up to **5** events | Events: `session_ended`, `plagiarism`, `final_submission`, `all_checkpoints_passed`, `graded`. |
| **Mobile Controls** | Quick actions: `Live Lab`, `Schedule`, `Grading` (badge), `Reports`; Segmented tabs: `Sessions`, `Feed`, `Analytics` | Responsive | Replaces multi-column layout on mobile. |

### 3.3 Step-by-Step "How to Use" Workflows
1. **Scope Dashboard to One Subject:** Open **Subject:** dropdown → select the subject → verify `?subject_id=` updates and KPI cards/charts refresh → click **Clear** to return to all subjects.
2. **Jump Into a Live Lab:** When the pulsing **Live Lab Active Banner** appears, check `Joined`, `Avg Focus`, `Checkpoints`, and `Alerts` → click **Open Conductor**.
3. **Clear Pending Grading:** Click **Pending Grading** KPI card (or **Grade Queue ({n})** in Quick Actions) → or click a specific row in **Recent Submissions** to open that student directly in Grading Hub.
4. **Check Weekly Schedule:** Use **Previous Week** / **Next Week** in **Calendar** → click a dotted day to inspect sessions → click **+ Schedule a Session** to book a new lab.

### 3.4 Edge Cases, Guards & Troubleshooting
| Condition | Behavior / Cause | Fix |
| :--- | :--- | :--- |
| `insufficient graded records` callout on Student Performance | `< 5` graded students or `< 50%` of enrolled learners graded. | Grade more submissions in `/instructor/grading` before interpreting distribution. |
| Live Lab banner not showing | No session is currently active (`active_session_count === 0`). | Click **Refresh** or start a session from `/instructor/sessions`. |

---

## 4. Subjects, Experiments & Subject Control Center (`/instructor/experiments`)

**Source:** `frontend/app/instructor/experiments/page.tsx`

### 4.1 Route, Sidebar Path & Access
- **URL:** `/instructor/experiments` (supports `?subject_id=<id>` to open a Subject Control Center directly)
- **Sidebar Path:** `TEACHING WORKSPACE` → `Experiments & Exams` (tab `Experiments`)
- **Access:** `instructor` role.

### 4.2 Complete UI & Options Reference Table

#### A. Main Overview (No Subject Selected)
| Region / Control | Exact Label / Values | All Dropdown Options / Defaults | Action / Behavior |
| :--- | :--- | :--- | :--- |
| **Top Actions** | `View Templates`, `New Experiment` | — | Opens **Experiment Template Library** modal, or navigates to `/instructor/experiments/new`. |
| **Metric Cards (4)** | `Subjects` (`↑ Assigned to you`), `Total Experiments`, `Published Experiments`, `Average Rating` | `— (no feedback yet)` if no ratings | Dynamic counts from loaded subjects/experiments & `getFeedbackOverview`. |
| **Main Tabs** | `Subjects ({n})`, `All Experiments ({n})` | Default: `Subjects` | Switches between grouped Subject cards and flat Experiments view. |
| **View Mode Toggle** | `Grid`, `List` | Default: `List` | Toggles card grid vs. detailed list rows. |
| **Subjects Tab Filter** | Search: `Search subjects by name, code, or year...`; Scope toggle: `Active`, `Archived / Past`, `All` | Default: `Active` | Filters subject cards; archived badge shows `Archived`. |
| **Subject Card Actions** | Card click, `⋯` (`title="Edit subject settings"`), `→` (`aria-label="Open {name}"`) | — | Opens Subject Control Center (`⋯` jumps directly to `Subject Settings & Edit`). |
| **All Experiments Search** | `Search experiments by title, aim, or concepts...` | — | Filters by title, aim, or concept tag. |
| **Difficulty Filter** | `aria-label="Filter by difficulty"` | `Difficulty: All` (`all`), `Intro (Level 1)` (`1`), `Intermediate (Level 2)` (`2`), `Advanced (Level 3)` (`3`), `Expert (Level 4)` (`4`) | Filters experiments by difficulty level. |
| **Sort Dropdown** | `aria-label="Sort experiments"` | `Sort: Exp #` (`exp_number`), `Sort: Newest` (`newest`), `Sort: Title A–Z` (`title`), `Sort: Hardest First` (`difficulty_desc`), `Sort: Most Used` (`sessions_desc`) | Sorts visible list (note: UI sorts by `title` or `exp_number` in current memo). |
| **Status Filter** | `aria-label="Filter by status"` | `Status: All` (`all`), `Published` (`published`), `Draft` (`draft`) | Filters published vs. draft experiments. |
| **Subject Filter** | `aria-label="Filter by subject"` | `Subject: All` (`all`) + each assigned subject | Scopes experiments to one subject. |
| **Clear Filters** | `Clear` *(shown when any filter active)* | — | Resets search, difficulty, status, tag, and subject filters. |
| **Experiment Actions (Grid)** | `Manage`, `Schedule` | — | Opens `/instructor/experiments/{id}/edit` or `/instructor/sessions/schedule`. |
| **Experiment Actions (List)** | `Manage`, `Publish` / `Unpublish`, `Schedule Lab` | — | Edit, toggle publish state, or schedule a lab session. |

#### B. Subject Control Center (`?subject_id=<id>`)
Breadcrumb: `Instructor › Experiments › {subject_name}` (clicking `Instructor` or `Experiments` returns to overview).
- **Header Sub-Tabs:** `Experiments ({n})`, `Exams ({n})`, `Subject Settings & Edit`.
- **Top-Right Buttons:** `New Exam` *(only on `Exams` tab)*, `New Experiment` *(pre-fills `?subject_id=`)*.
- **Sub-Tab 1 — `Experiments`:**
  - **Search:** `Search experiments in this subject...`
  - **Difficulty:** `All Levels` (`all`), `Level 1 (Basic)` (`1`), `Level 2 (Intermediate)` (`2`), `Level 3 (Advanced)` (`3`), `Level 4 (Expert)` (`4`)
  - **Sort:** `Sort: Exp #`, `Sort: Newest`, `Sort: Title A–Z`, `Sort: Hardest First`, `Sort: Most Used`
  - **Status:** `All Status` (`all`), `Published` (`published`), `Draft` (`draft`)
  - **Concept Tag:** `All Tags` (`all`) + sorted unique `concept_tags`
  - **View Toggle:** `Grid` / `List`
  - **Card Actions:** `Edit`, `View →` (both navigate to `/instructor/experiments/{id}/edit`), Trash icon (`aria-label="Delete {title}"`, confirmation dialog).
  - **Right Sidebar — `Subject Analytics`:** `Experiments`, `Total Students`, `Utilization Rate` (`% published`), `Average Rating`.
  - **Right Sidebar — `Quick Actions`:** `New Experiment`, `Import from Template`, `Duplicate Subject` (`experienceService.duplicateSubject`), `Manage & Edit Subject` (switches to `settings` tab), `Delete Subject` (confirmation dialog; warns subjects with existing lab sessions cannot be deleted).
  - **Right Sidebar — `Need Help?`:** `Browse Templates →`.
- **Sub-Tab 2 — `Exams`:**
  - Empty state: `No Exams Yet` + `Create First Exam` button.
  - Exam cards show type pill (`MCQ`, `Coding`, `Mixed`), optional `% Weight` badge, `Published` / `Draft` pill, title, description (truncated to 100 chars), `{duration_minutes} min`, `{question_count} Qs`, `Pass: {pass_threshold}%`, `{attempt_count} attempts`, optional `Opens … → Due …`.
  - Card click opens `/instructor/exams/{id}/edit`. Card buttons: `Publish` / `Unpublish`, `Delete` (confirmation warns all questions and student attempts will be lost).
- **Sub-Tab 3 — `Subject Settings & Edit`:**
  - `Subject Icon & Logo` (`SubjectIconPicker`, `uploadScope="instructor"`)
  - `Subject Name` *(required)*
  - `Subject Code` *(required; uppercased on save)*
  - `Subject Description` (`textarea`, `rows={3}`, placeholder `Enter detailed subject description...`)
  - `Max Marks Weighting` (integer `0–10000`)
  - `Enrolled Students (Headcount)` *(disabled read-only)*
  - Submit button: `Save Subject Changes` (`Saving Changes...` while busy)

#### C. Modals
1. **`Experiment Template Library` Modal (`View Templates` / `Import from Template` / `Browse Templates →`):**
   Contains **6 built-in templates** (clicking any redirects to `/instructor/experiments/new?template={id}`):
   | ID | Title | Category | Difficulty | Language |
   | :--- | :--- | :--- | :--- | :--- |
   | `tpl-1` | `Binary Search Trees & Traversal` | Data Structures | Medium | Python |
   | `tpl-2` | `Sorting Algorithm Benchmarking` | Algorithms | Hard | C++ |
   | `tpl-3` | `SQL Joins & Aggregation Queries` | Database Systems | Easy | SQL |
   | `tpl-4` | `Object-Oriented Programming Quiz` | Python Programming | Easy | Python |
   | `tpl-5` | `Linked List Reversal & Merge` | Data Structures | Medium | Java |
   | `tpl-6` | `Graph Dijkstra Shortest Path` | Algorithms | Hard | C++ |
2. **`Create New Exam` Modal (`New Exam` / `Create First Exam`):**
   - `Exam Title *` (placeholder `e.g. Midterm — Data Structures`, required)
   - `Description` (`rows={2}`, placeholder `Brief instructions for students (optional)`)
   - `Exam Type`: `MCQ Only` (`mcq`), `Coding Only` (`coding`), `Mixed (MCQ + Coding)` (`mixed`)
   - `Duration (minutes)`: number, `min="5"`, default `30`
   - `Max Attempts`: number, `min="1"`, default `1`
   - `Pass Threshold (%)`: number, `min="0"`, `max="100"`, default `40`
   - `Grade Weight (% contribution to final grade)`: `0 = not graded`, `min="0"`, `max="100"`, `step="5"`, default `0`
   - Buttons: `Cancel`, `Create Exam` (disabled until title non-empty; busy label `Creating…`)

### 4.3 Step-by-Step "How to Use" Workflows
1. **Start From a Built-in Template:** Click **View Templates** → click one of the 6 templates → wizard opens pre-populated at `/instructor/experiments/new?template=tpl-X`.
2. **Duplicate an Entire Subject:** Click a subject card → in right sidebar **Quick Actions**, click **Duplicate Subject** → toast confirms `{experiments_cloned}` cloned experiments.
3. **Create a Subject Timed Exam:** Open a subject → click **Exams** sub-tab → click **New Exam** → fill `Exam Title *`, pick `Exam Type`, set duration/attempts/pass threshold/grade weight → click **Create Exam** → click the new card to add questions in `/instructor/exams/{id}/edit`.
4. **Update Subject Metadata & Max Marks:** Open a subject → click **Subject Settings & Edit** → update icon/name/code/description/max marks → click **Save Subject Changes**.

### 4.4 Edge Cases, Guards & Troubleshooting
| Exact Message / Behavior | Cause | Fix |
| :--- | :--- | :--- |
| `No Subjects Assigned Yet` | Institution Admin has not assigned any section subject. | Ask your Institution Admin to assign subjects/sections. |
| `Subject name is required.` / `Max marks must be an integer between 0 and 10000.` | Invalid Subject Settings form input. | Enter a name and integer between `0` and `10000`. |
| `Subjects with existing lab sessions cannot be deleted.` | Deleting a subject that already has lab sessions. | Archive or retain the subject instead of deleting it. |

---

## 5. Create New Experiment Wizard (`/instructor/experiments/new`)

**Source:** `frontend/app/instructor/experiments/new/page.tsx`

### 5.1 Route, Sidebar Path & Access
- **URL:** `/instructor/experiments/new` (supports `?subject_id=<id>` and `?template=tpl-1..tpl-6`)
- **Access:** `instructor` role. Inherits default options from `experienceService.getSettings()`. Right sidebar provides `Quick Tips` and `Need Help?` (`Fill Sample`, `All Labs`).

### 5.2 Complete UI & Options Reference Table (4 Steps)
| Step | Exact Field Label | Type / All Options / Defaults | Validation / Notes |
| :--- | :--- | :--- | :--- |
| **1. Basics** | `Subject *` | Select assigned subject | Required. Shows hint if no subjects assigned. |
| **1. Basics** | `Exp # *` | Number | Auto-numbers to `max + 1` for selected subject until manually edited. |
| **1. Basics** | `Weightage (Marks) *` | Number | Contributes `(score / max marks) × weightage`. |
| **1. Basics** | `Delivery Mode *` | `Lab Experiment`, `Practice Mode`, `Timed Exam` | `Timed Exam` reveals `Available From`, `Due Date / Window Closes`, `Duration (Minutes)` (`5–300`), `Max Attempts` (`1–10`), `Pass Threshold (%)` (`0–100`), `Shuffle Question Order for Students`. |
| **1. Basics** | `Experiment Title *` | Text | Required. |
| **1. Basics** | `Short Description / Aim *` | Textarea | Max **200 characters**. |
| **2. Classification & Rules** | `Difficulty Level *` | `Level 1 — Introductory`, `Level 2 — Intermediate`, `Level 3 — Advanced`, `Level 4 — Expert` | Required. |
| **2. Classification & Rules** | `Default Execution Time Limit *` | `5`, `10` (default), `15`, `30`, `60` sec | Hidden when `delivery_mode === 'exam'`. |
| **2. Classification & Rules** | `Grade Scale` | `100-point`, `10-point` | Additional scales (`80`, `50`, `25`) appear in the Edit view. |
| **2. Classification & Rules** | `Experiment Type` | `Coding Lab`, `Quiz Only`, `Mixed (Theory + Code + Quiz)`, `Reading & Conceptual` | Controls authoring emphasis. |
| **2. Classification & Rules** | `Concept Tags *` | Tag chips (Enter or comma `,`) | Lowercased `[a-z0-9-]`. |
| **2. Classification & Rules** | `Allowed Programming Languages` | Multi-select (`engine === 'docker'`, fallback `python`, `cpp`, `java`, `sql`, `c`, `javascript`) | Languages students can run. |
| **2. Classification & Rules** | `Prerequisites (Optional)` / `Learning Outcomes (Optional)` | Textareas | Optional guidance shown to learners. |
| **3. Experiment Options** | `Enable Viva Voice Evaluation` / `Enable Browser Lockdown` / `Allow AI Hints & Assistance` | Checkboxes | Optional lab behaviors. |
| **4. Grading & Rubric Weights** | `Test Cases (%)` (`60`), `Lab Report (%)` (`20`), `Code Quality (%)` (`10`), `Viva Voice (%)` (`10`), `Quiz Block (%)` (`0`) | Numbers | **Must sum to exactly `100%`.** Submit creates Draft & redirects to `/instructor/experiments/{id}/edit?tab=content`. |

### 5.3 Step-by-Step Workflow
1. Complete **1. Basics** (`Subject *`, `Exp # *`, `Weightage *`, `Delivery Mode *`, `Experiment Title *`, `Short Description / Aim *`).
2. Complete **2. Classification & Rules** (difficulty, run limit, grade scale, type, concept tags, languages, optional prerequisites/outcomes).
3. Toggle **3. Experiment Options** (`Viva`, `Browser Lockdown`, `AI Hints`).
4. Adjust **4. Grading & Rubric Weights** until total equals **`100%`**, then submit. You land immediately on the **Pre-lab Content** tab of the new draft experiment.

---

## 6. Edit Experiment Studio (`/instructor/experiments/[experimentId]/edit`)

**Sources:** `frontend/app/instructor/experiments/[experimentId]/edit/page.tsx`, `ExperimentDesign.tsx`, `ExperimentResponsesPanel.tsx`, `studio/ContentStudio.tsx`, `studio/editors.tsx`

### 6.1 Route, Sidebar Path & Access
- **URL:** `/instructor/experiments/[experimentId]/edit` (supports `?tab=content|design|responses`)
- **Header:** Shows `#{exp_number} — {title}`, status subtitle (`Published — visible to students.` or `Draft — hidden from students.`), and `Back to Experiments` link.

### 6.2 Tab 1: `Details & Configuration`
- Edits all wizard fields plus expanded **`Grade Scale`** (`100`, `80`, `50`, `25`, `10`), **`Prerequisites`**, **`Learning Outcomes`**, and **`Block Grading Points`** (`Save Block Weights` assigns points to each `assign`, `quiz`, and `viva` block).
- **`Save Changes`** is disabled whenever rubric weights do not sum to **`100%`**.

### 6.3 Tab 2: `Pre-lab Content ({count})` (`ContentStudio`)
- **Auto-save:** Debounced **`700 ms`** save (`saving` → `saved` timestamp) on every edit; sets `content_dirty = true` (`● edits pending`). Integrates with docked **AI Copilot** button.
- **Publishing Controls (Top Banner):**
  - Draft: `○ Draft` · `Draft · auto-saving` · button **`Publish Experiment`**
  - Published & synced: `✓ Published` · `Up to date` · button **`Unpublish`**
  - Published with pending edits: `✓ Published` · `● edits pending` / `● Unpublished changes` · buttons **`Republish changes`**, **`Unpublish`**
  - Preview toggle: **`Preview as Student`** ↔ **`Back to Editor`** (interactive code, media, and quizzes)
- **Pages Stepper Card:** `Add Page`, `Reorder Pages` / `Done Reordering` (move earlier/later arrows), per-page gear icon / `Page Settings` modal:
  - `Page Title` (placeholder `e.g. 1. Introduction`)
  - `Make page live to students immediately` checkbox (`Live` vs `Draft` badge)
  - `Scheduled Release (optional)` (`datetime-local`)
  - `Delete Page` *(moves blocks to Default page; blocked if only 1 page remains)*
- **Block Actions (every cell):** Insert before/after (`+ Insert block`, `+ Add Content Block`), move up/down, move to another page, duplicate *(Quiz duplicate copies questions)*, delete (confirmation modal).

#### All 12 Content Studio Block Types (`studio/editors.tsx`)
| Group | Block Type | Exact Controls, Fields, Limits & Defaults |
| :--- | :--- | :--- |
| **Content** | **`Markdown`** | Split-pane `Markdown` / `Preview` + AI chip **`Generate notes`** (appends drafted notes without overwriting manual content). |
| **Content** | **`Rich text`** | Split-pane `HTML / text` / sanitized `Preview` (DOMPurify). |
| **Content** | **`Code cell`** | `Language` select, `Students can run this` checkbox (default `true`), `Required Packages / Modules` (quick-add: `matplotlib`, `pandas`, `numpy`, `scipy`, `requests`, `seaborn`, `scikit-learn`, `sympy`), `Stdin (optional)`, **`Test run`** button (live engine, ungraded, displays stdout/stderr/time/memory + matplotlib plots). |
| **Media** | **`Image`** | Tabs: **`Paste URL`** / **`Upload File`** (PNG/JPG/GIF/WebP, **max 15 MB**), `Alt text (accessibility)`, `Caption (shown below)`, live preview. |
| **Media** | **`Video`** | Tabs: **`Paste URL`** (YouTube, Vimeo, direct MP4/WebM) / **`Upload File`** (MP4/WebM/OGG, **max 25 MB**), embedded player preview. |
| **Media** | **`PDF`** | Tabs: **`Paste URL`** / **`Upload File`** (`.pdf`, **max 15 MB**), inline PDF iframe preview. |
| **Media** | **`HTML embed`** | Split-pane `HTML source` / `Sandboxed preview` (`sandbox="allow-scripts allow-popups allow-forms"`). |
| **Media** | **`Link`** | `URL`, `Button label` (placeholder `Open the reference`), `Description (optional)`. |
| **Media** | **`Download`** | Tabs: **`Paste URL`** / **`Upload File`** (**max 15 MB**), `Display filename`, `Kind` (`pdf`, `csv`, `xlsx`, `zip`, `txt`, `other`). |
| **Interactive** | **`Quiz`** | Config: `Pass %` (`70`), `Max attempts` (`3`), `Cooldown (min)` (`30`), `Time limit (min)` (blank = untimed, auto-submits at 0), `Shuffle questions` (`true`). Authoring: `New question`, **2–6 options (`A`–`F`)** via **`+ Option`** / `×`, `Correct: A..F`, **`Add question`**. Question Bank: **`Bank it`** (save draft to bank), **`From bank` / `Hide bank`**, **`Import`**. |
| **Interactive** | **`Coding task`** | AI chip **`Generate starter code`**. Config: `Language`, `Pass %` (`60`), `Time limit (s)` (`5`), `Submission deadline (optional)` (`datetime-local`), `Required Packages / Modules`. Content: `Instructions (shown to students)`, `Starter code (pre-filled in the student editor)`. Test Cases Suite: live `Public` / `Hidden Private` counts, **`Add Public Sample Test Case`**, **`Add Hidden Private Test Case`**. Per test case: `Hidden Private Test (graded silently upon submission)` checkbox, `Weight` (`min=1`, default `1`), `Input (stdin)`, `Expected Output (stdout)`, Delete button. *(No dedicated Reference Solution field — verify solutions using a temporary `Code cell` + `Test run`.)* |
| **Interactive** | **`AI Viva`** | `Source`: `Topics I specify` (`topics`) or `From experiment content` (`content`). Fields: `Topics (comma-separated)`, `Questions` (`1–10`, default `5`), `Difficulty (1–4)` (optional), `Pass %` (`70`). Actions: **`Generate questions`**, preview → **`Apply to block`** / **`Discard`**, **`+ Add Question`** (manual edit: prompt, `Expected Answer / Rubric Key Points`, `Topics`, `Difficulty (1–4)`), **`Regenerate`**. |

### 6.4 Tab 3: `Rubrics & Checkpoints` (`ExperimentDesign`)
4 toggleable cards (or view `all`):
1. **`Checkpoints (SPARK)`:** Reorderable up/down milestones with `Checkpoint Title`, `Description`, `Step Order #`, `Weight (% of code score)`, `Linked Content Page`, `Verification Test Cases` (public/hidden toggles), `Lock next page until this checkpoint passes (Gated milestone)`.
2. **`Rubric Scoring Distribution`:** `Code (Test Cases)`, `MCQ Quiz`, `Oral Viva`, `Code Quality`, `Lab Report`. **`Save Rubric`** disabled unless sum = **`100%`**.
3. **`Proctoring Security & Monitoring`** (**`Save Proctoring Settings`**): `Lockdown Fullscreen`, `Block Copy / Paste`, `Block Tab Switching`, `Plagiarism AI Scan`, `Focus ML Monitoring`, `Webcam Verification`.
4. **`Experiment Mode & Behavior`:** `Coding`, `Mixed`, `Quiz Only`, `Reading` (saves immediately on click) + `Show Public Rankings for this Experiment` toggle.

### 6.5 Tab 4: `Student Responses` (`ExperimentResponsesPanel`)
- **Summary Header KPIs:** `Enrolled`, `Submitted Code`, `Graded`, `Modules / Checkpoints`, **`Refresh`** (`Refreshing…` while fetching).
- **3 Sub-Tabs:**
  1. **`Code & Rubric Grades ({n})`:** Table columns `Student`, `Test Cases` (`passed/total (language)` or `Not submitted`), `Auto`, `Quality`, `Viva / Quiz` (`V:X% / Q:Y%`), `Final`, `Review` (**`Inspect`** opens `/instructor/grading?experimentId=...&studentId=...`; disabled when no submission).
  2. **`Content & Quiz Blocks ({n})`:** Expandable accordion per module showing `{completed}/{total} ({pct}%)`, optional `Avg {score}%`, and per-student rows (`Completed` / `In Progress`, `Score`, `att.`, `% watched`, and key-value answer pills truncated safely).
  3. **`Checkpoints ({n})`:** Expandable accordion per checkpoint showing `Required` badge if gated, `{passed}/{total} passed ({pct}%)`, and per-student `Passed` / `Pending` rows.
- **Error State:** `Could not load student component responses.` with **`Retry`** button.

---

## 7. Legacy Content Library Routes (`/instructor/content/*`)

All **5** legacy Content Library routes automatically redirect to **`/instructor/experiments`** because content authoring is merged into each experiment's **Pre-lab Content** tab:

| Route | Source File | Behavior |
| :--- | :--- | :--- |
| `/instructor/content` | `frontend/app/instructor/content/page.tsx` | Server redirect → `/instructor/experiments` |
| `/instructor/content/datasets` | `frontend/app/instructor/content/datasets/page.tsx` | Server redirect → `/instructor/experiments` |
| `/instructor/content/pdfs` | `frontend/app/instructor/content/pdfs/page.tsx` | Server redirect → `/instructor/experiments` |
| `/instructor/content/quizzes` | `frontend/app/instructor/content/quizzes/page.tsx` | Server redirect → `/instructor/experiments` |
| `/instructor/content/videos` | `frontend/app/instructor/content/videos/page.tsx` | Server redirect → `/instructor/experiments` |

---

## 8. Standalone Compiler (`/instructor/compiler`)

**Source:** `frontend/app/instructor/compiler/page.tsx`
- **Sidebar Path:** `TEACHING WORKSPACE` → `Compiler`
- **Implementation:** Renders the shared `<CompilerPlayground Shell={InstructorShell} />` component inside the Instructor Shell for ad-hoc code testing and package verification outside an experiment.

---

## 9. Viva Redirect (`/instructor/viva`)

**Source:** `frontend/app/instructor/viva/page.tsx`
- **Behavior:** Client-side redirect (`router.replace('/instructor/grading')`). AI Viva authoring is configured inside each experiment's **Pre-lab Content** tab (`AI Viva` block), while student viva submissions are reviewed in **Grading Hub** (`/instructor/grading`).

---

## 10. Master Troubleshooting & Guards Table

| Symptom / Exact Error | Cause | Resolution |
| :--- | :--- | :--- |
| `Save Changes` / `Save Rubric` disabled | Rubric percentages do not sum to `100%`. | Balance the 5 rubric fields until total = **`100%`**. |
| Students don't see edits on a published experiment | Auto-saved edits remain staged as `● edits pending`. | Click **`Republish changes`** in Content Studio and confirm each page badge reads **`Live`**. |
| `Cannot delete the only page.` | Attempted deleting the last remaining Content Studio page. | Keep at least one page; edit its title or clear its blocks instead. |
| `Upload failed.` | File exceeds **25 MB** (video) or **15 MB** (image/PDF/download), or invalid extension. | Compress/resize file or switch to **`Paste URL`**. |
| `Fill the question and all N options.` | Blank question or blank option slot when adding MCQ. | Fill every option slot or remove extras with `×` (min 2 options). |
| `Fill the question and options first to bank it.` | Clicked **`Bank it`** with incomplete draft. | Complete question text and options first. |
| `Enter at least one topic (comma-separated).` | Clicked **`Generate questions`** in AI Viva `Topics I specify` mode with empty topics. | Enter one or more comma-separated topics or switch `Source` to `From experiment content`. |
| `Run failed — is the execution engine up?` | Playground backend unreachable during `Code cell` **`Test run`**. | Retry shortly or escalate to Platform Admin if persistent. |
| `Could not load student component responses.` | API fetch error on `Student Responses` tab. | Click **`Retry`** or **`Refresh`**. |
| `Inspect` button disabled in `Code & Rubric Grades` | Student has not submitted code yet (`has_submission === false`). | Wait until the student submits; inspect pre-lab blocks in `Content & Quiz Blocks` meanwhile. |

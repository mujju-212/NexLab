# Chapter 02 — Instructor Sessions & Live Lab Conductor Manual

> **Deep Expansion Pass 12** — Exhaustive, page-by-page, option-by-option, click-by-click reference covering every screen, control, dropdown value, modal, real-time video component, and intervention workflow across the NexLab Instructor Sessions and Live Lab Conductor suite (7,228 lines of UI source audited).

**Covered Pages & Components**
1. `/instructor/sessions` (`frontend/app/instructor/sessions/page.tsx` — 1,856 lines)
2. `/instructor/sessions/schedule` (`frontend/app/instructor/sessions/schedule/page.tsx` — 758 lines)
3. `/instructor/sessions/[sessionId]/live` (`frontend/app/instructor/sessions/[sessionId]/live/page.tsx` — 2,572 lines)
4. `/instructor/sessions/[sessionId]/student/[studentId]` (`frontend/app/instructor/sessions/[sessionId]/student/[studentId]/page.tsx` — 1,108 lines)
5. `/instructor/live-lab` (`frontend/app/instructor/live-lab/page.tsx` — 58 lines)
6. `/instructor/catch-up` (`frontend/app/instructor/catch-up/page.tsx` — 12 lines)
7. `ConductorConference` (`frontend/components/instructor/ConductorConference.tsx` — 618 lines)
8. `StudentScreenViewer` (`frontend/components/instructor/StudentScreenViewer.tsx` — 246 lines)

---

## Page 1: Lab Sessions Hub (`/instructor/sessions`)

### 1.1 Route, Sidebar Path & Access
| Attribute | Value |
| :--- | :--- |
| **Route** | `/instructor/sessions` (optional query param `?notice=no-active-live`) |
| **Sidebar Path** | Instructor Portal → **Sessions** |
| **Access / Role** | Authenticated **Instructor** (`InstructorShell`, `activePage="Sessions"`). Lists only sessions assigned to your account (`per_page: 200`, cached for 30 seconds via React Query). |
| **Related Data** | Also loads non-archived Timed Exams (`examService.listExams()`) to render them on the weekly **Calendar View**. |

### 1.2 Complete UI & Options Reference Table

#### Header & Banners
| Control / Element | Exact Label / Text | Default / Condition | Behavior |
| :--- | :--- | :--- | :--- |
| Primary CTA Button | **Schedule Session** | Always visible | Navigates to `/instructor/sessions/schedule`. |
| Error Banner | `Could not load sessions. Please check your connection and try again.` + **Retry** | Shown on API error | Clicking **Retry** forces a React Query cache invalidation and reloads sessions + exams. |
| Redirect Notice Banner | `No active live lab session is currently running. Start a scheduled session below or schedule a new one.` | Shown when `?notice=no-active-live` is in URL | Dismissible via the **×** (`Dismiss notice`) icon button. |
| Toast Notification | Bottom-right dark toast | Hidden | Appears for 3 seconds after actions (start, end, cancel, delete, save, error). |

#### Top-Level KPI Cards (5)
| Card Label | Subtitle / Sub-text | Calculation |
| :--- | :--- | :--- |
| **Total Sessions** | `Across all your sections` | Total count of returned sessions (`—` while loading). |
| **Live Now** | `Active in laboratory` / `No active sessions` | Sessions with `status === 'active'` or `'live'`. |
| **Upcoming** | `Scheduled sessions` / `No upcoming sessions` | Sessions with `status === 'scheduled'`. |
| **Completed** | `Concluded sessions` / `No completed sessions` | Sessions with `status === 'ended'`. |
| **Need Attention** | `Students flagged` | Sessions with `attention_flags_count > 0`. |

#### Filter Tabs, View Toggle & Dropdowns
| Control | Exact Labels / Options | Default | Behavior |
| :--- | :--- | :--- | :--- |
| **Filter Tabs** | `All Sessions (N)`, `Live (N)`, `Upcoming (N)`, `Completed (N)`, `Cancelled (N)`, `Attention (N)` | `All Sessions` | Filters which section(s) of cards render in List View. |
| **View Mode Toggle** | **List View** \| **Calendar View** | `List View` | Switches between stacked card list and 7-day Monday–Sunday calendar grid. |
| **Mobile Filter Toggle** | `Search & Filters` + active badge count (`Show Filters` / `Hide`) | Collapsed on mobile | Expands/collapses the search and dropdown row on narrow screens. |
| **Search Input** | Placeholder: `Search sessions, experiments or classes...` | `""` | Case-insensitive match across session `title`, `experiment_title`, `subject_name`, and `section_name`. |
| **Class / Section Dropdown** | `all` → `Class / Section`, plus dynamic list of distinct `section_name` values (formatted `Section <name>`) | `all` | Filters sessions by exact `section_name`. |
| **Experiment Dropdown** | `all` → `Experiment`, plus dynamic `[experiment_id, experiment_title]` options | `all` | Filters sessions by `experiment_id`. |
| **Status Dropdown** | `all` → `Status`, `active` → `Live`, `scheduled` → `Upcoming`, `ended` → `Completed`, `cancelled` → `Cancelled` | `all` | Filters sessions by lifecycle status (`active` also matches legacy `'live'`). |
| **Clear Button** | **Clear** | Hidden unless a filter or non-default tab is active | Resets search, all 3 dropdowns to `all`, and tab to `All Sessions`. |
| **Sort Dropdown** | `newest` → `Sort by: Date (Newest)`, `oldest` → `Sort by: Date (Oldest)` | `newest` | Sorts by `scheduled_at \|\| started_at`. |

#### Calendar View Controls
| Control | Exact Label / Behavior |
| :--- | :--- |
| **Week Navigation** | **‹** (previous week, `weekOffset - 1`), **›** (next week, `weekOffset + 1`), **Today** (`weekOffset = 0`). Header shows `Mon D – Sun D, YYYY`. |
| **Legend Pills** | `Live Session` (red dot), `Upcoming Session` (blue dot), `Completed Session` (green dot), `Timed Exam` (amber dot). |
| **Session Block** | Shows start time, `experiment_title`, `Section <name> · <duration> min`. Clicking opens the **Session Details Overview Drawer**. |
| **Timed Exam Block** | Amber left-border card showing time/Timed Exam label, `title`, `Timed Exam · <duration> min · <subject_code>`. Clicking navigates to `/instructor/exams/{id}/edit?tab=live`. |

#### Session Card Actions (List View)
| Status Section | Displayed Stats & Badges | Card Click | Action Buttons (right side) |
| :--- | :--- | :--- | :--- |
| **Live Sessions** | `LIVE` pulsing badge, `Browser Lockdown`, `Focus Monitoring`, `Auto-grading`, `Live Room`, `Students Active` (`online / total` + progress bar), `N Alert(s)` or `Focus Tracking On` / `Standard Session`, `Submissions` count. | Opens Drawer | **Open Conductor** → `/instructor/sessions/{id}/live`; **End Session** → calls `sessionService.end(id)`. |
| **Upcoming Sessions** | `Browser Lockdown`, `Focus Monitoring`, `Starts in` countdown (`X days` / `Xh Ym` / `X mins` / `Starting soon`), `Registered Students`. | Opens Drawer | **Edit** → opens 4-tab Edit Modal; **Start Early** → calls `sessionService.start(id)`. |
| **Completed Sessions** | `Attended` (`X / Y` + progress bar), `Submitted`, `Avg. Score` (`X%` or `—`), `Venue` (`room` or `Virtual Lab`). | Opens Drawer | **View Summary** → opens Drawer; **Grade** → `/instructor/grading`. |
| **Needs Attention** | Red `N Proctor Alert(s)` badge, `subject · Section · STATUS`, scheduled/started time, duration. | Opens Drawer | **Open Conductor** (if active/live) or **Review Flags** (opens Drawer). |
| **Cancelled Sessions** | Strikethrough title, grey `Cancelled` badge, dimmed (`opacity: 0.78`). | Opens Drawer | **View Details** → opens Drawer. |

#### Session Details Overview Drawer (Click Any Session Card)
| Section | Fields Displayed |
| :--- | :--- |
| **Header** | `experiment_title`, status badge (`LIVE`, `UPCOMING`, `COMPLETED`, `CANCELLED`), `subject_name · Section <name>`, **×** close button. |
| **Session Configuration Overview** | `Scheduled Date & Time`, `Duration` (`N Minutes`), `Gate Score Threshold` (`N% (Informational)`), `Late Join Window` (`N Minutes`). |
| **Security & Environment Rules** | `Browser Lockdown Active` / `Standard Browser`, `AI Focus Monitoring Active` / `Focus ML Off`, `Catch-up Lab Allowed` (when enabled). |
| **Session Performance Telemetry** | `Enrolled Headcount`, `Attendance` (`X / Y Attended (Z%)`), `Code Submissions` (`N Final Submissions`), `Class Average Score`. |
| **Operational Actions** | • If **active**: **Launch Conductor Dashboard**<br>• If **scheduled**: **Edit Full Session Configuration**, **Cancel Session** (confirm dialog, notifies students), **Delete** (confirm dialog, permanent)<br>• If **ended**: **Grade Submissions & Reports** (`/instructor/grading`)<br>• If **cancelled**: **Delete Cancelled Session** |

#### Full Sectioned Edit Session Modal (4 Tabs)
| Modal Tab | Field / Control | Type / Range | Notes |
| :--- | :--- | :--- | :--- |
| **1. Session Setup** | `Session Title` | Text input | Placeholder: `e.g. Python Fundamentals — Quiz Lab`. |
| **1. Session Setup** | `Attached Experiment` | Select dropdown | Lists instructor's experiments; appends `(Draft)` for unpublished ones. |
| **1. Session Setup** | `Scheduled Date & Time` | `datetime-local` | Local timezone converted to ISO UTC on save; clears conflict banner on change. |
| **1. Session Setup** | `Duration (minutes)` | Number (`15`–`300`) | Clears conflict banner on change. |
| **2. Assessment** | `Pre-Lab Quiz Gate Score Threshold (%)` | Number (`0`–`100`) | Helper text: *"Informational only — reported on check-gate, never blocks joining."* |
| **3. Monitoring** | `Lockdown Fullscreen Mode` | Checkbox | Mirrors `lockdown_enabled` & `proctor_policy.lockdown_fullscreen`. |
| **3. Monitoring** | `Block Copy / Paste` | Checkbox | `proctor_policy.block_copy_paste`. |
| **3. Monitoring** | `Block Tab Switch` | Checkbox | `proctor_policy.block_tab_switch`. |
| **3. Monitoring** | `Plagiarism Scan` | Checkbox | `proctor_policy.plagiarism_scan`. |
| **3. Monitoring** | `AI Focus Score & ML Behavioral Monitoring` | Checkbox | Mirrors `focus_ml_enabled` & `proctor_policy.focus_ml`. |
| **3. Monitoring** | `Webcam Required` | Checkbox | `proctor_policy.webcam_required`. |
| **4. Attendance** | `Late Join Grace Window (minutes)` | Number (`0`–`60`) | Students joining after this window are marked `Late`. |
| **4. Attendance** | `Allow Asynchronous Catch-Up Session Access` | Checkbox | Reveals **Catch-Up Deadline** (`datetime-local`) when checked. |
| **Footer & Conflict** | **Cancel**, **Save Configuration**, and on HTTP `409` overlap: **Save Anyway** | Buttons | **Save Anyway** re-submits with `force_overlap: true`. |

### 1.3 Step-by-Step "How to Use" Workflows
1. **Find and filter a session**
   1. Open **Sessions** from the left sidebar (`/instructor/sessions`).
   2. Click one of the 6 filter tabs (`All Sessions`, `Live`, `Upcoming`, `Completed`, `Cancelled`, `Attention`) to narrow the list.
   3. Optionally type in **Search sessions, experiments or classes...** or select values from **Class / Section**, **Experiment**, **Status**, and **Sort by:**.
   4. Click **Clear** to reset all filters at once.
2. **Browse the weekly timetable (Calendar View)**
   1. Click **Calendar View** on the right side of the filter toolbar.
   2. Use **‹**, **›**, and **Today** to move between Monday–Sunday weeks.
   3. Click any **session card** to open the Overview Drawer, or click any amber **Timed Exam** card to jump straight to `/instructor/exams/{id}/edit?tab=live`.
3. **Start a scheduled session early**
   1. Locate the session under **Upcoming Sessions**.
   2. Click **Start Early** (on the card). The toast confirms: `Session started — students can now join.`
   3. The session moves to **Live Sessions**; click **Open Conductor** to enter `/instructor/sessions/{id}/live`.
4. **Edit a scheduled session (and resolve overlaps)**
   1. Click **Edit** on an upcoming session card (or open its Drawer → **Edit Full Session Configuration**).
   2. Move through tabs **1. Session Setup**, **2. Assessment**, **3. Monitoring**, and **4. Attendance** as needed.
   3. Click **Save Configuration**.
   4. If the server returns a `409` schedule clash, read the amber conflict banner, adjust date/time/duration, or click **Save Anyway** to override.
5. **Cancel or permanently delete a session**
   1. Click the session card to open the **Overview Drawer**.
   2. Click **Cancel Session** (notifies enrolled students) or **Delete** / **Delete Cancelled Session** (permanent).
   3. Confirm in the dialog box (`Cancel Session` or `Delete Permanently`).
6. **End a live session from the hub**
   1. Under **Live Sessions**, click **End Session**. The session ends immediately and grades are finalized automatically.

---

## Page 2: Schedule a Session Wizard (`/instructor/sessions/schedule`)

### 2.1 Route, Sidebar Path & Access
| Attribute | Value |
| :--- | :--- |
| **Route** | `/instructor/sessions/schedule` |
| **Sidebar Path** | Instructor Portal → **Sessions** → **Schedule Session** button |
| **Access / Role** | Authenticated **Instructor** (`InstructorShell`, `activePage="Sessions"`, `title="Schedule a Session"`). |
| **Layout** | Full-page 4-step wizard (`Class & Lab` → `Schedule` → `Access & Policies` → `Review`). Completed step pills are clickable to jump backward. |

### 2.2 Complete UI & Options Reference Table

#### Step 1 — Class & Lab
| Control | Exact Label | Behavior & Validation |
| :--- | :--- | :--- |
| **Class Cards** | `1 · Pick the class` | Displays each assigned `section_subject` with `subject_name`, `subject_code · Section <name>`, and `<N> students` pill. Selecting a class clears any previously selected experiment. |
| **Experiment Cards** | `2 · Pick the experiment` | Appears after choosing a class; filtered to experiments matching the class's `subject_id`. Shows `Exp #<number>`, difficulty badge (`Easy` green / `Medium` amber / `Hard` red), `title`, and `draft — not visible to students` warning if unpublished. **Continue** is disabled until both class and experiment are selected. |

#### Step 2 — Schedule
| Control | Exact Label / Options | Default | Validation / Notes |
| :--- | :--- | :--- | :--- |
| **Date** | `Date` (`type="date"`) | Today (`YYYY-MM-DD`) | `min` set to today; combined date+time must not be in the past (`> Date.now() - 60,000 ms`). |
| **Start time** | `Start time` (`type="time"`) | Next full hour (`+1h`, `:00`) | Local time converted to ISO UTC on submit. |
| **Duration chips** | `1h` (60m), `1.5h` (90m), `2h` (120m), `2.5h` (150m), `3h` (180m) | From instructor defaults (fallback `90m` / `120m`) | Click any chip to set `duration_minutes`. |
| **Session title** | `Session title (optional)` | Empty (auto-generated) | Placeholder: `Auto: experiment name + section`. |
| **Live Preview Card** | `SESSION PREVIEW` | Always visible (right column) | Dark card updating live with experiment title, subject/section, `Starts`, `Duration`, `Students`, and `Late join`. |

#### Step 3 — Access & Policies
| Group | Field / Toggle Label | Type / Range | Default | Exact Behavior |
| :--- | :--- | :--- | :--- | :--- |
| **Entry rules** | `Quiz gate threshold` | Range slider `0%`–`100%` (step `5`) | `70%` (or instructor default) | Informational only — reported on check-gate, never blocks joining. |
| **Entry rules** | `Late join window` | Range slider `0m`–`60m` (step `5`) | `10m` (or instructor default) | Minutes after start during which students may join. |
| **Entry rules** | `Catch-up window` | Checkbox + number (`1`–`14` days) | Enabled, `3 days after` | Sets `catchup_deadline = scheduled_at + catchupDays`. |
| **Proctoring header** | `Use experiment defaults (D12)` | Checkbox | Checked (when experiment selected) | Re-applies `selectedExp.proctor_defaults` when ticked; automatically unticks if you flip any toggle below. |
| **Proctoring toggle** | `Lockdown fullscreen` | Toggle card | Inherited | Students must stay in fullscreen. |
| **Proctoring toggle** | `Block copy/paste` | Toggle card | Inherited | Clipboard events are blocked + logged. |
| **Proctoring toggle** | `Block tab switch` | Toggle card | Inherited | Tab switches raise proctor alerts. |
| **Proctoring toggle** | `Plagiarism scan` | Toggle card | Inherited | Post-session pairwise similarity scan. |
| **Proctoring toggle** | `Focus ML monitoring` | Toggle card | Inherited | Attention scoring via behavioral signals. |
| **Proctoring toggle** | `Webcam required` | Toggle card | Inherited | Students must grant camera access. |

#### Step 4 — Review & Launch
| Section | Items Displayed |
| :--- | :--- |
| **Review everything** | 9 summary rows: `Class`, `Experiment` (flags `(draft)`), `Starts`, `Duration`, `Quiz gate`, `Late join`, `Catch-up`, `Proctoring`, `Focus ML`. |
| **Pre-flight checklist** | 4 live checks with green check / amber alert / slate question icons:<br>1. `Experiment attached`<br>2. `Checkpoints defined (N)`<br>3. `Students enrolled (N)`<br>4. `Execution engine ready` / `Execution engine unavailable` / `Execution engine status unknown (unverified)` (non-blocking check via `executionService.getCapabilityStatus()`). |
| **Schedule clashes** | Runs `sessionService.checkConflict()` automatically on entering Step 4. Lists any overlapping sessions with `reason`, `title`, time, and duration — or shows `No clashes — this slot is free.` |
| **Primary Submit CTA** | **Schedule Session** (or **Schedule Anyway** when clashes exist, sending `force_overlap: true`). Note below button: *"A LiveKit video room is created automatically when the session starts."* |

#### Navigation Bar (All Steps)
- **Cancel** (Step 1 → `/instructor/sessions`) / **← Back** (Steps 2–4)
- **Continue →** (Steps 1–3; disabled if current step validation fails)

### 2.3 Step-by-Step "How to Use" Workflows
1. **Schedule a new lab session**
   1. From `/instructor/sessions`, click **Schedule Session**.
   2. On **Step 1 (Class & Lab)**, click your class card, then click the experiment card for that subject. Click **Continue →**.
   3. On **Step 2 (Schedule)**, pick **Date** and **Start time**, tap a **Duration** chip (`1h`–`3h`), optionally type a custom **Session title**, verify the **SESSION PREVIEW** card, and click **Continue →**.
   4. On **Step 3 (Access & Policies)**, adjust **Quiz gate threshold**, **Late join window**, and **Catch-up window**. Keep **Use experiment defaults (D12)** checked or toggle any of the 6 proctoring cards to customize for this session only. Click **Continue →**.
   5. On **Step 4 (Review)**, confirm all 9 summary rows, verify the 4 **Pre-flight checklist** items, and inspect **Schedule clashes**.
   6. Click **Schedule Session** (or **Schedule Anyway** to intentionally double-book). You are redirected back to `/instructor/sessions`.

---

## Page 3: Live Lab Conductor Console (`/instructor/sessions/[sessionId]/live`)

### 3.1 Route, Sidebar Path & Access
| Attribute | Value |
| :--- | :--- |
| **Route** | `/instructor/sessions/[sessionId]/live` |
| **Sidebar Path** | Instructor Portal → **Live Conductor** (redirects here if active) **or** `/instructor/sessions` → **Open Conductor** |
| **Access / Role** | Authenticated **Instructor** assigned to the session (`InstructorShell`, `activePage="Live Conductor"`, `noScroll`). |
| **Real-Time Sync** | WebSocket (`useSocket`) for live screenshots, mode changes, checkpoints, chat, proctor policy/alerts, focus updates, join/leave events **plus** a `20 s` polling fallback (`loadState()`) while `status === 'active'`. |
| **Video Persistence** | Video token is minted once when the session becomes active. The **Video** tab stays mounted (`display: none` when inactive) so switching tabs **never** disconnects LiveKit. |

### 3.2 Complete UI & Options Reference Table

#### 2-Tier Header, Mode Switcher & Rules Strip
| Control / Element | Exact Labels / Values | Behavior |
| :--- | :--- | :--- |
| **Back Button** | **← Sessions** | Navigates to `/instructor/sessions`. |
| **Session Title** | Experiment title (fallback: session title or `Live Lab`) | Truncated gracefully on narrow screens. |
| **Live Timer Pill** | Green dot + `Live` + `hh:mm:ss` | Ticks every `1 s` from `session.started_at`. Hidden when session is not active (replaced by status pill, e.g., `Ended`). |
| **End Button** | Red **End** (`Square` icon) | Opens **End this session?** confirmation modal. Confirming calls `setMode('ended')` and `finalizeGrades(sessionId)`, then redirects to `/instructor/sessions`. |
| **Segmented Mode Switcher** (5 modes) | `Briefing`, `Working`, `Quiz Active`, `Paused`, `Debrief` | Calls `experienceService.setMode(sessionId, mode)` and broadcasts immediately to all student clients via Socket.IO. |
| **Rules Strip** | `Rules: {label}` · `Code: {Open/Locked/...}` · `Quiz: {Open/Locked/...}` · `Submit: Allowed \| Locked` · `Proctor: Off \| Full \| Custom (N active)` | Updates live with the active mode; background turns amber in `Paused`, soft violet in `Quiz Active`, slate otherwise. |
| **Primary Navigation Tabs** (4) | `SPARK Grid`, `Present & Teach`, `Video`, `Control & Comms` | Switches the main workspace pane below the fixed header. |

#### Tab 1: SPARK Grid
| Element | Exact Labels / Options | Behavior |
| :--- | :--- | :--- |
| **KPI Cards (4)** | `Students` (`N` / `{connected} active`), `Low Focus` (count `< 60` or `—` with `Monitoring off`), `Attempts` (sum of code executions), `Status` (`Active` / `{N} sending frames` or `Capture off`) | Only displayed on the **SPARK Grid** tab. |
| **Search Input** | Placeholder: `Search student or roll no.` | Case-insensitive filter on `full_name` or `roll_number`. |
| **Sort Dropdown** | `priority` → `Sort by Priority` *(default)*<br>`focus` → `Sort by Focus`<br>`name` → `Sort by Name`<br>`checkpoints` → `Sort by Checkpoints` | `priority_score` = `(checkpoints behind × 3) + (focus < 40 ? 2 : 0) + proctor_events`. |
| **Desktop Table Columns (8)** | `#` · `Student` (initials avatar + name) · `Roll No.` · `Focus` · `Checkpoints` · `Proctor` · `Status` · `Actions` | Clicking anywhere on a row opens `StudentScreenViewer` for that student. |
| **Badge Rules** | • **Focus**: `off` (slate) if Focus ML is disabled; `—` if null; red `< 50%`; green `≥ 50%`.<br>• **Checkpoints**: `verified/total` (green if all done, amber otherwise).<br>• **Proctor**: event count (amber if `> 0`, slate `0`).<br>• **Status**: `Idle` (`focus_score === null`), `Low Focus` (amber, `< 50`), `Active` (green, `≥ 50`). | Note: KPI card `Low Focus` counts `< 60`, while row badge marks `< 50`. |
| **Row Action Buttons (3)** | **Code** (opens inline **Live Code Inspector** modal), **Screen** (opens `StudentScreenViewer` modal), **Dossier** (navigates to `/instructor/sessions/{sessionId}/student/{studentId}`). | On mobile cards: **Watch Screen** and **Dossier 360° →**. |

#### Tab 2: Present & Teach
| Area / Control | Exact Labels / Options | Limits & Behavior |
| :--- | :--- | :--- |
| **Top Bar — Breadcrumb** | `Experiment > {Active Module Title}` | Shows currently selected module. |
| **Top Bar — Pager** | `Page X of Y`, **‹** (`Previous module`), **›** (`Next module`), numbered page pills (`1`, `2`, …) | Steps through modules sequentially or jumps to the first module of any page. |
| **Top Bar — Page Release Toggle** | **Release** (rocket) / **Live** (green check) | Calls `releasePage(expId, pageId, { is_live })`; when releasing, also calls `launchPage(sessionId, pageId)`. |
| **Top Bar — Inline Screen Share** | **Share Screen** → switches to `Sharing` / `Paused` pill + **Pause**/**Resume** + **Stop** | Uses LiveKit `ShareBridge` when connected; falls back to browser `getDisplayMedia` local preview if room is disconnected. |
| **Top Bar — Fullscreen** | **Fullscreen** | Opens an in-app fullscreen modal rendering `CellPreview` for the active module. |
| **Left Sidebar (Modules)** | Resizable `160–480 px` (default `280 px`), minimizable to a narrow `P1`, `P2`, … rail | Lists pages with per-page **Release** / **Live** button (or `Draft` badge if unsaved). Each `quiz` module shows a **Launch Quiz** / **Live Quiz** button. |
| **Timed Exams Block** | `Timed Exams — Launch Live in Session` | Appears when `state.subject_exams` is non-empty. Shows `duration_minutes`, question count, `Grace {N}s`, **Launch Live** / **Live Active** button, and **Monitor** link (`/instructor/exams/{id}/edit?tab=live`). |
| **Main Content Preview** | `CellPreview` | Renders the selected module's content blocks cleanly. |
| **Live Code Scratchpad** | Language dropdown (`languages` catalog, default `python`), **Run**, code `<textarea>`, `stdin (optional)` input, output `<pre>` | Runs code live in the backend sandbox via `executionService.runPlayground`. Displays `stdout` / `stderr` / `compile_output` plus `>>> {status} · {time_ms}ms`. |

#### Tab 3: Video
| Area / Control | Exact Labels / Options | Limits & Behavior |
| :--- | :--- | :--- |
| **Left Stage** | `ConductorConference` (inside `<LiveKitRoom>`) + `StudentScreenViewer` portal | See dedicated component references below. Shows placeholder message if `NEXT_PUBLIC_LIVEKIT_URL` is unset, session is inactive, room disconnected (**Rejoin video** button), or token error. |
| **Right Sidebar Resize / Rail** | Resizable `260–560 px` (default `340 px`); **Collapse Panel** minimizes to 4-icon sticky rail (`Chat`, `People`, `Screens`, `Student Controls`) | Independently collapsible card headers (`Minimize Chat`, `Minimize Student Controls`). |
| **Right Tab: Chat** | Segmented toggle: **Group (Everyone)** \| **Direct (Student)**; contacts list with online dot & last message preview; private 1:1 thread header with `←` back & `×` close; last `40` messages; input bar (`Enter` sends) | Switching to `Direct (Student)` lets you tap any student or select from the roster. |
| **Right Tab: People** | Roster list showing avatar, name, roll number, `Active` / `Waiting` badge, and **Message** button | Clicking **Message** switches straight to that student's private **Chat** thread and focuses the input. |
| **Right Tab: Screens** | Grid of rolling ~30s screenshot thumbnails with student name & relative timestamp (`Ns ago` / `Nm ago`) | Clicking a thumbnail navigates to that student's full dossier (`/instructor/sessions/{sessionId}/student/{studentId}`). |
| **Student Controls Card** | Student selector dropdown (`— Select a student —`), `View live screen` / `Watching live screen` toggle, **Media Controls** (`Mute Mic`, `Unmute Mic`, `Disable Cam`, `Enable Cam`), 5 action buttons (`Message`, `Inspect Code`, `Focus Nudge`, `Full Dossier`, `Force Submit`), and red **Remove Student** button | Media Controls call `sessionService.videoControl` and fall back to a polite direct-chat request if the server rejects. **Remove Student** opens the confirmation modal, force-submits their code first, and **only if force-submit succeeds** removes them from the LiveKit room. |

#### Tab 4: Control & Comms
| Panel / Control | Exact Labels / Details | Effect / Severity |
| :--- | :--- | :--- |
| **Proctoring Policy Banner** | `Screen capture active under session policy` or `Screen sharing & background capture are off` | Reflects live `screen_share_required`, `lockdown_fullscreen`, or `session.lockdown_enabled`. |
| **6 Live Proctoring Switches** | 1. `Lockdown fullscreen` (`MEDIUM`)<br>2. `Block copy/paste` (`MEDIUM`)<br>3. `Block tab switch` (`MEDIUM`)<br>4. `Plagiarism scan` (`HIGH`)<br>5. `Focus ML monitoring`<br>6. `Webcam required` | Applies immediately to every student via `experienceService.setProctor`. When `Focus ML monitoring` is off, an amber warning explains no attention scores are collected. |
| **Class-Wide Actions** | **Force Submit All** (confirm modal) · **Run Plagiarism Scan** (displays pill: `N suspicious pair(s) · HH:MM` or `0 suspicious pairs · HH:MM`) | Calls `forceSubmit(sessionId)` (no studentId) and `analyticsService.checkPlagiarism(sessionId)`. |
| **Chat & Broadcast** | Target dropdown (`Everyone` or any student), message input (`Enter` sends), send icon button, last `40` messages (broadcasts in soft green, DMs in soft violet with `→ DM`). | Uses `broadcast` for `Everyone` or `sendChat` for a specific student. |
| **Proctor Feed** | Newest first, displays up to `25` most recent events with severity badge (`HIGH`, `MEDIUM`, `LOW`), student name, event label, and timestamp. | Integrity deductions: **`high −6.0`**, **`medium −2.5`**, **`low −1.0`**. |

#### Inline Modals on the Conductor Page
- **Confirmation Modal (`end` | `remove` | `force`)**: Replaces `window.confirm()` so kiosk/embedded browsers never silently block actions.
- **Live Code Inspector Modal**: Displays student name, `Last saved` time, `X/Y tests passed`, `Score Z%`, **Refresh**, **Close**, multi-file tabs (when `>1` file), and line-numbered dark code viewer.
- **Fullscreen Module Preview Modal**: Displays active module `CellPreview` over a dark backdrop with **Close**.

> **Note on Live Polls:** There is no standalone Live Polls widget in the Conductor UI. To run quick live checks during class, use **Present & Teach → Launch Quiz** on any quiz module inside the experiment.

### 3.3 Step-by-Step "How to Use" Workflows
1. **Run a live session from Briefing to Debrief**
   1. Start in **Briefing** mode while sharing your screen via **Present & Teach → Share Screen**.
   2. Click **Release** on Page 1 so students see the instructions, then click **Working** in the top mode switcher to unlock coding.
   3. When ready for an assessment check, click **Launch Quiz** next to a quiz module (or **Launch Live** on a Timed Exam), and switch the mode switcher to **Quiz Active**.
   4. Switch to **Paused** if you need to halt typing to explain a common bug, then return to **Working**.
   5. At the end of class, switch to **Debrief** to review results, then click the red **End** button and confirm **End session** to finalize attendance and grades.
2. **Inspect and intervene with a flagged student**
   1. Open **SPARK Grid** (sorted by **Sort by Priority** so behind/low-focus/flagged students float to the top).
   2. Click **Code** to check their latest saved snapshot in the **Live Code Inspector** (click **Refresh** to re-pull).
   3. Click the row (or **Screen**) to open **StudentScreenViewer** in real time.
   4. Click **Dossier** to open their full 360° page (`/instructor/sessions/{sessionId}/student/{studentId}`), or switch to **Video → Student Controls**, select them, and click **Focus Nudge**, **Mute Mic**, **Message**, or **Force Submit**.
3. **Remove a disruptive student safely**
   1. In **Video → Student Controls**, select the student and click the red **Remove Student** button.
   2. Confirm **Remove student** in the dialog. NexLab force-submits their code first, then removes them from the LiveKit room (if force-submit fails, removal is aborted and you see a toast).
4. **Broadcast or send a private message**
   1. Use **Control & Comms → Chat & Broadcast** (select `Everyone` or one student, type message, press `Enter`).
   2. Or use **Video → Right Sidebar → Chat** with the **Group (Everyone)** / **Direct (Student)** toggle.

---

## Page 4: Individual Student Live Inspection (`/instructor/sessions/[sessionId]/student/[studentId]`)

### 4.1 Route, Sidebar Path & Access
| Attribute | Value |
| :--- | :--- |
| **Route** | `/instructor/sessions/[sessionId]/student/[studentId]` |
| **Sidebar Path** | Reached via **SPARK Grid → Dossier**, **StudentScreenViewer → Full dossier**, **Video → Screens thumbnail**, or **Student Controls → Full Dossier** |
| **Access / Role** | Authenticated **Instructor** (`InstructorShell`, `activePage="Live Conductor"`). |
| **Live Updates** | Connected to `useSocket` for real-time screenshot frames (rolling `MAX_FRAMES = 5`), 1:1 chat, focus updates, checkpoint updates, and proctor alerts. |

### 4.2 Complete UI & Options Reference Table

#### Identity Header & Action Buttons
| Element / Button | Exact Label | Behavior |
| :--- | :--- | :--- |
| **Back Button** | **← Back to Students** | Navigates back to `/instructor/sessions/{sessionId}/live`. |
| **Identity Info** | Initials avatar, full name, status badge (`Active` or attendance status), roll number, experiment title, `Joined {time} · {min} min elapsed` | Always visible at top. |
| **Message Student** | **Message Student** (+ unread/count badge) | Opens the floating 1:1 **Private Chat Popup** (`370 px` wide, `460 px` tall, anchored bottom-right). |
| **View Screen** | **View Screen** | Switches to the **Screen & Activity** tab and reveals the screen feed. |
| **Mute / Unmute Mic** | **Mute Mic** / **Unmute Mic** | Calls `sessionService.videoControl('mute', ...)`; falls back to a polite direct-chat request. |
| **Stop / Start Cam** | **Stop Cam** / **Start Cam** | Calls `sessionService.videoControl('camera', ...)`; falls back to a polite direct-chat request. |
| **Force Submit** | **Force Submit** | Opens `confirmDialog` (`danger: true`), then calls `experienceService.forceSubmit(sessionId, studentId)`. |

#### 6 KPI Stat Cards
| Card Label | Value & Sub-text |
| :--- | :--- |
| **Focus Score** | `{score}%` (or `—`); `Good focus` (`≥ 70`), `Moderate` (`50–69`), `Low focus` (`< 50`, red), or `No signal yet`. |
| **Checkpoints** | `{done} / {total}`; `All completed` or `In progress`. |
| **Code Executions** | Count; `Last: {relTime}` or `None yet`. |
| **Quiz Status** | `Submitted` / `In progress` / `Not started`; `Score: {score}%`. |
| **Assignment Status** | `Submitted` / `In progress` / `Not started`; `Score: {score}%`. |
| **Screen Sharing** | `Active` (`N snapshot(s)`) or `Waiting` (`No frames yet`). |

#### 4 Detail Tabs
| Tab | Sections & Interactive Controls |
| :--- | :--- |
| **Overview** | • **Session Progress**: Ordered checkpoint list with status icon, completion timestamp, and **Pass** (`manual_pass`) / **Fail** (`manual_fail`) override buttons.<br>• **Focus Timeline**: SVG sparkline plotted from 30s Focus ML samples with sample count and time span.<br>• **Proctoring Status**: 4 counters (`Tab Switches`, `Fullscreen Exits`, `Copy / Paste`, `Lockdown Violations`) + `Total flagged events`.<br>• **Session Info**: `Joined at`, `Time in lab`, `Experiment`, `Attendance`, `Final grade`. |
| **Submissions** | Table (`Type`, `Title`, `Status`, `Score`, `Tests`, `Submitted`, `Action`: **Inspect** / **Viewing**). Clicking **Inspect** opens the **Submission Inspection Detail View**:<br>• **Quiz**: Per-question breakdown showing `Correct`/`Incorrect`, student's selected option, correct option, and `Explanation`.<br>• **Code / Assignment**: Meta badges (`Language`, `Status`, `Test Cases`, `LOC`, `Quality`), multi-file tab switcher, **Copy Code**, code `<pre>`, and `Standard Output` / `Error / Compiler Output`. |
| **Screen & Activity** | Hidden by default until you click **Show screen (N)** (toggleable with **Hide screen**). Displays latest snapshot with **Fullscreen** lightbox overlay and a horizontal strip of up to 5 recent thumbnails with relative timestamps. |
| **Code** | **Latest Code Snapshot** showing `Saved {time} ({relTime}) · {save_type}` and each file in a dark code block with a **Copy** button. |

### 4.3 Step-by-Step "How to Use" Workflows
1. **Manually override a student checkpoint**
   1. Open the student's dossier → stay on **Overview**.
   2. Under **Session Progress**, locate the checkpoint row and click **Pass** or **Fail**. The status updates immediately and reloads the dossier.
2. **Audit a quiz or code submission**
   1. Click the **Submissions** tab.
   2. Click **Inspect** on any row.
   3. For quizzes, review each question's highlighted options and explanation. For code, switch between file tabs, click **Copy Code** if needed, and check `Standard Output` / `Error / Compiler Output`.
3. **View full-resolution screen snapshots**
   1. Click **Screen & Activity** (or header **View Screen**).
   2. Click **Show screen (N)**, then click the image (or **Fullscreen**) to open the lightbox. Click outside or **×** to close.
4. **Message the student privately without leaving their dossier**
   1. Click **Message Student** in the identity header.
   2. Type your message in the floating bottom-right chat window and press `Enter` (or click the send icon).

---

## Page 5: Live Lab Redirect (`/instructor/live-lab`)

| Attribute | Value |
| :--- | :--- |
| **Route** | `/instructor/live-lab` (supports `?session=<sessionId>`) |
| **Sidebar Path** | Instructor Portal → **Live Conductor** (legacy/bookmark route) |
| **Behavior** | 1. If `?session=<id>` is present, redirects immediately to `/instructor/sessions/<id>/live`.<br>2. Otherwise calls `sessionService.list()`, finds the first session with `status === 'active'` or `'live'`, and redirects to its Conductor.<br>3. If no active session exists (or the request fails), redirects to `/instructor/sessions?notice=no-active-live`. |

---

## Page 6: Catch-Up Redirect (`/instructor/catch-up`)

| Attribute | Value |
| :--- | :--- |
| **Route** | `/instructor/catch-up` |
| **Access / Behavior** | Legacy 12-line redirect route that immediately sends the instructor to `/instructor/sessions`. Catch-up lab rules and deadlines are configured directly inside `/instructor/sessions/schedule` (Step 3) and the Edit Session Modal (**4. Attendance** tab). |

---

## Shared Live Components: `ConductorConference` & `StudentScreenViewer`

### `ConductorConference.tsx` (Custom LiveKit Stage & Tile Grid)
Rendered inside `<LiveKitRoom>` on the Conductor's **Video** tab. Replaces LiveKit's stock full-screen grid so all Conductor sidebars and tabs remain accessible.

| Control / Feature | Options / Values | Exact Behavior |
| :--- | :--- | :--- |
| **Bottom Control Bar (8)** | **Mute/Unmute Mic**, **Stop/Start Camera**, **Share/Stop Screen**, **Record/Stop Recording**, **Raise/Lower Hand**, **Speaker view \| Grid view**, **Fullscreen/Exit fullscreen**, **Leave** | **Record** captures your local camera, mic, and shared screen into a downloadable `session-recording-HHMMSS.webm` file via browser `MediaRecorder`. **Raise hand** sets LiveKit participant attribute `hand_raised: '1'`. **Leave** disconnects from the video room (click **Rejoin video** in the placeholder to reconnect). |
| **Stage View (Speaker)** | Resizable `200–640 px` (default `340 px`) | Priority: (1) Selected student's live ScreenShare track → (2) live Camera (when `liveSpotlight` toggle is on) → (3) latest 30s screenshot → (4) your own ScreenShare (with camera Picture-in-Picture in bottom-right) → (5) your Camera. Badge shows `You (Instructor)` or `Viewing: {Student}` with **×** clear button. |
| **Students Strip** | Resizable `200–640 px` (default `280 px`), **Grid view \| List view**, search (`Search students…`), **‹** / **›** pagination (`PAGE_SIZE = 6` tiles/page) | Tiles display the ~30s screenshot by default (falling back to camera), muted/cam-off badges, and focus dot color: **Green** (`≥ 60` or no focus data), **Amber** (`30–59`), **Red** (`< 30`), **Grey** (offline). Clicking any tile selects that student in **Student Controls**. |
| **Grid View** | Equal tiles for instructor + all filtered students | Includes `Everyone (N)` count and search box. |

### `StudentScreenViewer.tsx` (Click-to-View Live Screen Modal)
Rendered via a React portal (`document.body`, `z-index: 95000`) so it remains visible even when the **Video** tab is hidden.

| Control / Behavior | Exact Detail |
| :--- | :--- |
| **3-Tier Video Fallback** | 1. Live LiveKit `ScreenShare` track (`Live screen — updating in real time`)<br>2. Newest 30s screenshot frame (`No live track · showing latest 30s frame`)<br>3. Live LiveKit `Camera` track → explicit empty state (`checking every 4 seconds`). |
| **Stall Detection** | Polls `<video>.currentTime` every `2 s`. If the feed freezes, shows amber banner: `FEED STALLED — screen share looks stopped` and falls back to the latest 30s frame. |
| **Track Re-check** | Automatically retries matching the student's LiveKit participant (`student-<id>` or `student-<8-char prefix>`) every `4 s`. |
| **Header Actions** | **Full dossier** (navigates to student dossier page) and **×** (`Close (Esc)` — supports `Escape` key or backdrop click). |
| **Footer** | Displays `Consent on record at join · N screenshots captured this session (auto, every 30s)`. |

---

## Live Class Playbook & Troubleshooting Table

| Stage / Issue | Symptom or Timing | Exact Fix / Recommended Action |
| :--- | :--- | :--- |
| **Pre-Class Check** | 5–10 min before lab | In `/instructor/sessions/schedule` Step 4, confirm `Execution engine ready`, checkpoints `> 0`, and zero schedule clashes. Open **Sessions** and click **Start Early** when ready. |
| **Video Not Connecting** | `Video server not configured` or spinning loader in **Video** tab | Verify `NEXT_PUBLIC_LIVEKIT_URL` is configured on the server; confirm session status is `active`; if you clicked **Leave**, click **Rejoin video**. |
| **Stalled Student Screen** | `FEED STALLED — screen share looks stopped` banner in `StudentScreenViewer` | The student closed or froze their browser share dialog. Send them a **Direct (Student)** message or **Focus Nudge** asking them to re-share; rely on the newest 30s screenshot frame in the meantime. |
| **No Focus Scores Showing** | `Low Focus` KPI shows `—` / `off` badges in **SPARK Grid** | Open **Control & Comms** and switch **Focus ML monitoring** **On**. Scores arrive every 30 seconds once enabled. |
| **Schedule Overlap (`409`)** | Conflict banner appears in Schedule Step 4 or Edit Modal | Adjust the date/time/duration to clear the overlap, or click **Schedule Anyway** / **Save Anyway** to override (`force_overlap: true`). |
| **Redirected to Sessions List** | Notice banner: `No active live lab session is currently running.` | Clicking **Live Conductor** (`/instructor/live-lab`) requires an active session. Click **Start Early** on an upcoming session first, then **Open Conductor**. |
| **Local Recording Fails** | Toast: `Nothing to record — enable your camera or mic first.` | `ConductorConference`'s **Record** button records your own published tracks locally as `.webm`. Enable your mic, camera, or screen share before clicking **Record**. |
| **Remove Student Aborted** | Toast: `Could not remove <Name> because force-submit failed.` | Safety guard: removal only proceeds after the student's code is force-submitted. Retry once the network stabilizes, or mute/disable their cam via **Media Controls** while troubleshooting. |
| **Post-Lab Grading** | Session ended via **End** button | Grades auto-finalize on end. Open `/instructor/sessions` → **Completed** tab → **Grade** (or the Overview Drawer → **Grade Submissions & Reports**) to review scores and plagiarism flags. |

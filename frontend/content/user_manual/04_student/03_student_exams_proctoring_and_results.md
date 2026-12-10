# Student Manual — Chapter 03: Exams, Proctoring, Offline Resilience & Results

**Audience:** Students taking timed MCQ, Coding, and Mixed assessments in NexLab  
**Portal Base Path:** `/student/exams`  
**Sidebar Path:** `Exams` (`StudentShell`, `activePage="Exams"`)  
**Source Files Audited in Full:**
- `/student/exams` (`frontend/app/student/exams/page.tsx` — 456 lines)
- `/student/exams/[examId]` (`frontend/app/student/exams/[examId]/page.tsx` — 230 lines)
- `/student/exams/[examId]/take` (`frontend/app/student/exams/[examId]/take/page.tsx` — 683 lines)
- `/student/exams/[examId]/result` (`frontend/app/student/exams/[examId]/result/page.tsx` — 284 lines)
- Offline Draft Buffer (`frontend/lib/exam-offline-queue.ts` — 85 lines)

---

## Table of Contents

1. [Exam Schedule & Listing (`/student/exams`)](#1-exam-schedule--listing-studentexams)
2. [Exam Detail & Pre-Exam Instructions (`/student/exams/[examId]`)](#2-exam-detail--pre-exam-instructions-studentexamsexamid)
3. [Taking an Exam (`/student/exams/[examId]/take`)](#3-taking-an-exam-studentexamsexamidtake)
4. [Offline Resilience & Local Draft Queue (`exam-offline-queue.ts`)](#4-offline-resilience--local-draft-queue-exam-offline-queuets)
5. [Exam Results & Answer Review (`/student/exams/[examId]/result`)](#5-exam-results--answer-review-studentexamsexamidresult)
6. [Complete Exam-Day Checklist & Proctoring Dos / Don'ts](#6-complete-exam-day-checklist--proctoring-dos--donts)
7. [Implementation Notes & Known Caveats](#7-implementation-notes--known-caveats)

---

## 1. Exam Schedule & Listing (`/student/exams`)

### 1.1 Route, Sidebar Path & Access

| Attribute | Value |
| :--- | :--- |
| **Route** | `/student/exams` |
| **Sidebar Path** | `Exams` |
| **Shell Title / Subtitle** | `My Exams` / `Track and take timed assessments across all your enrolled subjects` |
| **Access** | Authenticated Student account (`StudentShell`) |
| **Clock Synchronization** | All live countdown badges use **`useServerCountdown(target, serverNow)`** anchored to `server_now` returned by `examService.listMyExams()`, eliminating client-clock skew. |
| **Date Formatting** | Rendered in `en-IN` locale (`day: 'numeric', month: 'short', year: 'numeric', hour: 'numeric', minute: '2-digit', hour12: true`). |

### 1.2 Complete UI & Options Reference Table

#### Error & Loading States

| State | Exact Text Displayed | Behavior |
| :--- | :--- | :--- |
| **Loading** | `Loading your exams…` | Spinner displayed while `examService.listMyExams()` runs. |
| **Load Error** | `Could not load your exams.` | Red alert banner (`role="alert"`) shown if the request fails. |

#### Status Tabs (4 Tabs with Live Item Counts)

| Tab ID | Exact Tab Label | Inclusion Rule | Default Fallback Behavior |
| :--- | :--- | :--- | :--- |
| `open` | `Open Now {count}` | `window_state === 'open' && (attempts_remaining > 0 \|\| has_in_progress)` | Default initial tab. |
| `upcoming` | `Upcoming {count}` | `window_state === 'upcoming'` | Auto-selected on first load if `Open Now` has `0` exams. |
| `closed` | `Past & Closed {count}` | `window_state === 'closed'` | Auto-selected if `Open Now`, `Upcoming`, and `My Results` are all empty. |
| `results` | `My Results {count}` | `best_score != null \|\| latest_status === 'submitted' \|\| latest_status === 'expired' \|\| latest_status === 'grading_pending'` | Auto-selected if `Open Now` and `Upcoming` are empty but results exist. |

#### Search, Filter & Sort Toolbar

| Control | Exact Label / `aria-label` / Placeholder | All Options (Exact Label & Value) | Default | Behavior |
| :--- | :--- | :--- | :--- | :--- |
| **Search Box** | `aria-label="Search exams"` · Placeholder: `Search by title, subject or code…` | Free text input + clear **`X`** button (`aria-label="Clear search"`, visible only when non-empty) | `""` | Case-insensitive match against `title`, `description`, `subject_name`, and `subject_code`. |
| **Subject Filter** | `aria-label="Filter by subject"` | `all` → `All Subjects ({uniqueSubjects.length})` · Dynamic: `{code} · {name}` (or `{name}` if no code), sorted alphabetically by subject name | `all` | Filters visible cards to a single enrolled subject. |
| **Exam Type Filter** | `aria-label="Filter by exam type"` | `all` → `All Types`<br>`mcq` → `MCQ Only`<br>`coding` → `Coding Only`<br>`mixed` → `Mixed Assessment` | `all` | Filters by `exam_type` (defaults missing type to `'mcq'`). |
| **Sort Dropdown** | `aria-label="Sort exams"` | `due_asc` → `Due Soonest`<br>`due_desc` → `Due Latest`<br>`recent` → `Recently Released`<br>`duration` → `Shortest Duration`<br>`score_desc` → `Highest Score` *(rendered **only** when `tab === 'results'`)* | `due_asc` | Sorts exams in the active tab. Missing `due_at` sorts last on `due_asc` (`Infinity`) and first on `due_desc` (`-Infinity`). |
| **Count Readout** | `Showing {visible.length} of {buckets[tab].length}` | Read-only counter | — | Updates dynamically as filters change. |
| **Reset Button** | `Reset Filters` | Shown only when search, subject, or type filter is active | Hidden | Clears `searchQuery`, `selectedSubject`, and `selectedType` back to defaults (`sortBy` is unchanged). |

#### Empty States (Inside Tab Area)

| Condition | Heading Text | Subtext / Action |
| :--- | :--- | :--- |
| Active search/filter returns 0 | `No exams match your search or filter criteria` | Link button: **`Clear all filters`** |
| `Open Now` empty | `No open exams right now` | `Check back later or switch to another tab to view upcoming or past exams.` |
| `Upcoming` empty | `No upcoming exams scheduled` | `Check back later or switch to another tab to view upcoming or past exams.` |
| `Past & Closed` empty | `No past exams found` | `Check back later or switch to another tab to view upcoming or past exams.` |
| `My Results` empty | `No exam results yet` | `Complete and submit an exam to see your score card and solutions review here.` |

#### Exam Card Elements, Badges & Dynamic CTAs

| Card Element | Exact Labels / Values | Display Logic |
| :--- | :--- | :--- |
| **Subject Pill** | `{subject_code} · {subject_name}` (or `{subject_name}`) | Tinted with `subject_color` (fallback `#6d28d9`). |
| **State Badge** | `Completed` (slate) · `Open` (green) · `Upcoming` (blue) · `Closed` (slate) | Shows `Completed` when `attempts_remaining === 0 && !has_in_progress`. |
| **Type Badge** | `MCQ` · `Coding` · `Mixed` | Driven by `TYPE_META[exam_type]` (fallback `MCQ`). |
| **Metadata Items** | `{duration_minutes} min` · `{question_count} Question` / `Questions` · `Pass: {pass_threshold}%` | Key assessment constraints. |
| **Live Countdown Chip** | `Opens in {label}` (when `upcoming`) · `Closes in {label}` (when `open` with `due_at` and not completed) · `{prefix} elapsed` (when expired) | Blue normally, **amber** when `cd.warn` is true, slate when expired. |
| **Outcome Badges** | `Passed ({round(best_score)}%)` (green) · `Below Pass ({round(best_score)}%)` (amber) · `Missed / Unattempted` (slate) · `Attempt In Progress` (amber) · `{attempts_used}/{max_attempts} attempts used` (slate) | Displays best attempt outcome and attempt usage. |
| **Footer Info** | `Submitted {dateTime}` (if submitted) · `Always open · Self-paced` (if both `available_from` & `due_at` are null) · `Window: {from} → {due}` (or `Opens {from}` / `Due {due}`) · `Best score: {round(best_score)}%` | Green if passed, amber if below pass threshold. |
| **CTA Button** *(exact priority order)* | 1. **`Resume Attempt`** (primary) → `/student/exams/{id}/take`<br>2. **`Review Result`** (secondary, on `My Results` tab with score/status) → `/student/exams/{id}/result`<br>3. **`View Result / Retake`** (primary, when open, attempts left, and `best_score != null`) → `/student/exams/{id}`<br>4. **`View & Start`** (primary, when open, attempts left, no score yet) → `/student/exams/{id}`<br>5. **`Review Result`** (secondary, submitted/expired/grading_pending) → `/student/exams/{id}/result`<br>6. **`View Details`** (secondary, fallback) → `/student/exams/{id}` | All card CTAs route cleanly to the matching step in the exam lifecycle. |

### 1.3 Detailed Step-by-Step "How to Use" Workflows

#### Finding & Filtering Your Exam
1. Open **`Exams`** in the left sidebar (`/student/exams`).
2. Note which tab opened automatically: if no exams are currently open, NexLab automatically switches to **`Upcoming`**, **`My Results`**, or **`Past & Closed`**.
3. Use **`Search by title, subject or code…`** to find an exam quickly (click the **`X`** icon to clear).
4. Narrow by subject using **`All Subjects (N)`** and by format using **`All Types`** (`MCQ Only`, `Coding Only`, `Mixed Assessment`).
5. Change ordering with **`Sort exams`** (`Due Soonest`, `Due Latest`, `Recently Released`, `Shortest Duration`, or `Highest Score` on the `My Results` tab).
6. Click **`Reset Filters`** (top right of toolbar) or **`Clear all filters`** (empty state) to reset search, subject, and type filters.

#### Resuming or Starting from a Card
1. If the card shows an amber **`Attempt In Progress`** badge, click **`Resume Attempt`** to jump straight back into `/student/exams/[examId]/take`.
2. If the card is open and ready to start, click **`View & Start`** (or **`View Result / Retake`** if you have a previous score and remaining attempts) to inspect instructions first at `/student/exams/[examId]`.
3. To inspect a graded or pending submission, switch to **`My Results`** and click **`Review Result`**.

### 1.4 Exam-Day Checklist & Troubleshooting Table (`/student/exams`)

| Issue | Likely Cause | Resolution |
| :--- | :--- | :--- |
| `Could not load your exams.` | Network error or expired session. | Refresh the page; if persistent, sign out and back in. |
| Exam is missing from `Open Now` | Exam hasn't opened yet, deadline passed, or all attempts are used. | Check **`Upcoming`**, **`Past & Closed`**, or **`My Results`**. |
| `Highest Score` option missing from Sort dropdown | `Highest Score` only appears when the **`My Results`** tab is active. | Click **`My Results`** first, then open the Sort dropdown. |
| Card shows `Missed / Unattempted` | Exam window is `closed` and `attempts_used === 0`. | Contact your instructor if you have an approved exception/re-open request. |

---

## 2. Exam Detail & Pre-Exam Instructions (`/student/exams/[examId]`)

### 2.1 Route, Sidebar Path & Access

| Attribute | Value |
| :--- | :--- |
| **Route** | `/student/exams/[examId]` |
| **Sidebar Path** | `Exams` → click **`View & Start`**, **`View Result / Retake`**, or **`View Details`** on any exam card |
| **Shell Title / Subtitle** | `{exam.title}` / `Read the instructions carefully before you start` |
| **Access** | Authenticated Student account enrolled in the exam's subject/section |

### 2.2 Complete UI & Options Reference Table

#### Top Navigation & Error Banner

| Control | Exact Label | Condition / Behavior |
| :--- | :--- | :--- |
| **Back Button** | `All Exams` | Navigates to `/student/exams`. |
| **Result Shortcut** | `View My Result` | Shown only when `latest_attempt.status` is `'submitted'`, `'expired'`, or `'grading_pending'`. Navigates to `/student/exams/[examId]/result`. |
| **Error Banner** | `{error}` or `Could not load this exam.` | Displayed (`role="alert"`) if loading fails. |

#### Locked-Exam Banner (`data-testid="locked-exam-banner"`, shown when `isLocked && !inProgress`)

| `lockReason` Value | Exact Banner Title | Default Body (if backend sends no `lock_message`) | Visual Tone |
| :--- | :--- | :--- | :--- |
| `upcoming` | `Exam Locked — Scheduled for Later` | Uses server `lock_message` | Blue (`lockedBannerUpcoming`) |
| `closed` | `Exam Locked — Submission Window Closed` | Uses server `lock_message` | Slate (`lockedBannerClosed`) |
| `unpublished` | `Exam Locked — Unpublished by Instructor` | `This exam is currently locked by the instructor and is not open for students.` | Amber (`lockedBannerWarn`) |
| `code_runner_unavailable` | `Exam Locked — Code Runner Unavailable` | `Code execution is temporarily unavailable for this coding exam. Please try again shortly.` | Amber (`lockedBannerWarn`) |
| `max_attempts` / `no_attempts` | `Exam Locked — Maximum Attempts Reached` | Uses server `lock_message` | Amber (`lockedBannerWarn`) |
| *(any other reason)* | `Exam Locked` | `This exam is currently locked and cannot be started.` | Amber (`lockedBannerWarn`) |

#### Additional Code Runner Alert

| Condition | Exact Banner Text | Behavior |
| :--- | :--- | :--- |
| `exam.exam_type !== 'mcq' && !codeExecutionAvailable` | `Coding execution is unavailable on this server, so this coding assessment cannot be started or resumed here.` | Disables both `Start Exam` and `Resume Attempt` buttons (`Code Runner Unavailable`). |

#### Exam Facts Panel & Primary Action Button

| Element | Exact Label / Format | Notes |
| :--- | :--- | :--- |
| **Window State Badge** | `Open` (green) · `Upcoming` (blue) · `Closed` (slate) | Capitalized `window_state`. |
| **Fact Card 1** | `Duration` → `{duration_minutes} min` | Fixed attempt timer. |
| **Fact Card 2** | `Questions` → `{question_count}` | Total questions in exam. |
| **Fact Card 3** | `Pass Mark` → `{pass_threshold}%` | Minimum score to pass. |
| **Fact Card 4** | `Attempts Left` → `{attemptsRemaining} / {max_attempts}` | Remaining vs. allowed attempts. |
| **Schedule Metadata** | `Available from: {dateTime or 'No limit'}` · `Submission deadline: {dateTime or 'No limit'}` | Plus note when enabled: `Question order is shuffled per attempt.` |
| **Countdown Pill** | `Opens in {label}` (upcoming) · `Closes in {label}` (open) | Turns amber when `cd.warn` is true. Hidden when expired. |
| **Primary CTA Button** | • **`Resume Attempt`** (if `inProgress && !codeRunnerBlocked`) → `/student/exams/[examId]/take`<br>• **`Start Exam`** (if `!inProgress && !codeRunnerBlocked && canStart`) → `/student/exams/[examId]/take`<br>• **Disabled button labels:** `Code Runner Unavailable` · `Not Started Yet` · `Deadline Passed` · `No Attempts Left` · `Unavailable` | Prevents invalid starts before entering the exam room. |
| **Grace Period Warning** *(shown when `canStart && !inProgress`)* | `The {duration_minutes}-minute timer starts the moment you begin and cannot be paused (includes a {graceSeconds}-second submission grace window).` | Defaults `graceSeconds` to **`15` seconds** if not provided by backend. |

### 2.3 Detailed Step-by-Step "How to Use" Workflows

#### Completing Your Pre-Exam Check
1. Open the exam detail page (`/student/exams/[examId]`).
2. Verify there is **no** `Exam Locked` banner or `Coding execution is unavailable` alert.
3. Check the 4 fact cards: **`Duration`**, **`Questions`**, **`Pass Mark`**, and **`Attempts Left`**.
4. Confirm **`Available from`** and **`Submission deadline`** match your expected exam window (watch the live countdown pill).
5. Note whether **`Question order is shuffled per attempt.`** is shown.
6. Read the amber grace-period warning confirming your exact **`graceSeconds`** (default `15s`).
7. When completely ready (stable Wi-Fi, notifications silenced, other tabs closed), click **`Start Exam`** (or **`Resume Attempt`** if re-entering).

### 2.4 Exam-Day Checklist & Troubleshooting Table (`/student/exams/[examId]`)

| Issue | Likely Cause | Resolution |
| :--- | :--- | :--- |
| `Exam Locked — Scheduled for Later` (`Not Started Yet`) | Server clock has not reached `available_from`. | Wait for the `Opens in ...` countdown pill to hit zero and refresh. |
| `Exam Locked — Submission Window Closed` (`Deadline Passed`) | Current time is past `due_at`. | Contact your instructor if you require an extension. |
| `Exam Locked — Unpublished by Instructor` | Instructor unpublished or temporarily locked the exam. | Wait for instructor announcement and refresh the page. |
| `Code Runner Unavailable` | Backend code execution service is offline for a Coding or Mixed exam. | Wait a few minutes and refresh; alert your instructor/proctor if the exam window is active. |
| `Exam Locked — Maximum Attempts Reached` (`No Attempts Left`) | `attemptsRemaining === 0` and no attempt is in progress. | Click **`View My Result`** to review your previous submission(s). |

---

## 3. Taking an Exam (`/student/exams/[examId]/take`)

### 3.1 Route, Sidebar Path & Access

| Attribute | Value |
| :--- | :--- |
| **Route** | `/student/exams/[examId]/take` |
| **Sidebar / Chrome Mode** | Distraction-free mode (`<StudentShell activePage="Exams" chrome={false} hideAgent>`) — sidebar, top navigation, and AI Assistant are completely hidden. |
| **Entry Trigger** | Clicking **`Start Exam`** or **`Resume Attempt`** (immediately calls `examService.startExam(id)`). |
| **Leave Guard** | **`beforeunload`** event listener protects **all** live attempts against accidental tab close or browser reload. |
| **Loading / Fatal Error States** | Loading: `Starting exam…`. If `startExam()` fails with no active attempt, shows `role="alert"` error box and **`Back`** button (`/student/exams/{examId}` or `/student/exams`). |

### 3.2 Complete UI & Options Reference Table

#### Proctoring Banner & Violation Reporting Rules

Shown only when `proctor && (proctor.focus_enabled || proctor.lockdown_enabled)`.

| Element / Event | Exact Trigger / Rule | Debounce / Side Effect | Exact `eventType` & Detail Sent to Server |
| :--- | :--- | :--- | :--- |
| **Default Banner (`violationCount === 0`)** | `role="status"` | — | `This exam is proctored{focus: ' — leaving this tab or losing focus is recorded'}{lockdown: '; copy, paste and right-click are blocked'}.` If `max_violations > 0`, appends **`Auto-submit after {max_violations} violations.`** |
| **Warning Banner (`violationCount > 0`)** | `role="alert"`, counter badge `{violationCount} violation(s) / {max_violations}` | — | • If `auto_submitted`: `Too many proctoring violations — your exam has been submitted automatically.` (clears local draft & redirects to `/result`)<br>• If `remaining <= 2`: `Proctoring warning: {total} violation(s) recorded. {remaining} more and your exam is submitted automatically.`<br>• Otherwise: `{total} proctoring violation(s) recorded. Your instructor can see these.` |
| **Tab Switch** | `document.visibilitychange` when `document.hidden === true` | **1,500 ms shared debounce** (`lastFocusEventAt`) with `blur` | `eventType: 'tab_switch'`, detail: `'tab hidden during exam'` |
| **Window Focus Lost** | `window.blur` | **1,500 ms shared debounce** (`lastFocusEventAt`) with `visibilitychange` | `eventType: 'focus_lost'`, detail: `'window lost focus'` |
| **Fullscreen Exit** | `document.fullscreenchange` when `!document.fullscreenElement` | None | `eventType: 'fullscreen_exit'`, detail: `'left fullscreen'` |
| **Copy** *(lockdown only)* | `document.copy` | `e.preventDefault()` (blocked) | `eventType: 'copy'`, detail: `'copy attempted'` |
| **Cut** *(lockdown only)* | `document.cut` | `e.preventDefault()` (blocked) | `eventType: 'copy'`, detail: `'cut attempted'` |
| **Paste** *(lockdown only)* | `document.paste` | `e.preventDefault()` (blocked) | `eventType: 'paste'`, detail: `'paste attempted'` |
| **Right-Click** *(lockdown only)* | `document.contextmenu` | `e.preventDefault()` (blocked) | `eventType: 'context_menu'`, detail: `'right-click attempted'` |
| **DevTools Shortcuts** *(lockdown only)* | `F12` · `Ctrl/Cmd+Shift+I` · `Ctrl/Cmd+Shift+J` · `Ctrl/Cmd+Shift+C` · `Ctrl/Cmd+U` | `e.preventDefault()` (blocked) | `eventType: 'devtools'`, detail: `'blocked shortcut {e.key}'` |
| **409 / Already Finalized on Violation** | Backend returns HTTP `409` or `data.finalized === true` | Clears local draft, sets notice `'This exam attempt has already been submitted.'` | Redirects to `/student/exams/[examId]/result`. |

#### Exam Room Header, Save Status, Timer & Controls

| Control / Indicator | Exact Label / Display | Behavior / Notes |
| :--- | :--- | :--- |
| **Exam Title** | `{exam.title}` | Top-left heading. |
| **Progress Counter** | `Question {current + 1} of {questions.length} · {answeredCount} answered` | `isAnswered()`: MCQ has non-null/non-empty answer; Coding is non-empty AND differs from `starter_code`. |
| **Auto-Save Status Indicator** | • `idle`: *(blank)*<br>• `saving`: **`· Saving…`** (amber)<br>• `saved`: **`✓ Saved`** (green)<br>• `offline`: **`· Offline — saved locally`** (red bold) | Triggered **1.2 seconds (`1200ms`)** after the last edit via `examService.saveAttempt()`. If server returns **`403`**, locks editing, clears local draft, and redirects to `/result`. |
| **Countdown Timer Pill** | Normal: `{cd.label}` · Grace window: **`Grace {cd.graceLabel}`** (amber warning style) | Uses server-synced `useServerCountdown(expiresAt, serverNow, graceSeconds)` (default `15s` grace). When `cd.ready && cd.expired`, **automatically calls `doSubmit()`**. |
| **`Enter Fullscreen` Button** | `Enter Fullscreen` | Rendered **only** when `proctor?.lockdown_enabled` is true. Calls `document.documentElement.requestFullscreen?.()`. |
| **Top `Submit` Button** | `Submit` (spinner while `submitting`) | Opens the **`Submit exam?`** confirmation modal. |

#### Question Navigator Sidebar (`Questions`)

| Element | Exact Label / `aria-label` | Visual State |
| :--- | :--- | :--- |
| **Numbered Grid Buttons (`1`..`N`)** | `Go to question {i + 1}` (appends ` (answered)` when answered) · `aria-current="step"` on active | Active (`navActive`), Answered (`navAnswered` — green tint), Not answered (`surface-elevated`). |
| **Legend** | `Answered` · `Not answered` | Two color swatches below the grid. *(Note: there is no "Flag for review" toggle in this view.)* |

#### Active Question Card, MCQ Controls, Code Editor & Sample Test Console

| Control / Element | Exact Label / Shortcut | Behavior / Details |
| :--- | :--- | :--- |
| **Type Badge** | `Multiple Choice` (blue) · `Coding · {q.language \|\| 'python'}` (green) | Displayed above the question prompt. |
| **Points Badge** | `{points} point` / `{points} points` | Point value for the active question. |
| **Empty Exam Notice** | `This exam has no questions. You can submit to finish.` | Shown if `questions.length === 0`. |
| **MCQ Options** | Letter badges `A`, `B`, `C`, `D`… (`aria-pressed={selected}`) | Click any option to select its 0-based index; immediately updates local draft and starts the 1.2s auto-save timer. |
| **Code Editor (`<CodeEditor />`)** | `ariaLabel="Code editor for question {i + 1}"` · `theme="dark"` | Seeded with `starter_code ?? ''` so submitting without edits still evaluates starter code. Comment toggle uses `#` for Python (or missing language) and `//` for other languages. |
| **Run Shortcut** | **`Ctrl+Enter`** (Windows/Linux) / **`Cmd+Enter`** (macOS) | Executes `handleRunSampleTests(q)` against public sample test cases without submitting the exam. |
| **`Run Sample Tests` Button** | `Run Sample Tests` (changes to `Running Tests…` while running) | Calls `examService.runCode()`. Validation if blank: `'Please write some code before testing.'`. |
| **Run Hint Text** | `Tests your code against public sample cases (Ctrl/Cmd+Enter · does not submit exam).` | Shown beside the button. |
| **Run Error Alert** | `{runError[q.id]}` (fallback `'Execution error.'`) | Displayed in `role="alert"` box on execution/API error. |
| **Sample Test Cases Console** | Header: `Sample Test Cases Console` · Summary badge: **`{passed} / {total} Passed`** | Per-case card (`Sample Case #{r.index}`): `PASSED` / `FAILED` badge + optional `{time_ms}ms`, **`Input:`**, **`Expected:`**, **`Actual Output:`**, optional **`Stderr:`**, optional **`Compiler:`** output. |
| **Static Sample Specs** | `Sample test case specifications` | Always-visible read-only cards showing `Input` (`(none)` if blank) and `Expected output` (`(empty)` if blank). |
| **Footer Navigation** | `Previous` (disabled on Q1) · `Next` (Q1..Q(N-1)) · **`Submit Exam`** (on last question, opens confirm modal) | Step through questions cleanly. |

#### Confirmation Modal — `Submit exam?` (`maxWidth: 440px`, `role="dialog"`, `aria-modal="true"`)

| Element | Exact Text / Behavior |
| :--- | :--- |
| **Title** | `Submit exam?` |
| **Body** | `You have answered {answeredCount} of {questions.length} questions.` (+ `' Unanswered questions will be scored as incorrect.'` if `answeredCount < questions.length`) + `' Once submitted, you cannot change your answers.'` |
| **Cancel Button** | `Keep Working` (closes modal; disabled while submitting) |
| **Confirm Button** | `Submit` (calls `doSubmit()`, flushes full `answersRef.current` to server, clears local draft, redirects to `/result`) |

### 3.3 Detailed Step-by-Step "How to Use" Workflows

#### Workflow A: Launching into Fullscreen (Lockdown Exams)
1. Click **`Start Exam`** or **`Resume Attempt`** on `/student/exams/[examId]`.
2. Read the top proctoring banner to see whether focus monitoring, lockdown (copy/paste/right-click/DevTools blocking), and `max_violations` auto-submit are enabled.
3. If **`Enter Fullscreen`** appears in the top header (lockdown exams), click it once to enter fullscreen mode.
4. **Stay inside fullscreen** until you submit—exiting fullscreen triggers a `fullscreen_exit` proctoring violation.

#### Workflow B: Answering MCQ Questions
1. Click any option row (**`A`**, **`B`**, **`C`**, …) to select it.
2. Wait ~1.2 seconds and verify the header status flips from **`· Saving…`** to **`✓ Saved`**.
3. Check that the question's button in the **`Questions`** navigator turns green (`Answered`).
4. Click **`Next`** (or jump directly using any numbered button in **`Questions`**).

#### Workflow C: Writing, Running & Debugging Coding Questions
1. Click inside the dark **`CodeEditor`** area (seeded with starter code if the question provides any).
2. Write your solution. *(Note: copy/cut/paste and right-click are blocked on lockdown exams.)*
3. Press **`Ctrl+Enter`** / **`Cmd+Enter`** or click **`Run Sample Tests`**.
4. Inspect **`Sample Test Cases Console`**: verify the **`{passed} / {total} Passed`** badge and check **`Actual Output`**, **`Stderr`**, and **`Compiler`** messages for every sample case.
5. Fix any failing cases and re-run as many times as needed—running sample tests **does not submit the exam**.
6. Wait for **`✓ Saved`** in the header before moving to the next question.

#### Workflow D: Submitting Your Exam (Manual & Automatic)
1. From the header click **`Submit`**, **or** from the final question click **`Submit Exam`**.
2. In the **`Submit exam?`** dialog, double-check your answered count (`{answeredCount} of {questions.length}`).
3. Click **`Keep Working`** to go back and finish unanswered items, **or** click **`Submit`** to finalize immediately.
4. If the countdown hits zero (and the **`Grace {graceLabel}`** window expires), NexLab **auto-submits** your latest answers and redirects straight to `/student/exams/[examId]/result`.
5. If proctoring violations reach **`max_violations`**, the server auto-submits your attempt and redirects straight to `/student/exams/[examId]/result`.

### 3.4 Exam-Day Checklist & Troubleshooting Table (`/student/exams/[examId]/take`)

| Issue | Likely Cause | Resolution |
| :--- | :--- | :--- |
| Copy/paste/right-click suddenly blocked | Lockdown proctoring is active (`proctor.lockdown_enabled`). | Type code directly inside the editor; every blocked action logs a violation (`copy`, `paste`, `context_menu`). |
| Pressing `F12` or `Ctrl+Shift+I` logs a violation | DevTools shortcuts are blocked in lockdown mode. | Do not use browser DevTools during a lockdown exam; use **`Run Sample Tests`** console instead. |
| Coding question still shows `Not answered` | Starter code was not edited yet (`code === starter`). | Once you edit the starter code (even a real implementation change), it flips to `Answered`. |
| `Please write some code before testing.` | Editor is completely empty/whitespace. | Write code in the editor before clicking **`Run Sample Tests`**. |
| Sudden redirect to `/result` with `Time is up for this attempt.` | Server returned HTTP **`403`** because the attempt clock expired or was finalized. | Normal end-of-timer behavior; check your submitted status on the Result page. |
| Accidentally closed tab or refreshed | Attempt still active on server + local draft in `localStorage`. | Reopen `/student/exams` and click **`Resume Attempt`**. Unsynced edits newer than the server timestamp are restored automatically. |

---

## 4. Offline Resilience & Local Draft Queue (`exam-offline-queue.ts`)

### 4.1 How the Offline Draft Buffer Works

Every edit you make in `/student/exams/[examId]/take` is **immediately** buffered locally in `window.localStorage` before the 1.2-second server auto-save even fires.

| Technical Detail | Exact Implementation (`frontend/lib/exam-offline-queue.ts`) |
| :--- | :--- |
| **Storage Key** | `nexlab_exam_draft_${examId}_${attemptId}` |
| **Stored Payload (`ExamLocalDraft`)** | `{ examId, attemptId, answers, updatedAt (epoch ms), pendingSync (boolean) }` |
| **`saveLocalExamDraft(..., pendingSync=true)`** | Called on **every** answer edit (`setAnswer`), on offline detection (`!navigator.onLine`), on network-less save error (`!err.response`), and on the browser `offline` event. Silently ignores `QuotaExceededError` or private-mode restrictions. |
| **`markLocalExamDraftSynced(...)`** | Called after `examService.saveAttempt()` succeeds (only when `editVersionRef.current === version`), rewriting the local draft with `pendingSync: false`. |
| **`shouldRestoreLocalDraft(draft, serverUpdatedAtIso)`** | Returns `true` **only** when `draft != null && draft.pendingSync === true` AND (`serverUpdatedAtIso` is missing/invalid **or** `draft.updatedAt > Date.parse(serverUpdatedAtIso)`). Prevents overwriting newer work done on another device. |
| **`online` Event Auto-Flush** | As soon as the browser fires `window.addEventListener('online')`, any dirty draft immediately calls `examService.saveAttempt()` and switches status from **`· Offline — saved locally`** to **`· Saving…`** → **`✓ Saved`**. |
| **`clearLocalExamDraft(examId, attemptId)`** | Deletes the `localStorage` entry on: (1) successful manual/auto submit, (2) HTTP `403` timer expired/finalized, (3) HTTP `409` / `finalized` on violation report, or (4) proctoring auto-submit. |

### 4.2 Detailed Step-by-Step Recovery Workflow (Wi-Fi Drop Mid-Exam)

1. **Do NOT close the browser tab or clear browser data/cookies.**
2. Watch the header status next to the answered count: when internet drops, it changes to red bold **`· Offline — saved locally`**.
3. **Keep answering MCQ and Coding questions normally** — every keystroke and option click continues saving to `localStorage`.
4. *(Note: **`Run Sample Tests`** requires a live server connection and will show an error while offline.)*
5. **Wait for Wi-Fi to reconnect** (or switch to a mobile hotspot if allowed by your proctor).
6. As soon as your connection returns, NexLab automatically detects `online` and flushes your buffered draft to the server — watch the status transition back to **`✓ Saved`**.
7. **If your browser crashed or restarted while offline**, reopen NexLab, go to **`Exams`**, and click **`Resume Attempt`**. If your local draft is newer than the server copy (`draft.updatedAt > serverUpdatedAt`), your unsynced answers are restored automatically.
8. **Only click `Submit` once connected** (if you submit while offline, submission fails with `'Submission failed. Please try again.'` and keeps your local draft intact so you can retry when online).

### 4.3 Offline Resilience Troubleshooting Table

| Issue | Likely Cause | Resolution |
| :--- | :--- | :--- |
| Stuck on `· Offline — saved locally` | No active internet connection or transient save failure. | Check Wi-Fi / campus network. Do **not** switch into Private/Incognito mode. |
| `Submission failed. Please try again.` | Network dropped during final `submitAttempt()`. | Reconnect and click **`Submit`** again — your answers remain buffered locally. |
| Local draft missing after switching devices | `localStorage` is per-browser and per-device. | Only server-synced (`✓ Saved`) answers roam across devices. Always wait for `✓ Saved` before switching machines. |
| Private / Incognito browsing warnings | Some browsers block or limit `localStorage` (`QuotaExceededError` silently ignored). | Always take exams in a **normal browser window** with sufficient disk space. |

---

## 5. Exam Results & Answer Review (`/student/exams/[examId]/result`)

### 5.1 Route, Sidebar Path & Access

| Attribute | Value |
| :--- | :--- |
| **Route** | `/student/exams/[examId]/result` |
| **Sidebar / Entry Path** | Automatic redirect after submitting `/take`, OR **`Review Result`** on `/student/exams`, OR **`View My Result`** on `/student/exams/[examId]` |
| **Shell Title / Subtitle** | `{exam.title}` / `Your submission is being graded` (if pending) or `Your submission has been graded` |
| **Access** | Authenticated Student account with a submitted/expired/grading-pending attempt |

### 5.2 Complete UI & Options Reference Table

#### Header Buttons, Loading & Error States

| Element | Exact Label / Text | Behavior |
| :--- | :--- | :--- |
| **Back Button 1** | `My Exams` | Navigates to `/student/exams`. |
| **Back Button 2** | `Exam Details` | Navigates to `/student/exams/[examId]`. |
| **Loading State** | `Loading result…` | Spinner while `examService.getResult(examId)` runs. |
| **Error / No Attempt State** | `{error}` or `No submitted attempt found for this exam.` | Shown in `role="alert"` box with **`Back`** button. |

#### Score Hero Card

| Element | Grading Pending (`isGradingPending`) | Graded — Passed (`passed === true`) | Graded — Not Passed (`passed === false`) |
| :--- | :--- | :--- | :--- |
| **Score Circle** | Purple gradient + spinner + `pending` | Green gradient + **`{round(score)}%`** + `score` | Red gradient + **`{round(score)}%`** + `score` |
| **Heading** | `Grading in progress` | `Passed` (with trophy icon) | `Not passed` (with X icon) |
| **Subtitle** | `Your answers have been safely saved and are awaiting final grading. Please check back shortly.` | `Pass mark {pass_threshold}% · You scored {round(score)}%` | `Pass mark {pass_threshold}% · You scored {round(score)}%` |
| **Points Badge** | *(hidden)* | `{total_points} / {max_points} points` (blue) | `{total_points} / {max_points} points` (blue) |
| **Correct Count Badge** | *(hidden)* | `{correctCount} / {review.length} correct` (slate, **hidden when `answersPendingRelease`**) | Same |
| **Answer Gating Badge** | *(hidden)* | `Answers pending release` (amber, shown when `!isGradingPending && answers_released === false`) | Same |
| **Attempt Status Badge** | `Grading pending` (amber) | `Submitted` (green) or **`Auto-submitted (time up)`** (amber, when `attempt.status === 'expired'`) | Same |
| **Submitted Timestamp** | `Submitted {dateTime}` | `Submitted {dateTime}` | `Submitted {dateTime}` |

#### Per-Question `Answer review` Section

| State / Element | Exact Labels / Behavior |
| :--- | :--- |
| **Grading Pending Banner** | `Grading is still in progress. Detailed question feedback will appear here once grading completes.` |
| **No Questions State** | `This exam had no questions.` |
| **Per-Question Header Badges** | • If `itemPending` (`answersPendingRelease \|\| item.correct == null`): **`Answers pending release`** (slate)<br>• Otherwise: **`Correct`** (green) or **`Incorrect`** (red)<br>• Type badge: **`MCQ`** (blue) or **`Coding`** (slate)<br>• Right-aligned points: `Q{i+1} · {points} pts` (pending) or `Q{i+1} · {earned} / {points} pts` (graded) |
| **MCQ Review (`McqReview`)** | Normalizes answers via `normMcq()` (maps single letters `A`–`Z` to 0-based index strings or parses integer strings). Labels correct option **`Correct`** (green) and wrong selected option **`Your answer`** (red). If unanswered: **`You did not answer this question.`**. |
| **Coding Review (`CodingReview`)** | Shows **`Your code`** (`(no code submitted)` if blank) and **`Test cases`** list (`Case {index + 1}`, `Passed` / `Failed`). **Hidden test cases** display `hidden` only (no input/expected/actual). **Public test cases** display `in: {input} · exp: {expected} · got: {actual}`. |
| **Explanation Box** | Shown only when `!itemPending && item.explanation`: **`Explanation:`** `{item.explanation}`. |

### 5.3 Detailed Step-by-Step "How to Use" Workflows

#### Reviewing Your Graded Result
1. After submitting (or clicking **`Review Result`** on **`My Exams`**), check the **Score Hero** circle for your rounded percentage and **`Passed`** / **`Not passed`** verdict.
2. Verify the attempt badge: **`Submitted`** (manual) vs. **`Auto-submitted (time up)`** (timer expired).
3. If you see **`Answers pending release`**, your score is final, but correct answers, code test details, and explanations are withheld until your instructor releases solutions.
4. Once released, scroll down to **`Answer review`**:
   - For **MCQ** items, compare **`Your answer`** against **`Correct`** and read the **`Explanation:`** box if present.
   - For **Coding** items, inspect your submitted code and every test case row (public cases show `in / exp / got`; private grading cases show `Passed` / `Failed` + `hidden`).
5. Click **`Exam Details`** if you have remaining attempts and wish to retake, or **`My Exams`** to return to your schedule.

### 5.4 Exam-Day Checklist & Troubleshooting Table (`/student/exams/[examId]/result`)

| Issue | Likely Cause | Resolution |
| :--- | :--- | :--- |
| Stuck on `Grading in progress` | Server is still evaluating coding test cases or manual grading is pending. | Wait a short while and refresh `/student/exams/[examId]/result`. Your answers are safely saved. |
| Score shows, but answers are hidden (`Answers pending release`) | Instructor has `answers_released === false` until the exam window closes or manual release. | Check back after the exam deadline or instructor announcement. |
| Coding test case says `hidden` with no I/O | Intentional protection of private/hidden grading test cases. | Normal behavior — you can still see whether each hidden case **`Passed`** or **`Failed`**. |
| `No submitted attempt found for this exam.` | You opened `/result` before submitting an attempt. | Click **`Back`**, then click **`Start Exam`** or **`Resume Attempt`**. |

---

## 6. Complete Exam-Day Checklist & Proctoring Dos / Don'ts

### Pre-Exam Checklist (10 Minutes Before Start)
- [ ] Use a **normal (non-Incognito)** desktop browser so `localStorage` offline drafts work reliably.
- [ ] Connect to stable Wi-Fi / wired Ethernet and plug in your laptop charger.
- [ ] Close all unnecessary tabs, messaging apps, and background notification popups (to prevent accidental `focus_lost` violations).
- [ ] Open `/student/exams/[examId]` and verify: no lock banner, correct `Duration`, `Pass Mark`, `Attempts Left`, and `graceSeconds`.
- [ ] For **Coding / Mixed** exams, verify there is **no** `Code Runner Unavailable` warning.

### Proctoring Dos & Don'ts

| DO | DON'T |
| :--- | :--- |
| Click **`Enter Fullscreen`** when shown on lockdown exams and stay inside until submit. | Switch browser tabs, Alt+Tab to other apps, or click outside the browser window (`tab_switch` / `focus_lost`). |
| Type your code directly in the NexLab editor and test with **`Run Sample Tests`** (`Ctrl/Cmd+Enter`). | Attempt to copy, cut, paste, right-click, or press `F12` / `Ctrl+Shift+I/J/C` / `Ctrl+U` on lockdown exams. |
| Keep the tab open if Wi-Fi drops (`· Offline — saved locally`) and wait for `✓ Saved` on reconnect. | Close the tab, clear browser data, or try switching devices while unsynced offline edits exist. |
| Monitor the **`Grace {graceLabel}`** countdown carefully and click **`Submit`** before time expires. | Assume running sample tests submits your exam — it **does not**. Always click **`Submit`** → **`Submit`** in the confirm modal. |

---

## 7. Implementation Notes & Known Caveats

The following behaviors come directly from the audited frontend code:

- **No "Flag for Review" button:** The `Questions` navigator on `/student/exams/[examId]/take` tracks only **active**, **answered**, and **not answered** states—there is no question flagging toggle in this version.
- **No webcam/audio recording on `/take`:** Proctoring monitors browser focus/tab switches (`visibilitychange`, `blur`), fullscreen exits (`fullscreenchange`), clipboard (`copy`, `cut`, `paste`), right-click (`contextmenu`), and DevTools shortcuts (`F12`, `Ctrl/Cmd+Shift+I/J/C`, `Ctrl/Cmd+U`).
- **Shared 1.5s debounce for focus events:** `tab_switch` and `focus_lost` share a `1,500 ms` `lastFocusEventAt` timestamp debounce so a single alt-tab does not double-count immediately.
- **Manual fullscreen activation:** Even on lockdown exams, the browser does not auto-force fullscreen on load; students click the **`Enter Fullscreen`** button in the top header.
- **Starter code counts as unanswered until edited:** `isAnswered()` marks a coding question answered only when `code.trim().length > 0 && code !== starter_code`.
- **Silent `localStorage` error handling:** `exam-offline-queue.ts` intentionally catches and ignores `QuotaExceededError` or private-mode restrictions so storage issues never crash the exam room.

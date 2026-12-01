# Student Manual — Chapter 02: Live Coding Lab, IDE, Compiler & Submissions

This manual is the exhaustive, page-by-page, option-by-option, and click-by-click reference for NexLab's Student Live Coding Lab, Live Session Room, Standalone Compiler, and Submissions History. Every label, button, dropdown option, badge, modal, banner, keyboard behavior, background telemetry rule, and edge case documented here is verified directly against the current frontend source files:

- `frontend/app/student/live-lab/page.tsx` (`/student/live-lab` — 941 lines)
- `frontend/app/student/live-lab/[sessionId]/page.tsx` (`/student/live-lab/[sessionId]` — 4,384 lines)
- `frontend/app/student/compiler/page.tsx` (`/student/compiler` — 9 lines)
- `frontend/app/student/submissions/page.tsx` (`/student/submissions` — 768 lines)
- `frontend/components/layout/StudentShell.tsx` (navigation shell and sidebar links)

---

## Navigation Map (Student Portal Shell)

| Route | Sidebar Label | Navigation Section | Mobile Bottom Tab |
|---|---|---|---|
| `/student/live-lab` | `Live Coding Lab` | Primary Navigation | `More` |
| `/student/live-lab/[sessionId]` | *(Entered from lobby card or drawer)* | Active Session Room (`activePage="Live Coding Lab"`) | `More` |
| `/student/compiler` | `Compiler` | Primary Navigation | `More` |
| `/student/submissions` | *(Direct route / header link; not listed in `NAV_STUDENT`)* | `activePage="Submission"` | `More` |
| `/student/certificates` | `Certificates & Records` | More Navigation *(hosts downloadable Lab Record PDFs)* | `More` |

---

## Page 1: Live Coding Lab Lobby (`/student/live-lab`)

### 1.1 Route, Sidebar Path & Access

- **Route:** `/student/live-lab`
- **Sidebar Path:** **Primary Navigation → Live Coding Lab** (`activePage="Live Coding Lab"`).
- **Access:** Authenticated Students. Displays all live, upcoming, completed, and catch-up laboratory practical sessions for subjects in which the student is enrolled.
- **Live Updates & Polling:**
  - Automatically refreshes the session list every **25 seconds** (`25_000` ms) via polling. Polling pauses automatically when the browser tab is hidden.
  - Subscribes to real-time Socket.IO events: `session_started`, `session_ended`, and `new_notification`.

### 1.2 Complete UI & Options Reference Table

| UI Element / Group | Exact Label / Value | Default State | Behavior & Notes |
|---|---|---|---|
| **Page Header** | `Live Coding Lab` | Always visible | Main lobby heading. |
| **Live Status Pill** | `"{liveCount} Live Session(s) Active Now"` | Hidden when `liveCount === 0` | Displays when one or more enrolled sessions are currently live. |
| **Post-Feedback Toast** | `"Thank you! Your feedback was submitted."` | Hidden | Auto-dismisses after **3 seconds** after submitting `SessionFeedbackModal`. |
| **KPI Card 1** | `Total Sessions` (`Enrolled lab practicals`) | Clickable | Clicking switches the active tab to `All Sessions`. |
| **KPI Card 2** | `Live Now` (`Active in laboratory` / `No active sessions`) | Clickable | Clicking switches the active tab to `Live`. |
| **KPI Card 3** | `Upcoming` (`Scheduled in timetable` / `None scheduled`) | Clickable | Clicking switches the active tab to `Upcoming`. |
| **KPI Card 4** | `Completed` (`Practicals concluded` / `None yet`) | Clickable | Clicking switches the active tab to `Completed`. |
| **KPI Card 5** | `Catch-Up Access` (`Self-paced completion` / `No catch-ups pending`) | Clickable | Clicking switches the active tab to `Catch-Up`. |
| **Filter Tab 1** | `All Sessions (N)` | Active default | Shows all enrolled sessions regardless of status. |
| **Filter Tab 2** | `Live (N)` | Inactive | Filters to currently active live sessions. |
| **Filter Tab 3** | `Upcoming (N)` | Inactive | Filters to scheduled future sessions. |
| **Filter Tab 4** | `Completed (N)` | Inactive | Filters to ended sessions. |
| **Filter Tab 5** | `Catch-Up (N)` | Inactive | Filters to ended sessions with self-paced catch-up enabled for students who missed the live session and are still before the deadline. |
| **View Mode Toggle** | `List View` / `Calendar View` | `List View` | `List View` displays stacked session cards. `Calendar View` displays a **Mon–Sun 7-day grid** with previous/next week arrow buttons and a `Current Week` jump button. |
| **Search Input** | Placeholder: `"Search sessions or experiments..."` | Empty | Client-side filter matching session/experiment text. |
| **Subject Filter Dropdown** | `All Subjects` (`all`), plus `{subject_name} ({subject_code})` | `all` | Filters sessions by enrolled subject. |
| **Sort Dropdown** | `Sort: Newest First` (`newest`), `Sort: Oldest First` (`oldest`) | `newest` | Reorders visible session cards chronologically. |
| **Clear Filters Button** | `Clear filters` (toolbar) / `Reset Filters` (empty state) | Hidden when no filter is active | Resets search text, subject filter, sort order, and active tab. |
| **Session Card Status Badges** | `LIVE NOW`, `UPCOMING`, `COMPLETED`, `CATCH-UP READY` | Per session status | Indicates lifecycle state of the practical. |
| **Removed Badge** | `REMOVED` (red) | Shown when `my_attendance.status === 'removed'` | Flags that an instructor removed you from that live session. |
| **Attendance Badge** | `ATTENDANCE: {STATUS}` | Hidden for `absent` / `not_recorded` | Displays **amber** for `partial` and **green** for other recorded statuses (e.g., `present`). |
| **Timetable Countdown** | `TIMETABLE COUNTDOWN` | Shown on upcoming cards | Displays `Starts in X day(s)`, `Xh Ym`, `X min(s)`, or `Starting soon`. |
| **Card Action — Live** | `Join Live Room` | Shown on live sessions | Navigates to `/student/live-lab/{id}`. |
| **Card Action — Upcoming** | `View Details` | Shown on upcoming sessions | Opens the `Laboratory Session Overview` inspection drawer. |
| **Card Action — Catch-Up** | `Start Catch-Up` (busy: `Starting…`) | Shown when `status === 'ended' && catchup_enabled && !attended && deadline not passed` | Initiates a self-paced catch-up practical attempt. |
| **Card Action — Ended** | `Rate Session` / `Feedback Submitted` (disabled), plus `Review Session` (if no catch-up) | Shown on ended sessions | `Rate Session` opens `SessionFeedbackModal`. Once submitted, the button becomes disabled and reads `Feedback Submitted`. |
| **Inspection Drawer Header** | `Laboratory Session Overview` | Closed by default | Opens when clicking `View Details` or inspecting a session card. |
| **Drawer Status Callout** | `STATUS: {STATUS}` | Always visible in drawer | Summarizes current session state. |
| **Drawer Timetable Details** | `Subject`, `Subject Code`, `Date & Time`, `Allocated Duration` (default `60 Minutes`) | Always visible in drawer | Read-only scheduling metadata. |
| **Drawer Experiment Objective** | `experiment_aim` | Always visible in drawer | Shows the learning aim/objective of the practical. |
| **Drawer Environment Checklist** | Audio & Video; Compiler & Sandbox; `Lockdown Environment: Strict Tab-Lock Active` vs `Standard Browser Allowed`; `AI Proctoring & Focus Tracker: Enabled` vs `Disabled` | Always visible in drawer | Previews proctoring and lockdown rules before you enter the room. |
| **Drawer Preparation Section** | `Pre-Lab Preparation` | Always visible in drawer | Study and readiness guidance for the practical. |
| **Drawer Footer Action** | Active → `Enter Live Laboratory Room`; Scheduled → `Open Pre-Lab Study Materials` (`/student/pre-lab/{experiment_id}`); Catch-up → `Start Catch-Up Practical Attempt`; Otherwise → `Close Details` | Contextual | Primary action button at the bottom of the drawer. |

### 1.3 Detailed Step-by-Step "How to Use" Workflows

#### Workflow A: Finding and Joining a Live Lab Session
1. In the left sidebar, click **Live Coding Lab** (`/student/live-lab`).
2. Check the live status banner at the top (`"{liveCount} Live Session(s) Active Now"`) or click the **Live Now** KPI card / **Live (N)** tab.
3. Optionally narrow the list using the **Subject** dropdown (`{subject_name} ({subject_code})`) or search box (`"Search sessions or experiments..."`).
4. On the session card showing the `LIVE NOW` badge, click **Join Live Room** to open `/student/live-lab/{id}` (which launches the join wizard).

#### Workflow B: Inspecting an Upcoming Session & Opening Pre-Lab Materials
1. Click the **Upcoming** KPI card or **Upcoming (N)** tab (or switch to **Calendar View** and browse Mon–Sun using the arrow buttons or **Current Week**).
2. Check the `TIMETABLE COUNTDOWN` on the card.
3. Click **View Details** to open the **Laboratory Session Overview** drawer.
4. Review **Timetable Details**, **Experiment Objective**, and **Session Environment Checklist** — specifically check whether **Lockdown Environment** shows `Strict Tab-Lock Active` and whether **AI Proctoring & Focus Tracker** is `Enabled`.
5. Click **Open Pre-Lab Study Materials** to navigate to `/student/pre-lab/{experiment_id}` and prepare before class starts.

#### Workflow C: Starting a Catch-Up Attempt for a Missed Session
1. Click the **Catch-Up Access** KPI card or **Catch-Up (N)** tab.
2. Locate a session with the `CATCH-UP READY` badge (only visible if `catchup_enabled` is true, you did not attend live, and the deadline has not passed).
3. Click **Start Catch-Up** on the card (the button displays `Starting…` while initializing), or open the drawer and click **Start Catch-Up Practical Attempt**.

#### Workflow D: Submitting Post-Session Feedback from the Lobby
1. Click the **Completed** KPI card or **Completed (N)** tab.
2. On a concluded session card, click **Rate Session**.
3. Complete the `SessionFeedbackModal` (4 ratings, optional anonymous comment up to 1,000 characters) and submit.
4. Confirm the toast `"Thank you! Your feedback was submitted."` appears for 3 seconds and the button changes to disabled **Feedback Submitted**.

### 1.4 Edge Cases, Guards & Troubleshooting Table

| Scenario / Symptom | Root Cause / System Guard | What to Do |
|---|---|---|
| Live session does not appear immediately | Lobby auto-polls every 25 seconds (paused when tab is hidden) alongside Socket.IO push events. | Bring the tab to the foreground, wait up to 25 seconds, or reload the page. |
| `REMOVED` badge shown on a card | `my_attendance.status === 'removed'` — the instructor removed you from that live session. | Contact your instructor to understand why you were removed or whether catch-up access is enabled. |
| No `ATTENDANCE:` badge shown on an ended session | Badges are intentionally hidden when status is `absent` or `not_recorded`. | If you attended and believe this is an error, contact your instructor with the session date and time. |
| `Start Catch-Up` button is missing | Catch-up only appears when `status === 'ended'`, `catchup_enabled` is true, you did not attend live, and the deadline has not expired. | Check the session drawer or ask your instructor whether the catch-up window can be extended. |
| Empty list after filtering | Active search text, subject filter, or tab excludes all sessions. | Click **Clear filters** in the toolbar or **Reset Filters** in the empty state. |

---

## Page 2: Live Lab Session Room (`/student/live-lab/[sessionId]`)

### 2.1 Route, Sidebar Path & Access

- **Route:** `/student/live-lab/[sessionId]`
- **Sidebar Path:** Reached by clicking **Join Live Room** or **Enter Live Laboratory Room** from `/student/live-lab` (`activePage="Live Coding Lab"`).
- **Access & Pre-Join Gate:**
  - On mount (and every **20 seconds** thereafter), the page calls `studentService.checkGate(sessionId)` to validate admission, LiveKit credentials, proctor policy, and whether screen sharing is required (`screenShareRequired = gate?.screen_share_required !== false`).
  - While checking: displays `"Preparing live lab session…"`.
  - If blocked/not found: displays `"{gateError || 'Session not found'}"` with a `← Back to sessions` button.
- **Join Wizard Flow (`JoinStep`):**
  - Declared steps type: `'attendance' | 'permissions' | 'room' | 'video' | 'workspace'`.
  - In the live UI flow, students progress through **Attendance → Permissions → Unified Room** (`attendance` → `permissions` → `room`).
  - **Session Resume Optimization:** If `sessionStorage.getItem('vl:joined:' + sessionId)` is already set (e.g., after a browser refresh during class), the wizard **skips straight to `'room'`**.

### 2.2 Complete UI & Options Reference Table

#### A. Join Wizard — Step 1 (`attendance`: Mark Attendance)

| UI Element | Exact Label / Text | Behavior & Notes |
|---|---|---|
| **Breadcrumbs** | `Home > Student > Live Coding Lab > Join Session > Attendance` | Location trail in the wizard header. |
| **Session Header Badge** | `{sessionSubjectName} - Live Lab`, `Started at {time}`, `Live` | Confirms the active practical and start timestamp. |
| **Status Pill** | `LIVE SESSION` | Visual indicator that the session is active. |
| **Card Title** | `Attendance Acknowledgment` | Explains presence tracking rules. |
| **3 Info Pillars** | `Tracks Your Presence`, `Be an Active Participant`, `Better Learning Experience` | Highlights why acknowledgment is recorded. |
| **Student ID Graphic** | `"Presence today, Progress tomorrow."` | Branded NexLab acknowledgment illustration. |
| **Primary Button** | `I am present — Continue →` | Logs acknowledgment and advances to Step 2 (`permissions`). |
| **Secondary Button** | `Cancel` | Returns to `/student/live-lab`. |
| **Footer Elements** | Security pill + links: `Help`, `Privacy`, `Terms` | Standard wizard footer. |

#### B. Join Wizard — Step 2 (`permissions`: Device Permissions)

| UI Element | Exact Label / Text | Default / State | Behavior & Notes |
|---|---|---|---|
| **Badge & Graphic** | Privacy badge + laptop graphic | Always visible | Dynamic copy changes depending on whether the session is proctored or non-proctored. |
| **Camera Access Card** | `Camera Access` (`Required` / `Optional`) | Button: `Allow` → Badge: `Allowed` | Requests camera via browser API. If `NotFoundError` or `OverconstrainedError` occurs (no webcam attached), sets `pubVideo = false, camGranted = true` so missing hardware **does not block entry**. |
| **Microphone Access Card** | `Microphone Access` (`Required` / `Optional`) | Button: `Allow` → Badge: `Allowed` | Requests microphone via browser API. Same graceful non-blocking fallback if no microphone hardware is detected. |
| **Inline Error Alert** | `permError` alert box | Hidden unless error | Distinguishes permission denied (`NotAllowedError` / `SecurityError`) from device-in-use errors. |
| **Back Button** | `Back` | Always enabled | Returns to Step 1 (`attendance`). |
| **Continue Button** | `Continue` | Always enabled | Enters Step 3 (`room`) and stores the joined flag in `sessionStorage`. |

#### C. Step 3 (`room`): Top Header, Main Tabs & Session Banners

| UI Element | Exact Label / Options | Default / State | Behavior & Notes |
|---|---|---|---|
| **Header Badge & Title** | `Live Coding Lab` badge + session title (fallback: `Data Structures – Stack (Using Arrays)`) | Always visible | Shows active practical title. |
| **Header Metadata** | `Instructor: {name} | Live Session | Topic: {topic}` | Always visible | Live instructor and topic metadata. |
| **Connection Badge** | `Reconnecting…` | Shown when `!isConnected && !sessionEnded` | Alerts student when real-time socket drops. |
| **Status Pill & Timer** | `LIVE` / `ENDED` pill + `HH:MM:SS` timer | Synced from `session.started_at` | Elapsed session duration clock. |
| **Leave Button** | `Leave Session` | Always visible | Disconnects and returns to `/student/live-lab`. |
| **Main Tab Switcher** | `Live Class` (`live_class`) / `Experiment` (`experiment`) | Switchable | Switches the main stage between the live video conference (`Live Class`) and the interactive coding workbench (`Experiment`). The right sidebar (Chat & Participants) stays persistent across both tabs. |
| **Session Ended Banner** | `The instructor ended this session.` + `Rate Session` / `Feedback submitted` + `Back to Live Lab` | Shown when session ends | Opens `SessionFeedbackModal` or navigates back to `/student/live-lab`. |
| **Broadcast Banner** | `Instructor: {text}` + `Dismiss` | Shown on instructor broadcast | Real-time announcement pushed to all students. |
| **Force-Submit Banner** | `{reason || 'Session ended by instructor — your code was auto-submitted.'}` + `Rate Session` / `Feedback submitted` + `OK` | Shown on force-submit event | Automatically submits `codeRef.current` with `is_final_submission: true` once per event (retries once on failure). |
| **Status Pills Row** | `Pre-Lab Ready (X/Y)` / `Pre-Lab Recommended (X/Y modules)`; `Mode: Briefing \| Live Quiz Active \| Paused \| Debrief \| {mode}`; `Live Page: {title} → Open Lab`; `Live Quiz Launched: {title} → Take Quiz`; `Live Timed Exam: {title} → Take Exam` | Contextual | `Open Lab` and `Take Quiz` switch to the `Experiment` tab. `Take Exam` navigates to `/student/exams/{exam_id}`. |
| **Paused Banner** | `Session paused by instructor. Editing and running are frozen.` | Shown when `mode === 'paused'` | Freezes code editing and execution until instructor resumes. |

#### D. Compulsory Screen Share Gate Overlay (`shareGate`)

| UI Element | Exact Label / Trigger | Behavior & Notes |
|---|---|---|
| **Overlay Gate** | `zIndex: 100000` full-screen blocker | Displayed whenever `screenShareRequired && !sharingLive && !sessionEnded`. |
| **Title** | `Screen sharing is required` | Cannot be dismissed without sharing screen in proctored mode. |
| **Dynamic Reason Copy** | `instructor` asked / `reshare` stopped / `required` proctored lab | Explains why sharing is currently required. |
| **Primary Button** | `Share my screen` | Calls `getDisplayMedia`. If system/tab audio capture fails, automatically retries video-only (`{ audio: false }`). |
| **Continuous Monitor** | `ended` event + `1500` ms `readyState` poll | If sharing stops, emits `emitScreenShareStopped()` and re-locks the workspace behind the gate. |
| **Active Status Pill** | `Your screen is being shared · instructor only` | Visible while screen sharing is live. |

#### E. Live Conference (`StudentLiveConference` vs `StudentLiveConferenceStandalone`)

| UI Element | Exact Label / Options | Default / Range | Behavior & Notes |
|---|---|---|---|
| **Backend Mode Selector** | LiveKit (`livekitToken && livekitUrl`) vs Standalone (`!screenShareRequired`) vs Blocking Error | Determined by gate response | If `screenShareRequired` is true **without** a LiveKit token/URL, shows blocking alert card `Live room is unavailable` + `Return to sessions`. |
| **Instructor Stage Header** | `Instructor's Presentation` + status badge (`Screen Sharing` / `Camera Active` / `Audio Live`) | Always visible in `Live Class` tab | Displays the instructor's active media feed. |
| **Stage Display Toggles** | `Fill Screen` / `Fit Screen` (in fullscreen only); `Fullscreen` / `Exit Fullscreen` | `Fit Screen` / normal | Controls video scaling and fullscreen presentation view. |
| **Stage/Tile Resizer** | Vertical drag handle | Default `210px` (range `120–380px`) | Resizes height split between Instructor Stage and Student Tile. |
| **Audio Control** | `Mute` / `Unmute` | Per permission step | Toggles local microphone publishing. |
| **Video Control** | `Stop Video` / `Start Video` | Per permission step | Toggles local camera publishing. |
| **Screen Share Control** | LiveKit proctored: read-only chip (`Sharing` / `Not sharing`). Standalone: clickable button (`Share Screen` / `Sharing`). | Per live state | Shows or toggles screen sharing depending on mode. |
| **Raise Hand Button** | `Raise Hand` / `Hand Raised` | Lowered | Sets LiveKit participant attribute `hand_raised: '1'` so the instructor sees your raised hand. |
| **Reactions Popover** | `Reaction` button → `👍`, `❤️`, `👏`, `✋`, `🔥`, `💡` | Closed | Sends a floating emoji reaction visible for **3 seconds**. |
| **Minimize / Expand Bar** | `Minimize` (collapses to mini bar with `Expand`) | Expanded | Saves screen space while keeping controls accessible. |
| **Leave Button (Conference)** | `Leave` | Always visible | Calls `room.disconnect()` and returns to `/student/live-lab`. |

#### F. Persistent Right Sidebar (Live Chat & Participants)

| UI Element | Exact Label / Options | Default / Range | Behavior & Notes |
|---|---|---|---|
| **Sidebar Resize & Collapse** | Drag handle + minimize toggle | Default `340px` (range `240–520px`); minimizes to `48px` rail | Stays mounted across both `Live Class` and `Experiment` tabs. |
| **Sidebar Tabs** | `Live Chat ({count})` / `Participants ({count})` | `Live Chat` | Switches between classroom messaging and room roster. |
| **Chat Audience Pills** | `Group (Everyone)` / `Direct (Instructor)` | `Group (Everyone)` | `Direct (Instructor)` displays a private 1:1 banner and scopes outgoing messages privately to the instructor. |
| **Chat Input & Send** | Placeholder: `Message everyone in class…` (Group) or `Message {instructor} privately…` (Direct) + Send icon button | Empty | Press **Enter** or click the Send icon button to send. |
| **Participants List** | Instructor row (`Message` DM button), `(You)` row (`Active`), other remote students (`In room`) | Live list | Clicking `Message` next to the instructor switches directly to `Direct (Instructor)` chat. |

#### G. `ExperimentWorkbench` (Inside `Experiment` Tab)

| UI Element | Exact Label / Options | Default / Range | Behavior & Notes |
|---|---|---|---|
| **Horizontal Page Tabs** | Numbered tabs from `expPages` (fallback: `Introduction`, `Code Example`, `Practice`, `Assessment`) | First page | Navigates between pages of the live lab experiment. |
| **Left Timeline Panel** | `Modules in this page` + count badge + completion ticks + `Why it matters` callout + `Pro Tip` card | Default `280px` (range `220–480px`); minimizes to `48px` rail | Lists every module on the current experiment page with progress indicators. |
| **Content Top Bar** | Active module badge; `Completed` / `In Progress` pill; `Fullscreen` / `Exit Fullscreen` (`Escape` exits); `Previous Module` / `Next Module` chevrons | Normal view | Controls active module view and sequential navigation. |
| **Action Footer** | `Previous Module` and `Complete & Continue` / `Next Module` | Bottom of workbench | Marks module complete and advances to the next module. |

**Experiment Module Types — Rendered Controls & Truthful Scope Notes:**

| Module Type | Rendered UI & Controls in `ExperimentWorkbench` |
|---|---|
| `markdown` | Rendered rich markdown via `renderMarkdown`. |
| `text` | Sanitized HTML content via `DOMPurify`. |
| `code` | Language selector (`python`, `javascript`, `c`, `cpp`, `java`), `Reset`, `Copy` / `Copied!`, line-numbered code editor (`Tab` inserts 4 spaces), `Run Code`, `Submit Final Code`, `Custom Stdin ▲/▼` drawer, and `Execution Console Output` panel with `Clear`. |
| `assign` | `Assignment Code Editor`, `Submit & Grade Code` (busy: `Testing Code…`), and pass/fail score summary box. |
| `quiz` | Displays `Pass Mark ≥ {pass_threshold ?? 70}%`, `Begin Assessment Quiz`, multiple-choice options `A`–`F`, `Submit Quiz Answers` (busy: `Evaluating…`), and score card. |
| `html` | `Live Simulation` badge, `View Source` / `Live View` toggle, and `Fullscreen` sandboxed iframe (`sandbox="allow-scripts"`). |
| `file` / `link` / `video` | Resource card displaying `Open` and `Download` links. |
| `pdf` / `image` / `viva` | **Truthful Scope Note:** These 3 types are mapped inside `MODULE_ICONS` (12 icons total) but do **not** have dedicated JSX render blocks inside `ExperimentWorkbench` in `live-lab/[sessionId]/page.tsx`. |

#### H. Truthful Code & Component Notes (Important!)

- **`CodeVisualizer.tsx`:** Is **not** imported or mounted inside `frontend/app/student/live-lab/[sessionId]/page.tsx`.
- **AI Socratic Hints:** State and handler code (`getHint()`, `hint`, `hintLevel`, `hintLoading`) exist in `LiveLabRoomPage`, **but no AI Hint button or panel is currently wired into the `ExperimentWorkbench` JSX**.
- **Live Polls / Quizzes:** When an instructor launches a live quiz, students receive a `Live Quiz Launched: {title} → Take Quiz` pill in the status row that switches them to the `Experiment` tab quiz module. Inline standalone poll popups are not rendered separately in this file.
- **`SessionFeedbackModal`:** Opened via **Rate Session** on the session-ended or force-submit banners (and from ended cards on `/student/live-lab`), collecting 4 ratings and an optional 100% anonymous comment (up to 1,000 characters).

### 2.3 Detailed Step-by-Step "How to Use" Workflows

#### Workflow A: Completing the Join Wizard & Entering the Room
1. From `/student/live-lab`, click **Join Live Room** on a live session card.
2. **Step 1 (`Attendance`):** Read the **Attendance Acknowledgment** card and click **I am present — Continue →** (or **Cancel** to return to the lobby).
3. **Step 2 (`Device Permissions`):** Click **Allow** on **Camera Access** and **Microphone Access** until both show `Allowed` (if a device is missing, the wizard gracefully lets you proceed). Resolve any `permError` alerts if your browser denied access or another app is using the camera/mic.
4. Click **Continue** to enter the unified room (this saves `vl:joined:{sessionId}` in `sessionStorage` so a page refresh skips the wizard).
5. If **Screen sharing is required** (`shareGate` overlay) appears, click **Share my screen**, choose your screen/window/tab, and confirm. Keep sharing active throughout the proctored session.

#### Workflow B: Participating in Live Class (Video, Audio, Hand Raise, Reactions, Chat)
1. Stay on the **Live Class** tab to watch **Instructor's Presentation**.
2. Drag the vertical resizer between the Instructor Stage and your tile if you want a larger presentation view, or click **Fullscreen** (and toggle **Fill Screen** / **Fit Screen** while fullscreen).
3. Use the student control bar to toggle **Mute** / **Unmute**, **Stop Video** / **Start Video**, **Raise Hand** / **Hand Raised**, or **Reaction** (`👍`, `❤️`, `👏`, `✋`, `🔥`, `💡`).
4. In the persistent right sidebar, stay on **Live Chat ({count})**:
   - Choose **Group (Everyone)** to message the whole class.
   - Choose **Direct (Instructor)** — or click **Message** next to the instructor under **Participants ({count})** — to send a private 1:1 message.
5. Type your message and press **Enter** (or click the Send icon button).

#### Workflow C: Coding, Running & Submitting in the `Experiment` Tab
1. Switch to the **Experiment** tab (or click `Live Page: {title} → Open Lab` in the status pills row).
2. Select a page from the horizontal numbered tabs and pick a module from **Modules in this page** on the left (resize or collapse the rail as needed).
3. For a **`code`** module:
   - Choose your language (`python`, `javascript`, `c`, `cpp`, or `java`).
   - Write code in the line-numbered editor (`Tab` inserts 4 spaces). Click **Reset** to restore starter code or **Copy** to copy it.
   - Optionally expand **Custom Stdin ▲/▼** to enter test input.
   - Click **Run Code** and inspect results in **Execution Console Output** (click **Clear** to reset output).
   - When ready, click **Submit Final Code**.
4. For an **`assign`** module, write your solution in **Assignment Code Editor**, click **Submit & Grade Code** (shows `Testing Code…`), and inspect the pass/fail score box.
5. For a **`quiz`** module (or when clicking `Live Quiz Launched: {title} → Take Quiz`), click **Begin Assessment Quiz**, select options `A`–`F`, and click **Submit Quiz Answers** (shows `Evaluating…`).
6. Click **Complete & Continue** in the footer to move through modules.

#### Workflow D: Leaving, Force-Submit & Post-Session Feedback
1. When the instructor ends the session, check either the **Ended** banner (`The instructor ended this session.`) or the **Force-Submit** banner (`Session ended by instructor — your code was auto-submitted.`).
2. Click **Rate Session** to submit your anonymous feedback in `SessionFeedbackModal`.
3. Click **Back to Live Lab** (or **OK** on the force-submit notice) to return to `/student/live-lab`.
4. To leave voluntarily before the session ends, click **Leave Session** in the top header or **Leave** in the conference bar.

### 2.4 Background Telemetry, Proctoring, Edge Cases & Troubleshooting Table

| Mechanism / Issue | Exact Behavior / Threshold | Action / Resolution |
|---|---|---|
| **Heartbeat** | Emitted every **30 seconds** (`emitHeartbeat(30)`). | Keep the tab open so attendance duration tracks continuously. |
| **Behavioral Signals (Focus ML)** | Emitted every **30 seconds** when `focus_ml_enabled !== false` (keystrokes/WPM, backspace ratio, window focus ratio, tab switches/min, copy/paste/cut count, idle seconds). | Normal coding behavior; stay focused inside the lab window. |
| **Periodic Screenshot Capture** | Captured every **30 seconds** (max `640×360`, JPEG quality `0.55`). | Keep only lab-relevant content visible on your shared screen. |
| **Tab Switch Detection** | `visibilitychange` triggers `emitTabSwitch(1)`. | Avoid switching browser tabs or minimizing during proctored labs. |
| **Copy/Paste Lockdown** | Blocked when `lockdown_enabled \|\| proctorPolicy.block_copy_paste`; triggers `emitLockdownViolation('copy')`. | Type solutions directly in the editor during locked-down sessions. |
| **Fullscreen Exit Guard** | When `lockdown_enabled \|\| proctorPolicy.lockdown_fullscreen`, exiting fullscreen triggers `emitFullscreenExit()`. | Re-enter fullscreen immediately if prompted. |
| **Remote Instructor Controls** | `onMediaControl` allows the instructor to remotely mute/unmute, disable/enable camera, or remove you (`"You have been removed from the session by the instructor."` + auto-redirect after **1.2 seconds**). | Follow instructor directions; if removed, contact your instructor after redirecting to `/student/live-lab`. |
| **`Live room is unavailable`** | `screenShareRequired` is true, but LiveKit token or URL is missing. | Click **Return to sessions**, wait briefly, and retry joining. Notify your instructor if it persists. |
| **`Session paused by instructor.`** | `mode === 'paused'` freezes editing and running. | Wait for the instructor to resume the session (you can still listen/view Live Class). |
| **`Reconnecting…` badge shown** | WebSocket connection dropped while session is still live. | Check internet connection; do not close the tab — it will reconnect automatically. |
| **Screen share stopped mid-session** | `ended` event or `1500` ms `readyState` poll detects loss, emits `emitScreenShareStopped()`, and re-shows `shareGate`. | Click **Share my screen** again to unlock the workspace. |
| **No webcam/mic detected on Step 2** | `NotFoundError` / `OverconstrainedError` sets `pubVideo=false, camGranted=true` (non-blocking). | Click **Continue** to enter the room without that hardware device. |
| **Force-submit fails momentarily** | Auto-submit retries **once** on failure. | Wait a moment for the retry confirmation before closing the tab. |

---

## Page 3: Standalone Student Compiler (`/student/compiler`)

### 3.1 Route, Sidebar Path & Access

- **Route:** `/student/compiler`
- **Sidebar Path:** **Primary Navigation → Compiler**
- **Access:** Authenticated Students.
- **Implementation:** Thin 9-line wrapper rendering `<CompilerPlayground Shell={StudentShell} />` for standalone practice and code execution outside any live lab session.

### 3.2 Complete UI & Options Reference Table

| UI Element | Exact Behavior & Notes |
|---|---|
| **Wrapper Shell** | `StudentShell` (full student sidebar, top bar, and mobile navigation). |
| **Core Component** | Shared `CompilerPlayground` component (independent of live lab attendance, proctoring, or session timers). |
| **Source File Scope** | `frontend/app/student/compiler/page.tsx` delegates all editor, language selector, stdin, run, and output UI directly to `CompilerPlayground`. |

### 3.3 Detailed Step-by-Step "How to Use" Workflows

1. In the left sidebar, click **Compiler** (`/student/compiler`).
2. Use the embedded `CompilerPlayground` to select a language, write or paste practice code, provide optional input, and run it in the sandbox without joining a live lab or affecting session attendance/submission history.

### 3.4 Edge Cases, Guards & Troubleshooting Table

| Scenario | Cause / Note | Action |
|---|---|---|
| Code written here is not submitted to a lab | `/student/compiler` is a standalone scratchpad (`CompilerPlayground`) unconnected to any `[sessionId]`. | To submit graded lab work, open your active session via **Live Coding Lab** (`/student/live-lab`). |
| Compiler output shows error | Syntax/runtime error or sandbox timeout inside `CompilerPlayground`. | Review stderr/output, fix syntax or infinite loops, and re-run. |

---

## Page 4: Submissions History (`/student/submissions`)

### 4.1 Route, Sidebar Path & Access

- **Route:** `/student/submissions`
- **Sidebar Path:** Direct URL / page header link (sets `activePage="Submission"`; **not** listed in the primary `NAV_STUDENT` sidebar array in `StudentShell.tsx`).
- **Access:** Authenticated Students.
- **Header:** Title `My Submissions`, subtitle `Track your experiment submissions, rubric grades, and instructor feedback`.

### 4.2 Complete UI & Options Reference Table

| UI Element | Exact Label / Option Values | Default State | Behavior & Notes |
|---|---|---|---|
| **KPI Card 1** | `Experiments Attempted` (`{N} total attempts logged`) | Always visible | Count of unique experiments attempted and total submission attempts. |
| **KPI Card 2** | `Graded` (`{pendingCount} awaiting review` / `All attempts graded`) | Always visible | Count of graded experiments vs pending reviews. |
| **KPI Card 3** | `With Feedback` (`{N} inline code notes`) | Always visible | Count of submissions containing instructor feedback and inline line comments. |
| **KPI Card 4** | `Average Grade` (`Across {N} graded lab(s)` / `No grades posted yet`) | Always visible | Mean percentage score across graded labs. |
| **Search Input** | Placeholder: `"Search by experiment title or concept tag…"` + clear `X` button | Empty | Filters cards by experiment title or concept tags. |
| **Status Filter Pills** | `All`, `Graded`, `Pending`, `With Feedback` (each with count) | `All` | Filters submissions by grading/feedback state. |
| **Sort Dropdown** | `Sort: Most Recent` (`recent`), `Sort: Highest Score` (`highest`), `Sort: Lowest Score` (`lowest`) | `recent` | Sorts submission cards chronologically or by score. |
| **Empty State Reset** | `Reset filters` | Shown only when 0 matches | Clears search input and filter pills. |
| **Submission Card Metadata** | Title, attempts count, `Last: {date}`, tests badge (`X/Y Passed` or `No test run yet`) | Always visible | Core attempt summary. |
| **Card Badges** | `Manual Grade: X%`, `Instructor Feedback`, `X Inline Comment(s)` | Conditional | Indicates manual grading, written notes, and line-level code comments. |
| **Score Ring Pill (`ScoreRingPill`)** | `Excellent` (`≥90%`), `Strong` (`75–89%`), `Developing` (`50–74%`), `Needs Work` (`<50%`), or `Pending Review` | Per grade | Color-coded performance tier badge. |
| **Collapsed Preview** | Inline blockquote preview + concept chips | Shown when collapsed | Previews instructor feedback and concept tags before expanding. |
| **Pre-Lab Link** | `Open Pre-Lab` | Always visible | Links to `/student/pre-lab/{experiment_id}`. |
| **Expand Toggle** | `View Grade & Feedback` / `Hide Grade & Feedback` | Collapsed | Opens or closes the detailed rubric & code review panel. |
| **Expanded: Rubric Breakdown** | `Auto Tests`, `Manual / Report`, `Code Quality`, `Viva`, `Quiz` (only shown when `w > 0 \|\| score != null`) | Visible when expanded | Component-by-component weighted grade breakdown. |
| **Expanded: Grade Flags** | `Provisional — some components awaiting grade`; `Hint deduction: −X%` | Conditional | Explains incomplete rubric scoring or AI hint penalty deductions. |
| **Expanded: Written Feedback** | `Instructor Written Feedback` | Conditional | Full instructor narrative feedback for the submission. |
| **Expanded: Code Snapshot Viewer** | Multi-file tabs (when `>1` file), language badge, comment count, `Copy Code` / `Copied`, line-numbered code | Visible when snapshot exists | Renders `Instructor Comment · Line {N}` inline callout boxes directly beneath commented lines. |
| **Expanded: Fallback Comments List** | Inline comments list | Shown when no code snapshot exists | Ensures line comments remain readable even if a snapshot wasn't stored. |

**Truthful Scope Note — Downloadable Lab Record PDFs:**
Downloadable **Lab Record PDFs** are **not** located on `/student/submissions`. To view and download official Lab Record PDFs, navigate to **More → Certificates & Records** (`/student/certificates`), open the **Academic Lab Records** tab, and click **Open / Download Lab Record PDF**.

### 4.3 Detailed Step-by-Step "How to Use" Workflows

#### Workflow A: Filtering and Sorting Past Submissions
1. Open `/student/submissions`.
2. Review the 4 top KPI cards (**Experiments Attempted**, **Graded**, **With Feedback**, **Average Grade**).
3. Type an experiment title or concept tag into `"Search by experiment title or concept tag…"` (click `X` to clear).
4. Click a status filter pill: **All**, **Graded**, **Pending**, or **With Feedback**.
5. Select a sort order from the dropdown: **Sort: Most Recent**, **Sort: Highest Score**, or **Sort: Lowest Score**.

#### Workflow B: Inspecting Rubric Grades, Written Feedback & Inline Code Comments
1. Locate an experiment card and check its `ScoreRingPill` tier (`Excellent`, `Strong`, `Developing`, `Needs Work`, or `Pending Review`).
2. Click **View Grade & Feedback** to expand the card.
3. Under **Rubric Breakdown**, check scores for **Auto Tests**, **Manual / Report**, **Code Quality**, **Viva**, and **Quiz** (only components with weight `> 0` or a recorded score appear).
4. Check for any `Provisional — some components awaiting grade` or `Hint deduction: −X%` badges.
5. Read **Instructor Written Feedback**.
6. In the multi-file code viewer, switch file tabs if multiple files exist, scroll to see `Instructor Comment · Line {N}` callouts inline with your code, and click **Copy Code** (changes to **Copied**) if you want to reuse your snapshot.
7. Click **Hide Grade & Feedback** to collapse the card, or click **Open Pre-Lab** to revisit `/student/pre-lab/{experiment_id}`.

### 4.4 Edge Cases, Guards & Troubleshooting Table

| Scenario / Symptom | Cause / Guard | What to Do |
|---|---|---|
| Cannot find `Submissions` in the left sidebar | `/student/submissions` is not listed in `NAV_STUDENT` inside `StudentShell.tsx`. | Navigate directly to `/student/submissions` or use the page header link. |
| Where is the Lab Record PDF download button? | Lab Record PDFs are hosted on `/student/certificates`, not `/student/submissions`. | Open **More → Certificates & Records** (`/student/certificates`) → **Academic Lab Records** tab → **Open / Download Lab Record PDF**. |
| Grade shows `Provisional — some components awaiting grade` | One or more weighted rubric components (e.g., Manual / Report, Viva) have not been graded yet. | Check back after your instructor posts the remaining rubric scores. |
| No code snapshot displayed, only comment list | Submission lacks a stored source snapshot, so the page renders the fallback inline comments list. | Review the inline comments and note the referenced line numbers. |
| Card shows `No test run yet` | No automated sample/grading test execution was recorded on that attempt. | Re-run tests in the live lab or contact your instructor if grading is manual-only. |
| 0 cards visible after searching/filtering | Filters exclude all matching attempts. | Click **Reset filters** in the empty state. |

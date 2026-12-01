# Student Manual — Chapter 01: Dashboard, Subjects, Courses & Pre-Lab Workspace

This is your complete, page-by-page, click-by-click Student User Manual for navigating NexLab, reading your dashboard, managing enrolled subjects and grades, taking free courses, and completing every type of module inside the **Pre-Lab Learning Workspace**.

Every button label, tab, filter option, default value, modal, keyboard shortcut, countdown rule, and edge case below is documented directly from the live student UI.

### Pages Covered in This Chapter

| # | Route | Page Title / Purpose | Source File |
| :--- | :--- | :--- | :--- |
| 1 | `/student` | Student Root Redirect → `/student/dashboard` | `frontend/app/student/page.tsx` |
| 2 | *(All Student Routes)* | Student Portal Shell & Navigation (`StudentShell`) | `frontend/components/layout/StudentShell.tsx` |
| 3 | `/student/dashboard` | Student Dashboard | `frontend/app/student/dashboard/page.tsx` |
| 4 | `/student/subjects` | My Subjects & Grade Breakdown | `frontend/app/student/subjects/page.tsx` |
| 5 | `/student/subjects/[subjectId]` | Subject Detail Redirect Shim | `frontend/app/student/subjects/[subjectId]/page.tsx` |
| 6 | `/student/courses` | Free Courses & Virtual Labs | `frontend/app/student/courses/page.tsx` |
| 7 | `/student/courses/[courseId]` | Course Detail Wrapper (`CourseDetailPage`) | `frontend/app/student/courses/[courseId]/page.tsx` |
| 8 | `/student/courses/[courseId]/[exerciseId]` | Course Exercise Wrapper (`ExerciseWorkspace`) | `frontend/app/student/courses/[courseId]/[exerciseId]/page.tsx` |
| 9 | `/student/pre-lab` | Lab Content (Pre-Lab Listing) | `frontend/app/student/pre-lab/page.tsx` |
| 10 | `/student/pre-lab/[experimentId]` | Pre-Lab Learning Workspace (All 12 Module Types) | `frontend/app/student/pre-lab/[experimentId]/page.tsx` |

---

## Page 1: Student Root Redirect (`/student`)

### 1.1 Route, Sidebar Path & Access
- **Route:** `/student`
- **Access:** Authenticated student (`PortalAuthGuard requiredRole="student"`)
- **Behavior:** Server-side redirect directly to `/student/dashboard`.

### 1.2 Complete UI & Options Reference Table

| Element | Behavior |
| :--- | :--- |
| `StudentRootPage` | Immediately calls `redirect('/student/dashboard')`. No UI elements are rendered. |

### 1.3 Detailed Step-by-Step "How to Use" Workflows
1. Bookmark or navigate to `/student` or `/student/dashboard`. Both take you directly to your Student Dashboard.

### 1.4 Edge Cases, Guards & Troubleshooting Table

| Condition | What Happens | What to Do |
| :--- | :--- | :--- |
| Not signed in | Redirected to `/login` by `PortalAuthGuard`. | Sign in with your student credentials. |
| Signed in with another role | Blocked/redirected by `requiredRole="student"`. | Sign in using your student account. |

---

## Component 2: Student Portal Shell & Navigation (`StudentShell`)

### 2.1 Route, Sidebar Path & Access
- **Applies To:** Every `/student/*` page wrapped in `StudentShell`
- **Page Title Template:** `%s · Student | NexLab`
- **Loading Guard:** `PortalAuthGuard(requiredRole="student", loadingLabel="Loading student workspace…")`
- **Password Gate:** If `user?.must_change_password` is `true`, `<PasswordGate>` blocks the entire portal until you replace your temporary password.

### 2.2 Complete UI & Options Reference Table

#### Desktop Sidebar (Dual-Track Navigation)

| Section | Exact Label | Destination Route | Purpose |
| :--- | :--- | :--- | :--- |
| **Student** *(Academic Track)* | **Dashboard** | `/student/dashboard` | Daily overview, live labs, due exams, streaks, schedule. |
| | **Announcements** | `/student/announcements` | Instructor and institutional notices. |
| | **My Subjects** | `/student/subjects` | Enrolled subjects, experiments, exams, grade breakdowns. |
| | **My Exams** | `/student/exams` | Scheduled timed assessments. |
| | **Compiler** | `/student/compiler` | Standalone code sandbox. |
| | **Live Coding Lab** | `/student/live-lab` | Live instructor-led coding lab rooms. |
| **Practice** *(Self-Paced Track)* | **Practice Library** | `/student/practice` | Extra topic-based coding & practice problems. |
| | **Courses** | `/student/courses` | Free interactive simulation labs & guided courses. |
| | **Study Plans** | `/student/practice/study-plans` | Structured preparation plans. |
| | **Daily Challenge** | `/student/practice/daily` | Daily problem for streak progress. |
| | **Quests** | `/student/practice/quest` | Gamified milestones and streak quests. |
| **More** | **Performance Analytics** | `/student/analytics` | Concept mastery & analytics charts. |
| | **Leaderboard** | `/student/rankings` | Section rankings. |
| | **Certificates & Records** | `/student/certificates` | Certificates and academic records. |
| **Promo Card** | **Keep Learning** / **Go Further** | `/student/practice` | Subtitle: `Practice. Experiment. Build your future.` |
| **Bottom Group** | **Profile** | `/student/profile` | Student account settings. |
| | **Logout** | `/login` | Calls `authService.logout()`, clears session, redirects to `/login`. |

#### Header Bar & Mobile Controls (`max-width: 860px`)

| Control | Screen Size | Exact Label / Aria | Behavior |
| :--- | :--- | :--- | :--- |
| **Global Search** (`ShellSearchBox`) | Desktop | Placeholder: `"Search subjects, experiments, or sessions..."` | Searches across your coursework. |
| **Hamburger Menu** | Mobile (`<= 860px`) | `Open navigation drawer` | Opens slide-out sidebar drawer, locks body scroll; closes on **`Escape`** or route change. |
| **Mobile Search Toggle** | Mobile | Search icon button | Opens/closes collapsible mobile search drawer. |
| **Ask AI** Button | Mobile / Desktop | `Ask AI` (`nexlab:toggle-copilot`) | Opens `AgentChatPanel` (`roleOverride="student"`). **Hidden** when `hideAgent` is true, when `chrome={false}`, or on `/student/exams/*/take`. |
| **Notifications Bell** | All | `ShellNotifications` (`role="student"`) | Displays live student notifications. |
| **Profile Menu Chip** | All | `ShellProfileMenu` | Links to `/student/profile` and Sign Out. |
| **Mobile Bottom Tab Bar** | Mobile (`<= 860px`) | **Home** (`/student/dashboard`), **Subjects** (`/student/subjects`), **Practice** (`/student/practice`), **Exams** (`/student/exams`), **More** (`/student/more`) | **More** highlights when on Announcements, Compiler, Live Lab, Analytics, Rankings, Certificates, or Profile. |

### 2.3 Detailed Step-by-Step "How to Use" Workflows
1. **Switch Tracks:** Use the **Student** group for graded coursework and live labs; switch to **Practice** for free courses, daily challenges, and quests.
2. **Search Quickly:** Click the top search bar (`Search subjects, experiments, or sessions...`) on desktop, or tap the search icon on mobile, and type a keyword.
3. **Ask the AI Copilot:** Click **Ask AI** on any study page for help explaining concepts. (Automatically hidden during timed exams.)
4. **Sign Out Safely:** Click **Logout** at the bottom of the sidebar or **Sign Out** in the profile menu chip on shared computers.

### 2.4 Edge Cases, Guards & Troubleshooting Table

| Issue | Guard / Cause | What to Do |
| :--- | :--- | :--- |
| Blocked by **Password Gate** | `user.must_change_password === true` | Choose and save a new password to unlock the Student Portal. |
| **Ask AI** button missing | You are on `/student/exams/*/take` or an immersive fullscreen lab (`chrome={false}`) | Expected exam integrity behavior. Return to a regular learning page to use Ask AI. |
| Mobile drawer stays open or won't scroll | Drawer locks body scroll while open | Press **`Escape`** or tap any navigation item/backdrop to close it. |

---

## Page 3: Student Dashboard (`/student/dashboard`)

### 3.1 Route, Sidebar Path & Access
- **Route:** `/student/dashboard`
- **Sidebar Path:** **Student → Dashboard**
- **Access:** Authenticated student
- **Auto-Refresh & Live Updates:** Polls every **`25,000 ms`** (skips when the browser tab is hidden) and listens to Socket.IO events: `session_started`, `session_ended`, `new_notification`, `grade_published`, `new_announcement`.

### 3.2 Complete UI & Options Reference Table

| Section | Element / Card | Exact Labels / Behavior | Destination Link |
| :--- | :--- | :--- | :--- |
| **Urgent Announcement Banner** | Conditional top banner | Appears when an unread announcement has `priority === 'urgent'` or `'important'`. Truncates message at `130` characters. Button: **`View Notice →`**. | `/student/announcements` |
| **Row 1 — Hero Card** | Greeting | Time-of-day: **`Good morning,`**, **`Good afternoon,`**, or **`Good evening,`** + `studentDisplayName` + % of published lab experiments completed. | — |
| | Button 1 | **`Start Pre-Lab`** | `/student/pre-lab` |
| | Button 2 | **`Join Live Lab`** (pulsing dot when `activeSessions.length > 0`) or **`Lab Schedule`** | `/student/live-lab/<id>` or `/student/live-lab` |
| | Button 3 | **`View Submissions`** | `/student/submissions` |
| | Button 4 | **`Rankings`** | `/student/rankings` |
| | **Published Lab Completion** Ring | Circular SVG gauge (radius `38`): `overall_progress%` and `Avg grade N%`. | `/student/subjects` |
| **Row 2 — Metric Cards (4)** | **Subjects Enrolled** | Enrolled count + final submissions subtext. | `/student/subjects` |
| | **Best Rank Score** | Best rank score + `Rank #N in an enrolled section`. | `/student/rankings` |
| | **Unread Notifications** | Unread count. | `/student/announcements` |
| | **Daily Streak** | `<N> Day` / `<N> Days`. | `/student/practice/quest` |
| **Row 3 — My Sessions** | Header link | **`View all`** | `/student/live-lab` |
| | Status Tabs (3) | **`Upcoming`**, **`Active`**, **`Completed`** (shows up to **4** session cards per tab). | `Active` → `/student/live-lab/<id>`; `Upcoming` (`scheduled`) → `/student/pre-lab/<experiment_id>` (or `/student/pre-lab`); `Completed` (`ended`) → `/student/submissions` |
| **Row 3 — Concept Snapshot** | Header link | **`View Analytics`** | `/student/analytics` |
| | Tabs (2) | **`Strongest Concepts`** (green gradient bars) / **`Needs Attention`** (amber-to-red gradient bars). | Clicking any bar → `/student/practice?topic=<concept>` |
| **Row 3 — Today / Schedule** | 7-day Week Strip | Sun–Sat calendar strip with purple indicator dot on days with sessions. Empty day shows **`Browse Practice Library`** button. | Filters `sessionsOnSelectedDay` |
| **Row 3.5 — Upcoming Exams** | Conditional section | Shown only when `activeExams.length > 0`. Each card displays type badge (`MCQ` / `Coding` / `Mixed`), state badge (`In Progress` / `Open Now` / `Upcoming`), duration (`min`), question count (`Qs`), `Pass: N%`, due/open time, `attempts_used/max_attempts`, and optional `Best: N%` bar. | `/student/exams/<examId>` |
| **Row 4 — Bottom Row** | **Quick Actions** (5 tiles) | **`Open Compiler`**, **`Practice Library`**, **`My Subjects`**, **`Daily Challenge`**, **`View Progress`** | Respective routes |
| | **Set Your Next Goal** Card | Button: **`Explore Experiments`** | `/student/subjects` |

### 3.3 Detailed Step-by-Step "How to Use" Workflows
1. **Check Urgent Notices First:** If a banner appears at the top, click **`View Notice →`** to read the full announcement.
2. **Join an Active Live Lab:** Look for the pulsing dot on **`Join Live Lab`** in the hero card, OR click the **`Active`** tab under **My Sessions** and click the session card.
3. **Prepare for an Upcoming Lab:** Under **My Sessions → `Upcoming`**, click any scheduled lab card to jump straight into its Pre-Lab Workspace (`/student/pre-lab/<experimentId>`).
4. **Practice Weak Concepts:** Under **Concept Snapshot**, select **`Needs Attention`**, then click any amber/red concept bar to open targeted practice at `/student/practice?topic=<concept>`.
5. **Check Your Week:** Click any day on the Sun–Sat **Today / Schedule** strip (look for the purple dot) to view that day's sessions.
6. **Start a Due Exam:** In **Upcoming Exams**, verify remaining attempts and `Pass: N%`, then click the card to open `/student/exams/<examId>`.

### 3.4 Edge Cases, Guards & Troubleshooting Table

| Behavior / Edge Case | Explanation | What to Do |
| :--- | :--- | :--- |
| Dashboard stops updating while in another tab | Polling pauses automatically when the tab is hidden (`25s` interval). | Switch back to the dashboard tab to resume live updates. |
| **Upcoming Exams** section not visible | Rendered only when `activeExams.length > 0`. | Check **My Exams** (`/student/exams`) for past or archived exams. |
| More than 4 sessions exist in a tab | **My Sessions** caps display at 4 cards per tab. | Click **`View all`** to open the full list at `/student/live-lab`. |

---

## Page 4: My Subjects & Grade Breakdown (`/student/subjects`)

### 4.1 Route, Sidebar Path & Access
- **Route:** `/student/subjects` (optional query param `?subject=<subjectId>` auto-expands that subject)
- **Sidebar Path:** **Student → My Subjects**
- **Access:** Authenticated student

### 4.2 Complete UI & Options Reference Table

| Section | Control / Element | Exact Labels / Option Values | Default / Behavior |
| :--- | :--- | :--- | :--- |
| **Top Hero Banner** | Title + 3 KPI pills | **`My Subjects`**, **`Enrolled`**, **`Avg Progress`**, **`Completed Labs`** | Summarizes all enrolled courses. |
| **Status Filters** | Filter pills | **`All Subjects`**, **`In Progress`**, **`Completed`**, **`Not Started`** | Default: **`All Subjects`**. |
| **View Mode Toggle** | Toggle buttons | **`Grid`** / **`List`** | Switches subject card layout. |
| **Sort Dropdown** | **`Sort by:`** | **`Recent`**, **`Subject Name`**, **`Highest Progress`** | Reorders subject cards. |
| **Subject Card** | Collapsed actions | **`View Experiments`** button (expands drawer); **Award icon** button (opens Grade Breakdown modal directly). | Drawer collapses via **`Show Less`**. |
| **Expanded Drawer** | Header | **`Assessments & Labs (N)`** + **`View Grade Breakdown`** button | Lists all experiments and timed exams for that subject. |
| | Regular Lab Item | Title, aim/problem statement, up to **4 concept tags**, status pill (`Completed (score%)`, `In Progress`, `Closed`, `Not Started`), button **`Open Lab`**. | Opens `/student/pre-lab/<exp.id>`. |
| | Timed Exam Item (`delivery_mode === 'exam'`) | Badge **`TIMED EXAM • <weightage> PTS`**, button **`Take Exam`** / **`View Result`** (→ `/student/exams/<exp.id>`), or disabled **`Closed`**. | Routes to exam portal instead of pre-lab. |
| **Grade Breakdown Modal** | 3 KPI Cards | **`Earned Score`**, **`Total Possible`**, **`Course Ceiling`** (in Marks) | Triggered by **`View Grade Breakdown`** or the Award icon button. |
| | Breakdown Table | Columns: **`Assessment`**, **`Type`** (`Exam` / `Lab`), **`Raw Score`** (`/ grade_scale`), **`Weighted Score`** (`+N pts`) | Closes on backdrop click or **`Escape`**. |

### 4.3 Detailed Step-by-Step "How to Use" Workflows
1. **Filter & Sort Subjects:** Use **`All Subjects` / `In Progress` / `Completed` / `Not Started`**, toggle **`Grid` / `List`**, and choose **`Sort by:`** (`Recent`, `Subject Name`, `Highest Progress`).
2. **Open a Lab Experiment:** Click **`View Experiments`** on a subject card, find the lab under **`Assessments & Labs (N)`**, and click **`Open Lab`**.
3. **Take a Timed Exam:** Look for the **`TIMED EXAM • <weightage> PTS`** badge inside the drawer and click **`Take Exam`** (or **`View Result`** after completion).
4. **Inspect Your Course Marks:** Click the **Award icon** on a collapsed card (or **`View Grade Breakdown`** inside the expanded drawer) to review `Earned Score`, `Total Possible`, `Course Ceiling`, and weighted scores per item. Press **`Escape`** to close.

### 4.4 Edge Cases, Guards & Troubleshooting Table

| Condition | Behavior | What to Do |
| :--- | :--- | :--- |
| Exam button says **`Closed`** and is disabled | Submission window is closed. | Contact your instructor if you have an approved extension. |
| Grade Breakdown modal won't close | Keyboard focus or click missed backdrop | Click outside the white modal card or press **`Escape`**. |

---

## Page 5: Subject Detail Redirect (`/student/subjects/[subjectId]`)

### 5.1 Route, Sidebar Path & Access
- **Route:** `/student/subjects/[subjectId]`
- **Access:** Authenticated student (`StudentShell activePage="My Subjects"`)

### 5.2 Complete UI & Options Reference Table

| Element | Exact Label / Behavior |
| :--- | :--- |
| **Redirect Status Card** | Spinner + text: **`Opening subject experiments…`**. Calls `router.replace('/student/subjects?subject=' + encodeURIComponent(id))` (or `/student/subjects` if no ID). |

### 5.3 Detailed Step-by-Step "How to Use" Workflows
1. Follow any shared subject link (`/student/subjects/<id>`). NexLab automatically redirects you to `/student/subjects?subject=<id>` with that subject drawer already expanded.

### 5.4 Edge Cases, Guards & Troubleshooting Table

| Issue | Cause | What to Do |
| :--- | :--- | :--- |
| Brief spinner screen | Client-side redirect to `/student/subjects?subject=<id>` | Wait a moment; if stuck, navigate directly to `/student/subjects`. |

---

## Page 6: Free Courses & Virtual Labs (`/student/courses`)

### 6.1 Route, Sidebar Path & Access
- **Route:** `/student/courses`
- **Sidebar Path:** **Practice → Courses**
- **Document Title:** `Free Courses & Virtual Labs | NexLab`
- **Subtitle:** *"Interactive simulation labs and practice courses — free forever, on top of your regular curriculum"*
- **Access:** Authenticated student

### 6.2 Complete UI & Options Reference Table

| Element | Exact Labels / Format | Behavior |
| :--- | :--- | :--- |
| **XP Summary Strip** | `<N> courses available` · `<N> experiment(s) completed` · `<N> XP earned` | Shown once loading finishes. |
| **Course Card** | Gradient icon, difficulty badge (`beginner` / `intermediate` / `advanced`), `title`, `description`, up to **3 tags**, `<N> experiments`, `<N> XP earned`, progress bar (`<solved>/<exercise_count> done`), button **`Start Course`** (if `solved === 0`) or **`Continue Course`** (if `solved > 0`). | Clicking anywhere on the card navigates to `/student/courses/<course.slug>`. |
| **Empty State** | **`No courses published yet`** — *"New guided courses will appear here as soon as your institution publishes them."* | Shown when `courses.length === 0`. |
| **Footnote** | *"Coding & MCQ courses run in the built-in editor · Simulation labs open as interactive experiments — progress counts toward your XP and leaderboard."* | Shown when courses exist. |

### 6.3 Detailed Step-by-Step "How to Use" Workflows
1. Open **Practice → Courses** (`/student/courses`).
2. Check your total XP and completed experiments in the top XP summary strip.
3. Review a course card's difficulty badge (`beginner` / `intermediate` / `advanced`) and tags.
4. Click **`Start Course`** (or **`Continue Course`**) to enter `/student/courses/<course.slug>`.

### 6.4 Edge Cases, Guards & Troubleshooting Table

| Issue | Cause | What to Do |
| :--- | :--- | :--- |
| `⚠️ <error>` banner | `platformUserService.listCourses()` failed | Check connectivity and refresh the page. |
| Course progress says `0/N done` after reload | `getProgress()` returned empty or no exercises solved yet | Complete an exercise inside the course and refresh `/student/courses`. |

---

## Pages 7 & 8: Course Detail & Exercise Workspace (`/student/courses/[courseId]` & `/student/courses/[courseId]/[exerciseId]`)

### 7.1 Routes, Sidebar Path & Access
- **Course Detail Route:** `/student/courses/[courseId]` — wraps shared `<CourseDetailPage courseId={courseId} basePath="/student/courses" />` inside `StudentShell(activePage="Courses")`.
- **Exercise Route:** `/student/courses/[courseId]/[exerciseId]` — wraps shared `<ExerciseWorkspace courseId={courseId} exerciseId={exerciseId} basePath="/student/courses" />` inside `StudentShell(activePage="Courses")`.
- **Access:** Authenticated student

### 7.2 Complete UI & Options Reference Table

| Route | Component Rendered | Key Props Passed |
| :--- | :--- | :--- |
| `/student/courses/[courseId]` | `CourseDetailPage` | `courseId`, `basePath="/student/courses"` |
| `/student/courses/[courseId]/[exerciseId]` | `ExerciseWorkspace` | `courseId`, `exerciseId`, `basePath="/student/courses"` |

### 7.3 Detailed Step-by-Step "How to Use" Workflows
1. From `/student/courses`, click a course card to open `/student/courses/<courseId>` and view its exercise list.
2. Click any exercise to open `/student/courses/<courseId>/<exerciseId>` in the built-in `ExerciseWorkspace` (all back-links stay inside `/student/courses`).

### 7.4 Edge Cases, Guards & Troubleshooting Table

| Issue | Cause | What to Do |
| :--- | :--- | :--- |
| 404 or missing course/exercise | Invalid `courseId`/`slug` or unpublished course | Return to `/student/courses` and select a published course. |

---

## Page 9: Lab Content / Pre-Lab Listing (`/student/pre-lab`)

### 9.1 Route, Sidebar Path & Access
- **Route:** `/student/pre-lab`
- **Page Title:** **`Lab Content`** (`activePage="Pre-Lab Prep"`)
- **Subtitle:** *"Recommended preparation before your live lab — work through theory, media, and checks at your own pace"*
- **Access:** Authenticated student

### 9.2 Complete UI & Options Reference Table

| Element | Exact Labels / Behavior |
| :--- | :--- |
| **Filtering Rule** | Loads all enrolled subjects' experiments, **excludes exams** (`kind === 'exam' || delivery_mode === 'exam'`). |
| **Timeout Guard** | Every request (`getSubjects`, `getExperiments`, `getPreLabContent`) has a **`12,000 ms` (`12s`) timeout**. A `404` on pre-lab content gracefully returns empty modules (`0%`). |
| **Experiment Card** | Flask icon (green if 100% done, purple otherwise), status badge (**`Completed`** at `100%` with `modules.length > 0`, **`In Progress`** when `> 0%`, **`Not Started`** at `0%`), title, `<subject_name> · Exp #<exp_number>`, progress bar (green when completed, purple otherwise), `<pct>% complete · <N> modules`, and up to **8 numbered step dots** (checkmark when completed, hover tooltip shows module title). |
| **Click Action** | Clicking any card opens `/student/pre-lab/<it.id>`. |
| **Empty State** | *"No published experiments found for your enrolled subjects yet."* |

### 9.3 Detailed Step-by-Step "How to Use" Workflows
1. Click **`Start Pre-Lab`** on the Dashboard (or open `/student/pre-lab`).
2. Scan the numbered step dots on each card to see which modules are already checked off.
3. Click any experiment card to launch `/student/pre-lab/<experimentId>`.

### 9.4 Edge Cases, Guards & Troubleshooting Table

| Error / Symptom | Cause | What to Do |
| :--- | :--- | :--- |
| `Loading subjects timed out` / `Loading experiments timed out` | Request exceeded `12,000 ms` | Check internet connectivity and refresh `/student/pre-lab`. |
| Exam does not appear on this page | Intentional filter excludes `kind === 'exam'` and `delivery_mode === 'exam'` | Open **My Exams** (`/student/exams`) or **My Subjects** (`/student/subjects`). |
| Card shows `0% complete · 0 modules` | Instructor has not published pre-lab modules yet (404 returns empty list) | Check back closer to your lab session or ask your instructor. |

---

## Page 10: Pre-Lab Learning Workspace (`/student/pre-lab/[experimentId]`)

### 10.1 Route, Sidebar Path & Access
- **Route:** `/student/pre-lab/[experimentId]`
- **Access:** Authenticated student
- **Live Socket.IO Updates:** Listens to `onQuizLaunched` and `onPageLaunched` to auto-reload modules when an instructor pushes live content during class.

### 10.2 Complete UI & Options Reference Table

#### Workspace Chrome, Tabs, Modals & Footer

| Element | Exact Labels / Behavior |
| :--- | :--- |
| **Top Bar** | **`Back to <subject_name>`** button · Breadcrumbs (`My Subjects > <subject_name> > <experiment_title>`) · **`Lab Guide`** button · **`Fullscreen` / `Exit Fullscreen`** toggle (`Escape` exits fullscreen). |
| **Hero Summary Card** | Experiment icon, title, aim/problem statement, concept tags, circular progress ring (`doneCount / modules.length` **`Modules Completed`**). |
| **Horizontal Page Tabs** | Uses instructor-authored `pages` if present; otherwise falls back to **4 default phases**: **`1 Introduction`** (`text`, `theory`, `markdown`, `reading`, `video`, `pdf`, `image`, `link`), **`2 Code Example`** (`code`, `html`, and `.html` files), **`3 Practice`** (`assign`), **`4 Assessment`** (`quiz`, `viva`). |
| **Left Timeline Panel** | Collapsible **`Modules · X/Y done`** list with active/done node markers and clickable module cards. Below: **`Module notes`** / **`Edit My Module Notes`** button opening **`My Experiment Notes`** modal (auto-saved to browser `localStorage` under `prelab_notes_<experimentId>`). |
| **Content Viewer Top Bar** | Module type badge, **`Completed`** / **`In Progress`** pill, **`Previous Module`** & **`Next Module`** chevron buttons. |
| **Empty Module State** | If `activeTabModules.length === 0`: *"This content is not yet released by your instructor."* Otherwise: *"Select a module to begin"*. |
| **Instructor Grade & Feedback Card** | Shown when `manual_feedback`, `manual_grade`, `inline_comments`, or `final_grade` exists. Shows **`Final: N%`** (`(Provisional)` if provisional), inline comment count, and **`View Rubric & Comments`** / **`Hide Breakdown`** toggle revealing weighted rubric tiles (**`Auto Tests`**, **`Manual / Report`**, **`Code Quality`**, **`Viva`**, **`Quiz`**), **`Instructor Note`**, and **`Inline Code Comments`** (`file_name:line_number`). |
| **Bottom Action Footer** | **`Previous`** button + **`Mark as Complete & Continue`** (compact mobile label: **`Complete & Next`**). Automatically switches label to **`Next Module`** when the module is already completed or is a graded type (`quiz`, `assign`, `viva`). |
| **`Lab Experiment Guide` Modal** | Shows **`Experiment Objective:`** (`aim` / `problem_statement`), a 4-step checklist (*1. Introduction & Study Notes → 2. Code Example → 3. Practice task/quiz → 4. Join Live Lab anytime*), and **`Close Guide`** button. |
| **`My Experiment Notes` Modal** | Subtitle: *"Jot down takeaways, questions, or key algorithms. These notes are saved locally to your browser."* Textarea (`Write your study notes here...`) and **`Save & Close`** button. |

#### Complete Reference of All 12 Module Types

| # | Type Value(s) | Exact UI Controls, Labels & Behavior |
| :--- | :--- | :--- |
| 1 | `text` / `theory` | Sanitized HTML article (`proseBody`) rendered with `DOMPurify`. |
| 2 | `markdown` / `reading` | Rendered Markdown article (`safeMd`). |
| 3 | `html` | Sandboxed live iframe (`sandbox="allow-scripts"`) with **`Live Simulation`** badge, **`View Source`** / **`Live Simulation`** toggle (when inline HTML exists), **`Fullscreen`** button, and **Simulation Tip** callout. |
| 4 | `file` | Shows attached filename; auto-renders inline preview for **`.html`/`.htm`** (`sandbox="allow-scripts"` iframe + **`Fullscreen`** + **`Download`**), **`.pdf`** (`sandbox=""` iframe), and **images** (`png`/`jpg`/`jpeg`/`webp`/`gif`). Always displays a file card with kind badge (`DOCUMENT` fallback), **`Open`** (new tab), and **`Download File`**. |
| 5 | `code` / `code_example` | Dark syntax box with language badge (`PYTHON` fallback) and **`Copy`** / **`Copied!`** button. If `runnable` is true: **`Standard Input (stdin, optional)`** textarea, **`Run Code`** button (`Running on server…`), and output box showing `Execution Output · <status> · <time_ms> ms`, `stdout`, `stderr` (red), or `(no output)`. |
| 6 | `assign` | Optional deadline banner (**`Due <date>`** or **`Submission closed`**, `useServerCountdown` pill). **`Task Instructions`** callout + language pill + restored prior submission summary (`Previous submission restored · Best score: N% (passed/total tests)`). **`Assignment Code Editor (<language>)`** where **`Tab` inserts 2 spaces**. Button: **`Submit & Grade Code`** (`Testing Code…` / disabled **`Deadline Passed`**). Output box shows `Result: PASSED / TESTS FAILED · Score: X% · Best: Y% (passed/total tests · Attempt #N)` and per-test cards (`Test #N (Hidden)` omits Input/Expected/Actual/Error). |
| 7 | `quiz` | Header shows **`answered/total answered`** badge and **`Pass Mark ≥ N%`** (default **`70%`**). Optional countdown banner: **`Time remaining · N min limit · auto-submits at 0:00`** (switches to **`Time's up — submitting your answers…`** when expired). If unloaded: **`Begin Assessment Quiz`** button. Questions display lettered option buttons (`A`–`F`), per-question feedback boxes (`Correct` / `Incorrect · Correct answer: X — explanation`), **`Submit Quiz Answers`** button (`Evaluating…`; disabled while submitting or 0 answers selected), and score callout (`Score: N% — PASSED! / TRY AGAIN`, plus timeout notice if `result.timed_out`). |
| 8 | `viva` | **`Interactive AI Oral Viva`** callout (default **`Pass Mark ≥ 70%`**). Numbered cards (`Q1`, `Q2`, …) with textarea (`Type your detailed viva explanation here...`). Per-question feedback box shows **`AI Score: X%` or `X/10`** + feedback text. **`Submit Viva Responses`** button (`Evaluating with AI…`; disabled until **all** questions have non-empty text). Summary callout shows `Viva Score: X% (Best: Y%, Attempt #N) — PASSED! / TRY AGAIN`. |
| 9 | `video` | Direct video files render native `<video controls preload="metadata">`. YouTube/Vimeo links render sandboxed `<iframe>` (`allow-scripts allow-same-origin allow-popups allow-presentation`, `allowFullScreen`). Other embeds omit `allow-same-origin`. |
| 10 | `pdf` | Embedded read-only `<iframe>` (`sandbox=""`) plus **`Open in New Tab`** button. |
| 11 | `image` | Full-width image preview box (`imagePreviewBox`) with optional caption text. |
| 12 | `link` | Reference card showing title (`label`), description (fallback: *"External resource and reference reading."*), and **`Open Resource`** external link button. |

### 10.3 Detailed Step-by-Step "How to Use" Workflows

#### Workflow A: Read, Complete & Track a Pre-Lab Experiment
1. Open `/student/pre-lab/<experimentId>`.
2. Click **`Lab Guide`** in the top bar to review the objective and 4-step checklist, then click **`Close Guide`**.
3. Work left-to-right across the horizontal **Page Tabs** (`1 Introduction` → `2 Code Example` → `3 Practice` → `4 Assessment`, or your instructor's custom pages).
4. Click **`Mark as Complete & Continue`** (or **`Complete & Next`** on small screens) at the bottom of each reading/media/simulation/code module to record progress and advance.

#### Workflow B: Take a Server-Timed Pre-Lab Quiz
1. Open the **Quiz** module (`quiz`).
2. Click **`Begin Assessment Quiz`** if questions are not already loaded.
3. Watch the **`Time remaining · N min limit · auto-submits at 0:00`** banner and the **`answered/total answered`** badge.
4. Click one lettered option (`A`–`F`) for each question.
5. Click **`Submit Quiz Answers`** before `0:00` (if the timer expires, NexLab automatically submits your selected answers).
6. Review your **`Score: N% — PASSED! / TRY AGAIN`** banner and the green/red explanation box beneath each question.

#### Workflow C: Submit a Hands-On Coding Assignment (`assign`)
1. Open the **Assignment** module (`assign`) and check the due-date banner.
2. Read **`Task Instructions`** and the language badge.
3. Write your solution in **`Assignment Code Editor`** (**`Tab`** inserts 2 spaces; previous submissions restore automatically).
4. Click **`Submit & Grade Code`**.
5. Expand and inspect each **`Test #N`** card (`PASS` / `FAIL`, Input/Expected/Actual/Error for non-hidden tests).

#### Workflow D: Complete an AI Oral Viva (`viva`)
1. Open the **Viva** module (`viva`) and note the **`Pass Mark ≥ N%`**.
2. Type a thorough explanation inside **every** numbered box (`Q1`, `Q2`, …).
3. Click **`Submit Viva Responses`** once all boxes have text.
4. Review per-question **`AI Score`** feedback and your `Best:` score. Re-submit if you want to improve your score.

#### Workflow E: Keep Personal Notes & Review Instructor Feedback
1. Click **`Edit My Module Notes`** (or **`Module notes`**) in the left timeline panel.
2. Type your notes and click **`Save & Close`** (auto-saved to browser `localStorage`).
3. When graded, click **`View Rubric & Comments`** on the **Instructor Grade & Feedback** banner to see weighted rubric tiles, the **Instructor Note**, and **Inline Code Comments** pinned to `file_name:line_number`.

### 10.4 Edge Cases, Guards & Troubleshooting Table

| Issue / Message | Cause / Guard | What to Do |
| :--- | :--- | :--- |
| **`Submit Quiz Answers`** is disabled | `0` questions answered or evaluation already running (`Evaluating…`) | Select at least one option and wait for any active submission to finish. |
| Quiz says *"Submitted after the N minute time limit."* | Server-synced timer hit `0:00` and auto-submitted | Review your feedback; contact your instructor if a network outage interrupted your attempt. |
| **`Submit & Grade Code`** shows **`Deadline Passed`** | `assignClosed` is true on the server clock | New submissions are locked. Ask your instructor if you have an extension. |
| **`Submit Viva Responses`** is disabled | At least one viva prompt textarea is blank | Fill in every numbered question (`Q1`, `Q2`, …) before submitting. |
| Hidden test shows `Test #N (Hidden)` with no Input/Expected/Actual | Intentional anti-gaming guard | Verify edge cases against the task instructions instead of relying on test output. |
| **`My Experiment Notes`** disappeared | Notes are stored locally in `localStorage` (`prelab_notes_<experimentId>`) | Open the same browser/device you wrote them on, or back up critical notes externally. |
| *"This content is not yet released by your instructor."* | Active page tab has no released modules yet | Wait for the instructor to release the page (it refreshes automatically during live sessions). |
| PDF/video/simulation is blank or missing URL | Browser blocker, slow network, or unconfigured URL | Use **`Open in New Tab`** for PDFs, **`Open`** / **`Download File`** for attachments, or notify your instructor of a missing URL. |
| Bottom button says **`Next Module`** instead of **`Mark as Complete & Continue`** | Module is already completed or is a graded type (`quiz`, `assign`, `viva`) | Graded modules mark complete when submitted/passed rather than via a manual checkbox. |

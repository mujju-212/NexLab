# Individual Learner Manual — Chapter 01: Practice Dashboard, Courses, Exercises, Library, Daily Challenges, Quests & Study Plans

This chapter is the complete, page-by-page, option-by-option operational reference for the core learning and practice pages inside the **Individual Learner Portal** (`IndividualShell`).

| Page | Canonical Route | Legacy / Alias Route | Primary Component |
| :--- | :--- | :--- | :--- |
| **Practice Dashboard** | `/practice/dashboard` | — | `frontend/app/practice/dashboard/page.tsx` |
| **Courses Catalog** | `/practice` | — | `frontend/app/practice/page.tsx` |
| **Course Detail** | `/practice/[courseId]` | — | `CourseDetailPage` |
| **Exercise Workspace** | `/practice/[courseId]/[exerciseId]` | — | `ExerciseWorkspace` + `PlatformLessonBlocks` |
| **Practice Library** | `/practice/library` | `/practice/library?tab=plans` | `PracticeLibraryPage` |
| **Problem Solver** | `/practice/library/[slug]` | — | `ProblemSolverPage` |
| **Daily Challenge** | `/practice/library/daily` | `/practice/daily` (redirects to `/practice/library/daily`) | `DailyChallengePage` |
| **Quests & XP** | `/practice/library/quest` | `/practice/quest` (redirects to `/practice/library/quest`) | `QuestPage` |
| **Study Plans** | `/practice/library/study-plans` (redirects to `/practice/library?tab=plans`) | `/practice/library/study-plans/[slug]` | `StudyPlanDetailPage` |

---

## 1. Practice Dashboard (`/practice/dashboard`)

### 1.1 Route, Sidebar Path & Access

- **Route:** `/practice/dashboard`
- **Sidebar Path:** `IndividualShell` → **Dashboard** (`activePage="Dashboard"`).
- **Access Guard:** Authenticated `platform_user` only. Checks `csrf_access_token` / `access_token` cookie or `localStorage.access_token`; redirects unauthenticated visitors to `/login`.
- **Loading & Refresh:** Unlocks above-the-fold UI from critical calls (`getProgress`, `listCourses`, `/practice/quest/stats`), then streams secondary enrichment (`recommended`, `getPlatformOverview`, `aiMeter`, `/platform-user/announcements`, `/practice/problems?all=1`, `/practice/daily`, `getPlans`) without blocking first paint.

### 1.2 Complete UI & Options Reference

| Section / Widget | Exact Labels / Values | Interactive Controls / Targets | Behavior |
| :--- | :--- | :--- | :--- |
| **Announcement Banner** | Displays `activeAnnouncement.title` & `message` (`role="status"`) | `X` button (`aria-label="Dismiss announcement"`) | Dismissal persists in `sessionStorage` under key `nexlab_dismissed_announcements`. |
| **Hero Banner** | Kicker: `NexLab Practice Hub` · Title: `Welcome, <firstName> 👋` (if `totalXp === 0 && totalSolved === 0`) else `Welcome back, <firstName> 👋` · Subtitle + 3D illustration (`/student_hero_3d.jpg`) | Plan pill (`Pro Plan` or `Free Plan · Upgrade` → `/practice/profile?tab=billing`) · AI Quota pill (`<used> / <limit> AI calls today` → `/practice/profile?tab=billing`) · CTAs: **`Continue`** (when enrolled in ≥1 course, routes to top XP course) or **`Start Learning`** (`/practice`), **`Daily Challenge`** (`/practice/library/daily`), **`Courses`** (`/practice`), **`Playground`** (`/practice/playground`) | Pro detection checks plan key in `['pro', 'individual_pro', 'individual_ultra', 'ultra']` or `limit > 25`. |
| **Level & XP Progress Ring** | Kicker: `XP Progress` · Title: `Level <N>` · Badge: `<levelName>` · Center: `<pct>%` (`to Lv.<N+1>` or `Max Lv.`) · Footer: `<xpInBand> / <xpSpan> XP in Lv.<N> · <xpRemaining> to Lv.<N+1>` + **`<streakDays>d streak`** | Clicking entire card navigates to `/practice/library/quest` | Fallback XP bands when overview hasn't loaded: Lv 1 `Newcomer` (0), Lv 2 `Explorer` (100), Lv 3 `Builder` (300), Lv 4 `Solver` (700), Lv 5 `Architect` (1,500), Lv 6 `Master` (3,000). |
| **Onboarding Strip** | Shown only when `totalSolved === 0` (`aria-label="Start here"`): `Start here` | **`Try Daily Challenge`** (`/practice/library/daily`), **`Explore Courses`** (`/practice`) | Guides brand-new learners to their first solve. |
| **4 KPI Cards** | 1. **`Total XP`** (`Level <N> · View quests →` → `/practice/library/quest`)<br>2. **`Problems Solved`** (`Across library & courses →` → `/practice/library`)<br>3. **`Courses in Progress`** (`<N> available · <pct>% done` → `/practice`)<br>4. **`Practice Library`** (`<libraryTotal>` or `Open`, `DSA, SQL & study plans →` → `/practice/library`) | All 4 cards are clickable keyboard-accessible navigation buttons | Summarizes learner standing across courses and library. |
| **Daily Challenge Spotlight** | Label: `Daily Challenge Spotlight` · Badge: `Completed Today ✓` or `+<xp_reward> XP` (default `15`) · Title + Difficulty | **`Solve Daily Challenge`** / **`Review Solution`** (`/practice/library/<slug>`), **`Calendar`** (`/practice/library/daily`) | Shown when `/practice/daily` returns a challenge. |
| **Structured Study Plans** | Label: `Structured Study Plans` · Shows up to 3 plans with `<solved>/<total>` or `difficulty_mix` / `Open` | **`View all →`** (`/practice/library/study-plans`), each plan card (`/practice/library/study-plans/<slug>`) | Quick launch into active roadmaps. |
| **Recommended Next** | Subtitle: `Curated coding problems matched to your current practice track` · Shows up to 4 cards (difficulty badge, title, description, up to 2 tags, acceptance %, solves count) | Difficulty tabs (`role="tablist"`): **`All`**, **`Easy`**, **`Medium`**, **`Hard`** · **`Refresh recommendations`** button · **`View Library →`** (`/practice/library`) | Clicking any card opens `/practice/library/<slug>`. |
| **Learning Progress** | Subtitle: `Topic mastery across solved exercises` · Up to 5 topic rows (`<solved> / <attempted>`) | **`View Progress →`** (`/practice/progress`) · Each topic row opens `/practice/library?topic=<topic>` | Color-coded mastery progress bars. |
| **Recent Activity** | Subtitle: `Your latest submissions and XP gains` · Up to 4 recent records (`+<xp> XP` or `Attempted`) | **`View All →`** (`/practice/progress?tab=activity`) · Each item opens `/practice/<courseSlug>/<exerciseId>` | Shows latest course/exercise attempts and solves. |
| **Your Enrolled Courses** | Shown only when `courseEntries.length > 0` · Cards with title, `<solved>/<total>` badge, description, progress bar % | **`Browse All →`** (`/practice`) · Clicking a card opens `/practice/<slug>` | Quick resume for active courses. |

### 1.3 Step-by-Step "How to Use" Workflows

#### Workflow 1: Check Your Daily Standing, Streak & AI Allowance
1. Open **`/practice/dashboard`**.
2. Review the top-right **XP Progress** ring to see your current level, XP remaining to next level, and **`<N>d streak`**.
3. Check the hero badge row for your active plan (**`Pro Plan`** / **`Free Plan · Upgrade`**) and daily AI meter (**`<used> / <limit> AI calls today`**). Click either pill to open **`/practice/profile?tab=billing`**.
4. Dismiss any announcement banner using the top-right **`X`** icon if no longer needed.

#### Workflow 2: Resume Learning or Tackle Today's Challenge
1. Click **`Continue`** (enrolled learners) to jump straight into your highest-XP active course, or **`Start Learning`** (new learners) to browse courses.
2. To keep your streak alive, click **`Solve Daily Challenge`** inside the **Daily Challenge Spotlight** card (or **`Calendar`** to inspect past days).
3. In **Recommended Next**, switch between **`All`**, **`Easy`**, **`Medium`**, and **`Hard`** pills, click the refresh icon if needed, and click any problem card to open the solver.

### 1.4 Edge Cases, Guards & Troubleshooting

| Scenario / Symptom | Cause | Resolution / Guard |
| :--- | :--- | :--- |
| Red error banner: `Could not load your latest practice progress. Check your connection and retry.` | All three critical requests (`getProgress`, `listCourses`, `/practice/quest/stats`) failed. | Click **`Retry`** in the banner. |
| `Welcome, <name>` instead of `Welcome back, <name>` | Both `totalXp` and `totalSolved` are `0`. | Expected onboarding copy; solving any exercise or problem updates it. |
| Empty **Recommended Next** for a difficulty pill | Current 8-item recommendation slice contains no problems of that difficulty. | Click **`Show all difficulties →`** or **`View Library →`**. |
| Dismissed announcement reappears in a new tab | Dismissal IDs are stored in `sessionStorage` (`nexlab_dismissed_announcements`). | Expected per-session behavior. |

---

## 2. Courses Catalog (`/practice`)

### 2.1 Route, Sidebar Path & Access

- **Route:** `/practice`
- **Sidebar Path:** `IndividualShell` → **Courses** (`activePage="Courses"`).
- **Access:** Publicly browsable; clicking a course card while logged out redirects to `/login?next=/practice/<slug>`.

### 2.2 Complete UI & Options Reference

| Section / Control | Exact Labels / Options | Default | Behavior |
| :--- | :--- | :--- | :--- |
| **Hero Banner** | Title: `Explore courses` · Subtitle: `Build real skills through guided lessons, coding challenges, and interactive labs.` · 4 info chips: **`<N> Courses`**, **`<N>+ Exercises`** (exact if `<10`), **`XP Rewards`**, **`Learn at your own pace`** | — | Overview banner with desk SVG illustration. |
| **Search Input** | Placeholder: `Search courses or topics…` · Inline `X` (`aria-label="Clear search"`) | `""` | Matches course title, description, tags, and language (case-insensitive). |
| **Level Pill Toggles** | **`All Levels`**, **`Beginner`**, **`Intermediate`**, **`Advanced`** | `All Levels` (`all`) | Filters by course `difficulty`. |
| **Status Dropdown** (`aria-label="Filter by Status"`) | **`All Status`**, **`In Progress`**, **`Completed`**, **`Not Started`** | `all` | Computed from `progress.by_course[course.id].solved` vs `course.exercise_count`. |
| **Category Dropdown** (`aria-label="Filter by Category"`) | **`All Categories`**, **`Programming Languages`** (`languages`), **`Data Structures & Algorithms`** (`dsa`), **`Web Development`** (`web`), **`Databases`** (`databases`), **`AI & Virtual Labs`** (`ai`) | `all` | Matches tags, slug, and language heuristically. |
| **Language Dropdown** (`aria-label="Filter by Language"`) | **`All Languages`**, **`Python`**, **`Java`**, **`C++`** (`cpp`), **`JavaScript`**, **`SQL`** | `all` | Matches course language, slug, or tags. |
| **Sort Dropdown** (`aria-label="Sort courses"`) | **`Most Popular`** (`popular`), **`Title (A - Z)`** (`title`), **`Most Exercises`** (`exercises`), **`Highest XP`** (`xp`) | `popular` | `popular` sorts by `order_index`. |
| **Filter Status Bar** | `Showing <X> of <Y> courses` · **`Reset filters`** button (shown when any filter/sort is non-default) | Hidden when default | One-click reset of all 6 filter/sort states. |
| **Course Card** | Icon + Difficulty badge (`Beginner`/`Intermediate`/`Advanced`), Title, Mini SVG art, Description, up to 3 topic tags + `+<N>` overflow badge, `<N> exercise(s)`, `<displayXp> XP`, **`View course →`** button, Progress bar (`<pct>% complete` or `0% · Not started`) | — | Opens `/practice/<slug || id>` (or `/login?next=...` if signed out). |
| **Create Your Own Course CTA** | Title: `Create your own course` · Subtitle: `Turn your syllabus, notes, or practice set into an interactive coding track with live labs.` · Link: **`Open Course Builder →`** | Rendered automatically when `filteredCourses.length % 3 === 1` | Navigates to `/practice/create`. |

### 2.3 Step-by-Step "How to Use" Workflows

#### Workflow 1: Find the Right Course by Skill, Language, and Status
1. Open **Courses** (`/practice`).
2. Type a keyword (e.g., `python`, `sql`, `trees`) in **`Search courses or topics…`**.
3. Narrow by clicking a level pill (**`Beginner`**, **`Intermediate`**, or **`Advanced`**).
4. Use the dropdowns to filter by **Status** (`Not Started` / `In Progress` / `Completed`), **Category**, and **Language**.
5. Change **Sort** to **`Highest XP`** or **`Most Exercises`** to prioritize tracks.
6. Click **`View course`** (or anywhere on the card) to open the Course Detail page.

#### Workflow 2: Reset Empty Search Results
1. If **`No courses match your search or filter`** appears, click **`Clear all filters`** (or **`Reset filters`** in the filter status row) to restore the full catalog.

### 2.4 Edge Cases, Guards & Troubleshooting

| Scenario / Symptom | Cause | Resolution / Guard |
| :--- | :--- | :--- |
| Clicking a course sends you to `/login` | User is not authenticated (`user` is null). | Sign in; the `?next=` param automatically returns you to the selected course. |
| **`Create your own course`** card disappears when filtering | It renders only when `filteredCourses.length % 3 === 1` to keep the 3-column grid balanced. | Navigate directly to `/practice/create` anytime. |
| Course displays `0% · Not started` even after opening an exercise | Progress only counts solved exercises (`solvedCount > 0`). | Pass all tests and submit at least one exercise in the course. |

---

## 3. Course Detail (`/practice/[courseId]`)

### 3.1 Route, Sidebar Path & Access

- **Route:** `/practice/[courseId]` (accepts course slug or UUID)
- **Breadcrumbs:** `Practice` → `Courses` → `<Course Title>`
- **Component:** `CourseDetailPage` (`frontend/components/courses/CourseDetailPage.tsx`)
- **Access Guard:** Authenticated `platform_user`; unauthenticated visitors redirect to `/login?next=<path>`.
- **URL Tab State:** `?tab=` supports **`problems`**, **`topics`**, **`notes`**, **`editorials`**, **`discussion`**, **`leaderboard`**.

### 3.2 Complete UI & Options Reference

| Tab (`?tab=`) / Control | Exact Labels / Options | Behavior |
| :--- | :--- | :--- |
| **6 Navigation Tabs** (`role="tab"`) | 1. **`Problems`** (`problems`)<br>2. **`Topics`** (`topics`)<br>3. **`Notes`** (`notes`)<br>4. **`Editorials`** (`editorials`)<br>5. **`Discussion`** (`discussion`)<br>6. **`Leaderboard`** (`leaderboard`) | Switching tabs updates `?tab=` in the browser URL without full reload. |
| **Problems Tab Filters** | Search: `Search problems…` · Topic dropdown (`topicFilterOptions`) · Difficulty dropdown: **`All Difficulty`**, **`Easy`**, **`Medium`**, **`Hard`** · Sort dropdown: **`Default Order`** (`default`), **`XP: High to Low`** (`xp-high`), **`Acceptance: High to Low`** (`acceptance-high`), **`Solved First`** (`solved-first`), **`Unsolved First`** (`unsolved-first`) | Filters and sorts the course exercise list. |
| **Exercise Row Status Icons** | Solved (`CheckCircle2`), Locked (`Lock`), Open (`PlayCircle`) | Clicking an open/solved exercise launches `/practice/<courseId>/<exerciseId>`. |
| **Notes / Editorials / Discussion / Leaderboard Tabs** | Loaded in parallel on course mount (`notes`, `editorials`, `threads`, `leaderboard`) | Supports personal course notes (including deleting notes), editorial walkthroughs, Q&A discussion threads, and course XP rankings. |

### 3.3 Step-by-Step "How to Use" Workflows

#### Workflow 1: Filter & Launch Exercises in a Course
1. Open `/practice/<courseId>` from the Courses Catalog or Dashboard.
2. Stay on the **`Problems`** tab (default).
3. Use **`Search problems…`**, the **Topic** dropdown, and the **Difficulty** dropdown (`Easy` / `Medium` / `Hard`) to locate a lesson or challenge.
4. Set **Sort** to **`Unsolved First`** to focus on remaining work or **`XP: High to Low`** to maximize XP gains.
5. Click any unlocked exercise row to open the Exercise Workspace (`/practice/<courseId>/<exerciseId>`).

#### Workflow 2: Review Notes, Editorials, Discussions & Rankings
1. Click the **`Topics`** tab to see exercises grouped by topic.
2. Click **`Notes`** to review or remove your saved notes for the course.
3. Click **`Editorials`** to read official solution explanations for course exercises.
4. Click **`Discussion`** to browse community/course threads.
5. Click **`Leaderboard`** to see where you rank in earned XP within this course.

### 3.4 Edge Cases, Guards & Troubleshooting

| Scenario / Symptom | Cause | Resolution / Guard |
| :--- | :--- | :--- |
| Exercise row displays a lock icon (`Lock`) | Exercise requires Pro plan access or prerequisite completion. | Upgrade plan or complete preceding exercises. |
| `No problems match your current search and filters.` | Active search/topic/difficulty filters exclude all exercises. | Reset Difficulty to `All Difficulty`, clear search, and choose all topics. |

---

## 4. Exercise Workspace (`/practice/[courseId]/[exerciseId]`)

### 4.1 Route, Sidebar Path & Access

- **Route:** `/practice/[courseId]/[exerciseId]`
- **Breadcrumbs:** `Practice` → `Courses` → `<Course Title>`
- **Components:** `ExerciseWorkspace` (`frontend/components/exercise/ExerciseWorkspace.tsx`) + `PlatformLessonBlocks` (`frontend/components/exercise/PlatformLessonBlocks.tsx`)
- **Access Guard:** Authenticated `platform_user`. HTTP `403` / `upgrade_required` displays an upgrade gate for Pro-only exercises.

### 4.2 Complete UI & Options Reference

#### Left Pane Tabs & Content Blocks

| Tab | Exact Label | Contents / Controls |
| :--- | :--- | :--- |
| `problem` | **Problem** | Problem statement, rich lesson blocks (`PlatformLessonBlocks` supporting **`heading`**, **`paragraph`/`text`**, **`markdown`** (DOMPurify-sanitized), **`code`**, **`html`** (sandboxed `iframe`), **`image`**, **`video`**, **`pdf`** (sandboxed `iframe`), **`link`**), and examples with **`Copy`** buttons (`aria-label="Copy example <N> input"` / `expected output`). |
| `testcases` | **Test Cases** | Visible sample test cases for the exercise. |
| `hints` | **Hints** | Progressive hints for solving the exercise. |
| `simulation` | **Simulation** | Rendered only when `hasSimulation` is true (interactive static/inline HTML simulation in a sandboxed `iframe`). |

#### Right Pane Editor, Controls, Console Tabs & Shortcuts

| Control / Shortcut | Exact Label / Key Binding | Behavior |
| :--- | :--- | :--- |
| **Language Selector** | `aria-label="Select programming language"` | Switches active editor language among allowed options. |
| **Visualize Execution** | `title="Step-by-step execution visualization"` | Runs code trace and switches console to **`visualize`** tab (with expand-to-modal option `vizModalOpen`). |
| **Run Button** | `Run` · Shortcut: **`Ctrl + Enter`** / **`Cmd + Enter`** | Executes code against sample test cases (`consoleTab = 'output'`). |
| **Submit Button** | `Submit` · Shortcut: **`Ctrl + Shift + Enter`** / **`Cmd + Shift + Enter`** (capture phase intercepts before `CodeEditor`) | Evaluates solution against full test suite, updates progress & XP, and shows status banner. |
| **Save Draft Shortcut** | **`Ctrl + S`** / **`Cmd + S`** | Saves code draft and shows toast **`Draft saved`** (or **`Could not save draft`**). |
| **Fullscreen Toggle** | `aria-label="Toggle fullscreen"` | Expands/collapses the editor workspace. |
| **Console Tabs** | **`output`**, **`tests`**, **`console`** (with custom stdin textarea placeholder `Enter custom stdin for visualization or quick testing...`), **`visualize`** | Plus **`Clear console`** and **`Expand output`** icon buttons. |

### 4.3 Step-by-Step "How to Use" Workflows

#### Workflow 1: Read a Lesson & Solve an Interactive Exercise
1. Open `/practice/<courseId>/<exerciseId>`.
2. Read the lesson content on the **`Problem`** tab (rendered via `PlatformLessonBlocks` including markdown, code blocks, images, videos, PDFs, or links).
3. Use the **`Copy`** buttons on sample examples if needed, and check **`Test Cases`** or **`Hints`** tabs when stuck.
4. Select your programming language from **`Select programming language`**.
5. Write your solution in the code editor and press **`Ctrl/Cmd + S`** to save a draft (`Draft saved` toast confirms).
6. Click **`Run`** (or press **`Ctrl/Cmd + Enter`**) to test against sample cases, or paste custom input in the **`console`** tab.
7. Click **`Visualize Execution`** to step through variable state line-by-line (click Expand to view fullscreen modal).
8. Click **`Submit`** (or press **`Ctrl/Cmd + Shift + Enter`**) to run full grading and earn XP.

### 4.4 Edge Cases, Guards & Troubleshooting

| Scenario / Symptom | Cause | Resolution / Guard |
| :--- | :--- | :--- |
| `403` / Upgrade prompt appears when opening exercise | Backend returned `status === 403` or `upgrade_required`. | Upgrade subscription in **`/practice/profile?tab=billing`** to unlock Pro exercises. |
| **`Simulation`** tab is missing | Exercise has no simulation content (`hasSimulation` is false). | Expected; standard coding exercises only display `Problem`, `Test Cases`, and `Hints`. |
| `Image/Video/PDF/Link URL is unavailable.` in lesson block | `safeUrl()` rejected a non-`https://`, non-relative, or path-traversal URL. | Report the broken asset URL to Support (`/practice/support`). |
| `Ctrl+Enter` runs instead of submitting | `Submit` requires **`Shift`**. | Use **`Ctrl/Cmd + Shift + Enter`** to submit; **`Ctrl/Cmd + Enter`** runs sample tests. |

---

## 5. Practice Library (`/practice/library` & `/practice/library?tab=plans`)

### 5.1 Route, Sidebar Path & Access

- **Canonical Route:** `/practice/library`
- **Study Plans Tab Route:** `/practice/library?tab=plans` (`/practice/library/study-plans` automatically redirects here)
- **Sidebar Path:** `IndividualShell` → **Practice Library** (`activePage="library"`, or `activePage="plans"` when `?tab=plans`).
- **Component:** `PracticeLibraryPage` (`frontend/components/practice/PracticeLibraryPage.tsx`)

### 5.2 Complete UI & Options Reference

| Section / Control | Exact Labels / Option Values | Default | Behavior |
| :--- | :--- | :--- | :--- |
| **Header Badges & Daily Banner** | XP, Streak & Solved badges · Daily challenge banner (shown when `activeTab !== 'Study Plans'`) with difficulty badge (`Easy`/`Medium`/`Hard`) | — | Quick jump to today's challenge. |
| **8 Category Tabs (`TABS`)** | **`All Problems`**, **`Foundations`** (`Array`, `Matrix`, `String`, `Math`, `Number Theory`, `Sorting`, `Recursion`), **`Data Structures`** (`Hash Table`, `Linked List`, `Stack`, `Monotonic Stack`, `Queue`, `Heap`, `Tree`, `Trie`, `Binary Search Tree`, `Segment Tree`, `Design`, …), **`Algorithms`**, **`Graphs`**, **`SQL & Shell`**, **`Saved`** (bookmarked problems), **`Study Plans`** | `All Problems` (`Study Plans` if `?tab=plans`) | Filters problem catalog by category section, bookmarks, or switches to Study Plans view. |
| **View Toggle** | **Grid** / **List** view toggle | — | Switches problem catalog layout. |
| **Difficulty Dropdown** | **`Difficulty: All`** (`""`), **`Easy`**, **`Medium`**, **`Hard`** | `""` | Filters by difficulty. |
| **Topic Dropdown** | **`Topic: All Topics`** (`""`) + dynamically populated `allTopicNames` (alphabetical) | `""` | Filters by topic tag. |
| **Status Dropdown** | **`Status: All`** (`""`), **`Todo`** (`todo`), **`Attempted`** (`attempted`), **`Solved`** (`solved`) | `""` | Filters by learner solve status. |
| **Acceptance Dropdown** | **`Acceptance: All`** (`""`), **`> 60%`** (`high`), **`40% – 60%`** (`med`), **`< 40%`** (`low`) | `""` | Filters by problem acceptance rate band. |
| **Sort Dropdown** | **`Sort: Most Relevant`** (`relevant` — sorts by `lc_id`), **`Acceptance: High to Low`** (`acc_desc`), **`Acceptance: Low to High`** (`acc_asc`), **`Title: A–Z`** (`title`), **`Difficulty: Easy to Hard`** (`difficulty`) | `relevant` | Reorders filtered results. |
| **Reset Filters Button** | Clears search, difficulty, topic, status, acceptance, and resets sort to `relevant` | — | Shows toast **`Filters reset`**. |
| **Bookmark Button (per problem)** | Toggles problem in **`Saved`** tab | — | Toasts: **`Problem added to bookmarks`**, **`Removed from bookmarks`**, or **`Could not update bookmark. Please try again.`** |

### 5.3 Step-by-Step "How to Use" Workflows

#### Workflow 1: Filter & Solve Problems from the Library
1. Open **Practice Library** (`/practice/library`).
2. Pick a category tab (e.g., **`Foundations`**, **`Data Structures`**, **`Algorithms`**, **`Graphs`**, **`SQL & Shell`**).
3. Apply any combination of **Difficulty**, **Topic**, **Status** (`Todo` / `Attempted` / `Solved`), and **Acceptance** (`> 60%`, `40% – 60%`, `< 40%`).
4. Sort using **`Acceptance: High to Low`** for confidence-building or **`Difficulty: Easy to Hard`** for gradual ramp-up.
5. Bookmark problems you want to revisit so they appear under the **`Saved`** tab.
6. Click any problem to launch the Problem Solver (`/practice/library/<slug>`).

#### Workflow 2: Browse & Open a Study Plan
1. Click the **`Study Plans`** tab (or navigate to `/practice/library/study-plans`).
2. Click any plan card to open `/practice/library/study-plans/<slug>`.

### 5.4 Edge Cases, Guards & Troubleshooting

| Scenario / Symptom | Cause | Resolution / Guard |
| :--- | :--- | :--- |
| **`Saved`** tab is empty | No problems have been bookmarked yet. | Click the bookmark icon on any problem card/row; toast confirms `Problem added to bookmarks`. |
| Bookmark toggle shows error toast | API request failed (`Could not update bookmark. Please try again.`). | Check connection and retry toggling. |

---

## 6. Problem Solver (`/practice/library/[slug]`)

### 6.1 Route, Sidebar Path & Access

- **Route:** `/practice/library/[slug]`
- **Breadcrumbs:** `Practice` → `Practice Library` → `<Pretty Problem Title>`
- **Component:** `ProblemSolverPage` (`frontend/components/practice/ProblemSolverPage.tsx`)

### 6.2 Complete UI & Options Reference

| Area / Control | Exact Labels / Shortcuts | Behavior |
| :--- | :--- | :--- |
| **Header Actions** | Bookmark button (`aria-label="Bookmark problem"` / `"Remove bookmark"`), **`Previous problem`**, **`Next problem`** | Bookmarks current problem or steps between adjacent problems. |
| **Mobile Pane Switcher (`≤900px`)** | Segmented tabs (`role="tab"`): problem / editor / `results` | Switches visible pane on narrow viewports; selecting `results` expands collapsed results dock. |
| **Resizable Split Panes** | Horizontal handle (`aria-label="Resize problem and editor panels"`, Left/Right arrow keys) · Vertical handle (`aria-label="Resize editor and results dock"`, Up/Down arrow keys) | Drag or use keyboard arrow keys to adjust pane ratios. |
| **Left Pane Tabs** | **`Description`** (`description`), **`Hints`** (`hints`), **`Submissions`** (`submissions` — shows `Accepted` / failure status, language, and submission comparison drawer with close button) | Initializes from `?tab=` URL parameter when provided. |
| **Editor Toolbar** | Language selector (`aria-label="Programming language"`) · Reset (`aria-label="Reset code to starter template"`) · **`Run`** (`title="Run sample cases (Ctrl/Cmd + ')"`) · **`Submit`** (`title="Submit solution (Ctrl/Cmd + Enter)"`) | Note: shortcuts differ from Exercise Workspace! Here **`Ctrl/Cmd + '`** runs sample cases and **`Ctrl/Cmd + Enter`** submits. |
| **Right Dock Tabs** | **`Testcases`** (`testcases`), **`Custom`** (`custom` — stdin placeholder `Enter custom stdin input, then click Run…`), **`Result`** (`result` — shows `Accepted` or failure status, passed/total, score, case-by-case expected vs. actual output), **`Visualize`** (`visualize`) · Collapse/expand toggle (`aria-label="Expand results panel"` / `"Collapse results panel"`) | Running with non-empty text in `Custom` executes custom input and switches to `Result`. |

### 6.3 Step-by-Step "How to Use" Workflows

#### Workflow 1: Run, Visualize, and Submit a Library Problem
1. Open `/practice/library/<slug>`.
2. Read the problem on **`Description`** (and check **`Hints`** if stuck).
3. Pick your language in **`Programming language`**; click **Reset** anytime to restore the starter template.
4. Click **`Run`** (or press **`Ctrl/Cmd + '`**) to test sample cases. To test custom input, switch the bottom dock to **`Custom`**, enter stdin, and click **`Run`**.
5. Switch to **`Visualize`** to step through execution if available.
6. Click **`Submit`** (or press **`Ctrl/Cmd + Enter`**) to judge against all hidden/sample tests and view your verdict in **`Result`**.
7. Open the **`Submissions`** tab to inspect past attempts and compare code side-by-side.

### 6.4 Edge Cases, Guards & Troubleshooting

| Scenario / Symptom | Cause | Resolution / Guard |
| :--- | :--- | :--- |
| **`Ctrl/Cmd + Enter`** submitted instead of running sample tests | `ProblemSolverPage` maps **`Ctrl/Cmd + '`** to **Run** and **`Ctrl/Cmd + Enter`** to **Submit** (unlike `ExerciseWorkspace`). | Use **`Ctrl/Cmd + '`** to run sample cases in the Problem Solver. |
| **`Run`** executes custom input instead of sample cases | `rightTab === 'custom'` AND `customInput.trim()` is non-empty. | Switch the bottom dock back to **`Testcases`** (or clear the custom input box) before clicking **`Run`**. |

---

## 7. Daily Challenge (`/practice/library/daily` & `/practice/daily`)

### 7.1 Route, Sidebar Path & Access

- **Canonical Route:** `/practice/library/daily` (`activePage="daily"`)
- **Legacy Redirect:** `/practice/daily` redirects automatically to `/practice/library/daily`.
- **Component:** `DailyChallengePage` (`frontend/components/practice/DailyChallengePage.tsx`)

### 7.2 Complete UI & Options Reference

| Section / Control | Exact Labels / Statuses | Behavior |
| :--- | :--- | :--- |
| **Today's Challenge Card** | Difficulty badge (`Easy` / `Medium` / `Hard`), topic tags (deduplicated against difficulty label), solve CTA, Editorial shortcut (`/practice/library/<slug>?tab=editorial`) | Launches today's featured coding challenge or its editorial. |
| **Monthly Streak Calendar** | **`Previous Month`** (`aria-label="Previous Month"`), **`Next Month`** (`aria-label="Next Month"`) · Day status values: **`solved`**, **`today`**, **`today_solved`**, **`upcoming`**, **`missed`** (hover title shows `<date>: <status>`) | Tracks daily challenge completion across months. |
| **Milestones Section** | Status values: **`completed`**, **`active`**, **`locked`** | Shows streak milestone progression and unlock status. |
| **Recent Challenges List** | Shows recent daily challenges with difficulty badges | Lets learners review or practice past daily challenges. |

### 7.3 Step-by-Step "How to Use" Workflows

1. Navigate to **`/practice/library/daily`** (or click **Daily Challenge** on the Dashboard).
2. Check today's problem difficulty and tags, then click through to solve it in the Problem Solver.
3. Click **`Previous Month`** / **`Next Month`** on the calendar to review your monthly consistency (`solved`, `today_solved`, `missed`).
4. Review your **`completed`** / **`active`** / **`locked`** streak milestones and catch up on recent challenges below the calendar.

### 7.4 Edge Cases, Guards & Troubleshooting

| Scenario / Symptom | Cause | Resolution / Guard |
| :--- | :--- | :--- |
| Bookmarked `/practice/daily` changes URL | Legacy route performs a server redirect to `/practice/library/daily`. | Expected behavior; update bookmarks to `/practice/library/daily`. |

---

## 8. Quests & XP (`/practice/library/quest` & `/practice/quest`)

### 8.1 Route, Sidebar Path & Access

- **Canonical Route:** `/practice/library/quest` (`activePage="quest"`)
- **Legacy Redirect:** `/practice/quest` redirects automatically to `/practice/library/quest`.
- **Component:** `QuestPage` (`frontend/components/practice/QuestPage.tsx`)

### 8.2 Complete UI & Options Reference

| Section / Control | Exact Labels / Values | Behavior |
| :--- | :--- | :--- |
| **Hero Quest & Leaderboard Trigger** | Displays current hero quest difficulty + button with title **`Click to view Global Leaderboard`** | Opens the **Leaderboard & Full Badges Modal** (`showLbModal`). |
| **4 Filter Pill Tabs** | **`All Quests`** (`all`), **`Daily Quests`** (`daily`), **`Weekly Quests`** (`weekly`), **`Skills & Milestones`** (`skill`) | Shows/hides the Daily Quests, Weekly Quests, and Skills/Milestones sections. |
| **Claim Action & Toast** | Claim button per completed quest | Awards XP and shows toast **`Quest completed! +<xp_awarded> XP added to your total!`**. |
| **Leaderboard & Badges Modal** | Global Leaderboard rankings + full **Badges Catalog** | Closes cleanly without leaving the page. |

### 8.3 Step-by-Step "How to Use" Workflows

1. Open **`/practice/library/quest`** (or click the **XP Progress** ring / **Total XP** KPI card on the Dashboard).
2. Filter quests using **`All Quests`**, **`Daily Quests`**, **`Weekly Quests`**, or **`Skills & Milestones`**.
3. Complete the listed objective and click the **Claim** button to add XP to your total (confirmed by toast notification).
4. Click the leaderboard trigger (`Click to view Global Leaderboard`) to inspect global rankings and the full Badges Catalog modal.

### 8.4 Edge Cases, Guards & Troubleshooting

| Scenario / Symptom | Cause | Resolution / Guard |
| :--- | :--- | :--- |
| Visiting `/practice/quest` changes URL | Legacy route redirects to `/practice/library/quest`. | Expected behavior. |
| Hero quest difficulty displays `—` | No active hero quest returned by the API. | Check Daily/Weekly quest sections below or refresh. |

---

## 9. Study Plans (`/practice/library/study-plans` & `/practice/library/study-plans/[slug]`)

### 9.1 Route, Sidebar Path & Access

- **List Route:** `/practice/library/study-plans` (redirects automatically to `/practice/library?tab=plans`)
- **Detail Route:** `/practice/library/study-plans/[slug]`
- **Breadcrumbs:** `Practice` → `Study Plans` → `<Pretty Plan Title>` (preserves acronyms: `NexLab`, `SQL`, `DP`, `DSA`, `API`, `LLM`)
- **Component:** `StudyPlanDetailPage` (`frontend/components/practice/StudyPlanDetailPage.tsx`)

### 9.2 Complete UI & Options Reference

| Section / Control | Exact Labels / Option Values | Behavior |
| :--- | :--- | :--- |
| **Header & Enrollment** | Plan title, `difficulty_mix` (default `Easy – Hard`), Enroll / Continue action, Certificate download button | Toasts on failure: **`Could not enroll — please try again.`** or **`Could not download certificate — please try again.`** |
| **Pro Upgrade Links** | For Pro-locked items (`isLockedPro`), button `aria-label="Upgrade to Pro to solve <title>"` | Routes to `/practice/profile?tab=billing`. |
| **Search & Filters Toolbar** | Search: `Search title or topic…`<br>Difficulty pills (`aria-pressed`): **`All`**, **`Easy`**, **`Medium`**, **`Hard`**<br>Status pills (`aria-pressed`): **`All`**, **`Solved`**, **`Attempted`**, **`Todo`** | Filters roadmap sections and hides empty sections when filters are active. |
| **Section Accordions & Problem Rows** | Section progress `<solvedInSec> / <total>` · Status icons (`CheckCircle2` solved, `Clock` attempted, `Circle` todo) · Difficulty badge · Solve/Review button (`aria-label="Review <title>"` or `"Solve <title>"`) | Click any unlocked problem to open `/practice/library/<slug>`. |
| **Back Navigation** | Routes back to `/practice/library?tab=plans` | Returns to the Study Plans catalog tab. |

### 9.3 Step-by-Step "How to Use" Workflows

1. Open **`/practice/library/study-plans`** (redirects to `/practice/library?tab=plans`) and select a study plan card.
2. On **`/practice/library/study-plans/<slug>`**, click **Enroll** if not yet enrolled.
3. Use **`Search title or topic…`**, the **Difficulty** pills (**`All`**, **`Easy`**, **`Medium`**, **`Hard`**), and the **Status** pills (**`All`**, **`Solved`**, **`Attempted`**, **`Todo`**) to focus on specific roadmap problems.
4. Expand any section accordion and click **`Solve`** (or **`Review`** on solved items) to open the Problem Solver.
5. Upon completing the plan, click the **Download Certificate** button.

### 9.4 Edge Cases, Guards & Troubleshooting

| Scenario / Symptom | Cause | Resolution / Guard |
| :--- | :--- | :--- |
| `404` error when opening a study plan slug | Invalid or removed plan slug. | Click back to return to `/practice/library?tab=plans` and choose an active plan. |
| `Upgrade to Pro to solve <title>` lock | Problem requires a Pro individual subscription. | Upgrade via **`/practice/profile?tab=billing`**. |
| `Try adjusting your search query or difficulty filters to see roadmap problems.` | Active search/difficulty/status filter hides all problems. | Reset pills to **`All`** and clear **`Search title or topic…`**. |

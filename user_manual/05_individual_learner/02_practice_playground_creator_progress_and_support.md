# Individual Learner Manual — Chapter 02: Playground, Creator Workspace, Progress, Profile & Support

> **Audience:** Individual (Platform) Learners on NexLab  
> **Scope:** Exhaustive, option-by-option, click-by-click reference for every workspace control, dropdown value, modal, toggle, keyboard shortcut, API-backed rule, and troubleshooting scenario across:
> 1. **Multi-Language Playground** (`/practice/playground`)
> 2. **Personal Creator Workspace** (`/practice/create`)
> 3. **My Progress & Global Ladder** (`/practice/progress` — all 5 tabs + `ShowcaseModal`)
> 4. **Profile, Preferences, Security & Billing** (`/practice/profile` — all 6 tabs + Edit Profile & 2FA modals)
> 5. **Help, Support & Bug Reporting** (`/practice/support` — ticket form, ticket drawer & FAQ accordion)

---

## Table of Contents

1. [Multi-Language Playground (`/practice/playground`)](#1-multi-language-playground-practiceplayground)
2. [Personal Creator Workspace (`/practice/create`)](#2-personal-creator-workspace-practicecreate)
3. [My Progress & Worldwide Coding Ladder (`/practice/progress`)](#3-my-progress--worldwide-coding-ladder-practiceprogress)
   - [Tab 1: Overview (`?tab=overview`)](#3a-tab-1-overview-taboverview)
   - [Tab 2: Ladder & Ranks (`?tab=ladder`)](#3b-tab-2-ladder--ranks-tabladder)
   - [Tab 3: Skills & Topics (`?tab=skills`)](#3c-tab-3-skills--topics-tabskills)
   - [Tab 4: Activity & Trends (`?tab=activity`)](#3d-tab-4-activity--trends-tabactivity)
   - [Tab 5: Courses & Certs (`?tab=courses`)](#3e-tab-5-courses--certs-tabcourses)
   - [Public Achievement Showcase Modal (`ShowcaseModal`)](#3f-public-achievement-showcase-modal-showcasemodal)
4. [Profile, Preferences, Security & Billing (`/practice/profile`)](#4-profile-preferences-security--billing-practiceprofile)
   - [Tab 1: Overview (`?tab=overview`)](#4a-tab-1-overview-taboverview)
   - [Tab 2: Achievements (`?tab=achievements`)](#4b-tab-2-achievements-tabachievements)
   - [Tab 3: Activity (`?tab=activity`)](#4c-tab-3-activity-tabactivity)
   - [Tab 4: Preferences (`?tab=preferences`)](#4d-tab-4-preferences-tabpreferences)
   - [Tab 5: Security (`?tab=security`)](#4e-tab-5-security-tabsecurity)
   - [Tab 6: Billing (`?tab=billing`)](#4f-tab-6-billing-tabbilling)
5. [Help, Support & Bug Reporting (`/practice/support`)](#5-help-support--bug-reporting-practicesupport)

---

## 1. Multi-Language Playground (`/practice/playground`)

### 1.1 Route, Sidebar Path & Access

| Attribute | Exact Detail |
|---|---|
| **Route** | `/practice/playground` |
| **Optional Query Parameter** | `?fork=<slug>` — loads a shared public playground session (via `getSharedPlayground(slug)`), populates the editor with the forked code/language/stdin, marks the session as unsaved (`dirty = true`), and displays toast **`Forked "<title>" into playground!`**. |
| **Sidebar Path** | Individual Learner Shell → **Playground** (`activePage="Playground"`, compact IDE layout) |
| **Page Title & Badges** | Header title: **`Playground`**; badge showing `<N> languages` (or `Multi-language IDE` while loading); save-state pill: **`Unsaved changes`** (amber) or **`All changes saved`** (green). |
| **Access** | Individual Learner account. Cloud saving/sharing/listing requires an authenticated session; editing, local draft auto-saving, downloading, and client-side HTML/CSS preview work even when the Docker runner is offline. |
| **Offline Runner Banner** | When the server execution runner is unavailable (`dockerRunnerEnabled === false`) and the selected language is **not** a browser-rendered language (HTML/CSS), a banner appears: **`Runner offline — editing, saving & HTML/CSS preview remain available.`** |

### 1.2 Complete UI & Options Reference Table

#### Top Action Toolbar & Header Controls

| Control / Label | Element Type | Default / State | Validation & Behavior |
|---|---|---|---|
| **`Files`** (`aria-label="Toggle files drawer"`) | Mobile button | Visible on narrow screens | Toggles the **My Files** left sidebar drawer. |
| **Language Selector** (`aria-label="Select programming language"`) | `<select>` grouped with `<optgroup>` | Persisted in `localStorage` (`nexlab.compiler.lang`) | Displays each language as `<label> — <version>`. Switching language loads that language's saved local draft (`nexlab.compiler.draft.<langId>`) or starter template and its saved stdin (`nexlab.compiler.stdin.<langId>`). |
| **Primary Run Button** (`id="runCodeBtn"`) | Button | Label varies: **`Run`** (with `Ctrl ↵` hint), **`Live Preview`** (HTML/CSS), **`Running…`**, or **`Runner Offline`** | Disabled while running or when `dockerRunnerEnabled === false` for non-browser languages. For HTML/CSS, renders directly inside the sandboxed preview `<iframe>`. For compiled/interpreted languages, sends code + stdin to the sandbox runner. |
| **`Stop`** (`title="Stop process"`) | Button | Disabled when not running | Aborts the active execution request using an `AbortController`. |
| **`Visualize`** | Button | Enabled | Uncollapses the right **Inspector** panel and switches directly to the **`Visualize`** tab. |
| **`Share`** (`title="Share session — copies read-only public link"`) | Button | Enabled | If the current buffer is unsaved or has dirty changes, **auto-saves** to the cloud first, then enables public sharing (`sharePlaygroundSession(targetId, true)`) and copies the read-only `/u/playground/<slug>` URL to the clipboard. |
| **`Save`** (`title="Save to My Files (Ctrl+S)"`) | Button | Enabled | Saves the active buffer (title, language, code, stdin) to cloud **My Files**. |
| **`Download`** (`title="Download code"`) | Button | Enabled | Downloads the active code buffer as a local file using a sanitized filename (`safeFileName`). |
| **More Actions** (`aria-label="More actions"`) | Popover menu | Closed | Contains 3 options: **`Copy Code`** (copies editor contents to clipboard), **`Reset to Starter`** (replaces buffer with language starter snippet), **`Toggle Stdin`** (opens Inspector on the `Input` tab). |

#### Keyboard Shortcuts

| Shortcut | Action |
|---|---|
| `Ctrl+Enter` / `Cmd+Enter` | Run code (or trigger Live Preview for HTML/CSS). |
| `Ctrl+S` / `Cmd+S` | Save current session to **My Files** (cloud). |

#### 3-Column Resizable Workspace

| Panel / Region | Default Width / Range | Exact UI Elements & Options |
|---|---|---|
| **Left: My Files Sidebar** | Default `200px` (drag-resize `180–480px`; auto-collapses below `1460px` viewport) | • **`+`** button (`Create new file`) — opens inline prompt with placeholder `filename.py` (`Enter` confirms, `Esc` cancels)<br>• Collapse/close sidebar button<br>• **`Search files...`** input — filters saved cloud files<br>• **Active buffer row** with **`Active`** badge<br>• **Saved cloud file rows** with hover action menu: **`Share Link`**, **`Delete`**<br>• **`New File`** button at list bottom<br>• **Storage quota bar**: displays `<N> file(s)`, `<X.X> KB used`, progress bar scaled against **`500 KB`** (`500 * 1024` bytes)<br>• Status dot: **`Unsaved edits`** / **`Saved locally`**<br>• **`Pro Tip`** info card |
| **Center: Code Editor** | Flexible center pane | • Active tab bar with inline session rename input (`Click to rename session`)<br>• Copy icon, **`+`** (`New Tab`), save-state badge (**`Unsaved changes`** / **`Auto-saved`**), reset starter icon, download icon<br>• `<CodeEditor>` main code editing surface (auto-saves drafts and stdin to `localStorage` after **800ms debounce**)<br>• Bottom status bar: `Ln <n>, Col <n>`, `Spaces: 4`, `UTF-8`, `Sandbox`, `Shortcuts` |
| **Center: Output Terminal Card** | Below editor | • Header: **`Output`**, **`Clear`** button<br>• **HTML/CSS mode**: sandboxed `<iframe sandbox="allow-scripts">` live preview (`height: 320px`)<br>• **Server runner mode**: command echo line, typewriter-rendered output (`stdout`, `stderr`, `compile_output`), verdict summary `[[Process completed in Xs]] <MB> · exit <code>` |
| **Right: Inspector Panel** | Default `290px` (drag-resize `280–720px`; auto-collapses if AI Copilot opens on `< 1600px` viewports) | **3 Tabs:**<br>1. **`Visualize`** (`visualization`): Embeds `<CodeVisualizer embedded={true} />` with expand button to launch full-screen visualization modal. For client-side HTML/CSS, displays a **Client-Side Language** notice instead.<br>2. **`Input`** (`input`): **`Standard Input (stdin)`** `<textarea>` (`rows={10}`) + **`Clear`** button.<br>3. **`Metrics`** (`performance`): Displays **`Execution Time`** badge (`Ultra Fast` `<150ms`, `Optimal` `<1000ms`, `Slow Latency` `≥1000ms`), **`Memory Overhead`** badge (`Low RAM (<30MB)` / `Standard RAM`), **`Optimization Status`** card (`Well Optimized` / `Moderately Optimized` / `Needs Optimization` via static AST heuristic for loops, nested loops, and Python recursion), **`Time Complexity`**, **`Space Overhead`**, **`Loop Construct`**, **`Recursion`**, **`Sandbox Time Limit: 2.00s max`**, **`Memory Ceiling: 256 MB max`**, **`Exit Status`**, and **`Run Code to Measure Metrics`** CTA when no run has completed yet. |
| **Full-Screen Visualizer Modal** | Opens when expanding `Visualize` | Renders full-screen `<CodeVisualizer>` for non-browser languages. |

#### Local Storage Keys Used

| Key Pattern | Purpose |
|---|---|
| `nexlab.compiler.lang` | Remembers the last selected programming language. |
| `nexlab.compiler.draft.<langId>` | Auto-saved code draft per language (800ms debounce). |
| `nexlab.compiler.stdin.<langId>` | Auto-saved standard input text per language (800ms debounce). |

### 1.3 Detailed Step-by-Step "How to Use" Workflows

#### A. Write, Run & Inspect Code
1. Navigate to **`Playground`** (`/practice/playground`).
2. Open the **Language Selector** dropdown in the top toolbar and choose your language (e.g., `Python 3 — ...`).
3. Write or paste your code in the center editor. Your draft auto-saves locally after 800ms.
4. *(Optional)* To provide stdin, click the **`Input`** tab in the right **Inspector** panel (or open **More actions** → **`Toggle Stdin`**) and type test input into **`Standard Input (stdin)`**.
5. Click **`Run`** (or press **`Ctrl+Enter`** / **`Cmd+Enter`**). For HTML/CSS, click **`Live Preview`** to render inside the sandboxed iframe.
6. Read output in the **`Output`** terminal card (`stdout`, `stderr`, or `compile_output`, plus runtime, memory, and exit code).
7. Click **`Stop`** if a process is running too long. Click **`Clear`** in the terminal header to wipe output.

#### B. Create, Rename, Save & Manage Files in My Files
1. In the left **My Files** sidebar, click **`+`** (`Create new file`) or **`New File`** at the bottom.
2. Enter a filename (e.g., `two_sum.py`) and press **`Enter`** (press **`Esc`** to cancel).
3. To rename the active session, click the tab title (`Click to rename session`), type the new name, and confirm.
4. Click **`Save`** in the top toolbar (or press **`Ctrl+S`** / **`Cmd+S`**) to persist the file to your cloud **My Files** list.
5. Watch the status pill change from **`Unsaved changes`** to **`All changes saved`**.
6. To find a saved file later, type into **`Search files...`**.
7. Hover over any saved file row to access its hover menu: click **`Share Link`** to copy its public link or **`Delete`** to remove it.

#### C. Share & Fork a Public Playground Link
1. Open the session you want to share.
2. Click **`Share`** in the top toolbar.
   - If you have unsaved edits, NexLab automatically saves the session to **My Files** before generating the share link.
3. The read-only public link (`/u/playground/<slug>`) is copied to your clipboard.
4. When another learner opens `/practice/playground?fork=<slug>`, the editor loads the forked title, language, code, and stdin with a **`Forked "<title>" into playground!`** toast and marks the buffer as **`Unsaved changes`** so they can edit and save their own copy.

#### D. Visualize Execution & Check Performance Metrics
1. Click **`Visualize`** in the top toolbar (or select the **`Visualize`** tab in the right **Inspector**).
2. Use the expand button inside the embedded visualizer to open the full-screen `<CodeVisualizer>` modal.
3. Select the **`Metrics`** tab in the **Inspector**. If you haven't run your code yet, click **`Run Code to Measure Metrics`**.
4. Review **`Execution Time`**, **`Memory Overhead`**, **`Optimization Status`**, loop/recursion analysis, and sandbox limits (**`2.00s max`**, **`256 MB max`**).

#### E. Download, Copy or Reset Starter Code
1. To save a local file copy, click **`Download`** in the top toolbar.
2. To copy code or reset, open the **More actions** (`⋯`) menu and choose **`Copy Code`** or **`Reset to Starter`**.

### 1.4 Edge Cases, Guards & Troubleshooting Table

| Symptom / Scenario | Cause | Resolution |
|---|---|---|
| Run button says **`Runner Offline`** and is disabled | `dockerRunnerEnabled === false` for non-browser languages. | Editing, saving to My Files, downloading, and HTML/CSS **`Live Preview`** remain available. Retry server execution later or switch to HTML/CSS for client-side preview. |
| Code execution times out or exceeds memory | Playground sandbox enforces **`2.00s max`** time limit and **`256 MB max`** memory ceiling. | Optimize loops/recursion (check **`Metrics`** tab for `Needs Optimization` warnings) or reduce input size in `Standard Input (stdin)`. |
| **`Visualize`** shows a Client-Side Language notice | Selected language is HTML/CSS. | CodeVisualizer only supports step-by-step execution visualization for non-browser languages. |
| Left **My Files** or right **Inspector** disappears automatically | Responsive auto-collapse: My Files collapses below `1460px` viewport; Inspector collapses when AI Copilot opens on viewports `< 1600px`. | Click the **`Files`** toggle button or **`Visualize`** / Inspector toggle to reopen manually. |
| Storage bar approaches **`500 KB`** | Cumulative size of saved buffer + files exceeds visual quota bar denominator (`500 * 1024` bytes). | Delete unused sessions from **My Files** hover menu → **`Delete`**. |
| Unsaved edits notice after switching tabs | Local drafts auto-save after **800ms**, but cloud **My Files** requires explicit **`Save`** (`Ctrl+S`). | Click **`Save`** before leaving if you need the file synced across devices or shared. |

---

## 2. Personal Creator Workspace (`/practice/create`)

### 2.1 Route, Sidebar Path & Access

| Attribute | Exact Detail |
|---|---|
| **Route** | `/practice/create` |
| **Sidebar Path** | Individual Learner Shell → **Create** (`activePage="create"`, breadcrumbs: `Practice > Create`) |
| **Page Title & Subtitle** | **`Creator Workspace`** — *"Author private personal courses with immutable revision history (visible only to you)"* |
| **Auth Guard** | Strictly authenticated. If the API returns `401`, users are automatically redirected to **`/login?next=/practice/create`**. Signed-out empty state also displays a **`Sign In`** button navigating to `/login?next=/practice/create`. |
| **Visibility Guarantee** | All authored courses are **strictly private** (`Private` / `Strictly Private` badge) — visible only to you. |

### 2.2 Complete UI & Options Reference Table

#### Left Sidebar — `My Private Courses`

| Control / Label | Element Type | Exact Behavior |
|---|---|---|
| **`New`** | Button | Opens the **New Private Course Form** in the main workspace. |
| **Course List Cards** | Clickable list items | Displays course title, **`Private`** lock badge, publish status badge (**`v<N>`** if published, **`Draft`** if unpublished), `<n> lessons`, and `<language>`. Clicking selects the course. |

#### New Private Course Form

| Field Label | Element Type | Required / Default | Exact Options / Placeholder |
|---|---|---|---|
| **`Title`** | Text input | **Required** | Course name |
| **`Language`** | `<select>` | Default: **`python`** | `python`, `javascript`, `typescript`, `java`, `cpp`, `c`, `sql`, `bash` |
| **`Description`** | Textarea | Optional | Summary of the private course |
| **`Learning Objectives (one per line)`** | Textarea | Optional | One objective per line |
| **`Create Private Course`** | Primary button | Submits form | Creates the draft private course and selects it. |
| **`Cancel`** | Secondary button | Closes form | Discards unsaved new-course form inputs. |

#### Active Course Header Bar

| Element | Exact Label / Display | Behavior |
|---|---|---|
| **Course Title & Badges** | Title, **`Strictly Private`** badge, **`Published v<N>`** or **`Draft (unpublished)`**, **`Slug: <slug>`** | Read-only status metadata for the selected course. |
| **`Publish Private Revision`** | Primary action button | Saves an immutable private snapshot (`v<N>`) and increments the version counter in **Version History**. |
| **`Delete`** | Danger button | Opens a confirmation dialog (`confirmDialog`) before permanently deleting the private course. |

#### Workspace Tabs (3 Tabs)

##### Tab 1: `Course & Lessons Editor` (`editor`)

| Section | Fields / Buttons | Exact Behavior & Options |
|---|---|---|
| **Course Metadata** | `Course Title`, `Primary Language` (8 languages: `python`, `javascript`, `typescript`, `java`, `cpp`, `c`, `sql`, `bash`), `Description`, `Objectives (one per line)`, **`Save Course Details`** | Saves edits to course-level metadata. |
| **Ordered Lessons — Add Buttons** | **`+ Text / Notes`** (`text`), **`+ Code Challenge`** (`code`), **`+ Quiz`** (`quiz`), **`+ Simulation`** (`simulation`) | Appends a new lesson of the chosen type to the ordered lesson list. |
| **Lesson Editor (Common Fields)** | **`Lesson Title`**, **`Type`** `<select>` (`text`, `code`, `quiz`, `simulation`), **`Order`** number input, **`Content (Markdown)`** textarea | Configures lesson title, type, sort order, and markdown instructions/notes. |
| **Code Challenge Fields** (`type = code`) | **`Starter Code`**, **`Reference Solution (private)`**, **`Test Cases`** (`+ Add Case` button; per case: **`Input`**, **`Expected Output`**, **`Hidden`** checkbox, trash delete icon) | Defines starter code, private solution, and visible/hidden test cases for grading. |
| **Quiz Fields** (`type = quiz`) | **`Quiz Questions`** (`+ Add Question` button; per question: **`Question prompt`**, **`Options (one per line)`**, **`Correct option:`** `<select>`, trash delete icon) | Authors multiple-choice quiz items. *(Note: an `explanation` field exists internally in state/default objects, but there is no rendered input box for it in the current UI.)* |
| **Simulation Fields** (`type = simulation`) | **`Local Simulation Path`** (placeholder `/simulations/sorting/index.html`) | Links a local interactive simulation HTML path. |
| **Lesson Actions** | **`Save Lesson`**, **`Remove Lesson`** | Saves edits to the active lesson or removes it from the course. |

##### Tab 2: `Live Preview` (`preview`)

| Element | Exact Behavior |
|---|---|
| **Course Header Preview** | Displays course title, description, and parsed learning objectives. |
| **Lesson Preview Cards** | Renders each ordered lesson's markdown content, dark syntax block for `starter_code` (`code` lessons), question count badge (`quiz` lessons), and simulation path code tag (`simulation` lessons). |

##### Tab 3: `Version History (<count>)` (`revisions`)

| Element | Exact Behavior |
|---|---|
| **Revision Rows** | Lists every published snapshot in immutable order: **`v<version_number>`**, **`Immutable Private Snapshot`** label, and localized **`published_at`** timestamp. |

### 2.3 Detailed Step-by-Step "How to Use" Workflows

#### A. Create a New Private Course
1. Navigate to **`Create`** (`/practice/create`). If signed out, click **`Sign In`** to authenticate and return automatically.
2. In the left **`My Private Courses`** sidebar, click **`New`**.
3. Enter a **`Title`** (required), select the primary **`Language`** (default `python`), and optionally add a **`Description`** and **`Learning Objectives (one per line)`**.
4. Click **`Create Private Course`**. The course appears in the sidebar with a **`Private`** lock badge and **`Draft`** status.

#### B. Add & Configure Lessons
1. Select your course in the left sidebar and ensure you are on the **`Course & Lessons Editor`** tab.
2. Click one of the 4 add buttons under **Ordered Lessons**:
   - **`+ Text / Notes`** for markdown study notes.
   - **`+ Code Challenge`** for coding exercises.
   - **`+ Quiz`** for multiple-choice checks.
   - **`+ Simulation`** for interactive HTML simulations.
3. Fill in **`Lesson Title`**, **`Order`**, and **`Content (Markdown)`**.
4. Configure type-specific fields:
   - **Code Challenge:** Enter **`Starter Code`**, **`Reference Solution (private)`**, and click **`+ Add Case`** for each test case (`Input`, `Expected Output`, check **`Hidden`** to hide it from previews/learners).
   - **Quiz:** Click **`+ Add Question`**, enter **`Question prompt`**, type each answer choice on its own line in **`Options (one per line)`**, and choose the right answer from **`Correct option:`**.
   - **Simulation:** Enter the relative path in **`Local Simulation Path`** (e.g., `/simulations/sorting/index.html`).
5. Click **`Save Lesson`** (and **`Save Course Details`** if you changed the course title/language/description/objectives).

#### C. Preview & Publish an Immutable Revision
1. Click the **`Live Preview`** tab to inspect markdown formatting, code blocks, quiz question counts, and simulation paths.
2. When ready, click **`Publish Private Revision`** in the active course header bar.
3. Open the **`Version History (<count>)`** tab to verify the new **`v<N>`** **`Immutable Private Snapshot`** and timestamp.

#### D. Delete a Lesson or Course
1. To remove a lesson, select it in **`Course & Lessons Editor`** and click **`Remove Lesson`**.
2. To delete the entire course, click **`Delete`** in the active course header bar and confirm in the danger dialog.

### 2.4 Edge Cases, Guards & Troubleshooting Table

| Symptom / Scenario | Cause | Resolution |
|---|---|---|
| Redirected to `/login?next=/practice/create` | Unauthenticated session or expired token (`401`). | Sign in; NexLab automatically returns you to `/practice/create`. |
| Cannot find a field to add quiz answer explanations | `explanation` exists in internal lesson state/defaults but is not rendered as a form input in the current JSX. | Put any explanation text inside the lesson's **`Content (Markdown)`** or as a follow-up **Text / Notes** lesson. |
| Course is not visible to other learners | All `/practice/create` courses are strictly private (`Strictly Private`). | To share runnable snippets publicly, use **`Playground`** (`/practice/playground`) → **`Share`**. |
| Revision history shows old content after editing | Published snapshots are immutable; edits remain in the draft until republished. | Click **`Publish Private Revision`** again to create the next version (`v<N+1>`). |

---

## 3. My Progress & Worldwide Coding Ladder (`/practice/progress`)

### Route, Sidebar Path & Access

| Attribute | Exact Detail |
|---|---|
| **Route** | `/practice/progress` (tab synced via URL query parameter **`?tab=`**: `overview`, `ladder`, `skills`, `activity`, `courses`) |
| **Sidebar Path** | Individual Learner Shell → **My Progress** (`activePage="progress"`) |
| **Header & Actions** | Title: **`My Progress`**; Subtitle: *"Track your progress, improve your skills, and climb the global leaderboard."*<br>Right header pill: user initials, full name, `@handle`, and **`Share Profile`** button (opens **`ShowcaseModal`**). |
| **Auth Guard** | Redirects unauthenticated visitors to `/login`. |
| **Error State** | Displays **`Unable to load growth analytics`** with a **`Retry`** button. |

---

### 3a. Tab 1: Overview (`?tab=overview`)

#### Complete UI & Options Reference Table

| Section / Control | Exact Labels & Values | Behavior |
|---|---|---|
| **Unified Rating & Level Hero Card** | • **`Platform Rating`**: rating number, `Top X% worldwide` (when ranked, solved > 0, and cohort ≥ 20), `Rank #N of M active learners`, or `Unranked · Complete challenges to rank`; weekly trend (`▲ +N this week` / `▼ N` / `Stable this week`)<br>• **Level Progress Ring**: `Lv <N>`, `<pct>%`, **`Level <N> · <levelName>`**, `<xp> / <nextXp> XP`, `<remaining> XP to Level <N+1>` (or `Max level achieved`)<br>• **Stats & Difficulty Mix**: **`Day Streak`**, **`Problems Solved`**, **`Accuracy`** (`%`), pills **`E`**, **`M`**, **`H`** | Real-time summary from `overview.standing` and `overview.difficulty_mix`. |
| **4 Interactive Highlight Cards** | 1. **`Top X% Platform Rank`** / **`Platform Standing`** → jumps to `Ladder & Ranks`<br>2. **`Active N-Day Streak`** / **`Start Daily Streak`** → jumps to `Activity & Trends`<br>3. **`Hard-tier Unlocked`** / **`Medium-tier Unlocked`** / **`Easy Tier Active`** → jumps to `Ladder & Ranks`<br>4. Fastest-solve highlight (or **`Start Your Score`**) → jumps to `Activity & Trends` | Click any card to jump to the corresponding analytics tab. |
| **Topic Proficiency Radar** | Dropdown filter pill with **4 options**: **`All Topics`**, **`Mastered`** (≥ 70), **`Proficient`** (50–69), **`Needs Practice`** (< 50).<br>Interactive SVG radar polygon (top 6 topics) + hover tooltip (`Mastery: %`, `Solved`, `Acc: %`) + **`Top Topics`** legend + **`Explore Complete Skills Map`** link (`skills` tab). | Clicking a radar vertex or legend row navigates to `/practice/library?topic=<name>`. |
| **Personalized Next Steps** | Up to 3 recommended problems (difficulty badge, title, reason/topic, **`Solve Now`** button → `/practice/library/<slug>`). Empty state shows **`Explore Practice Library`**. | Generated from weak concepts and accuracy history. |
| **Gate Target Banner** | **`Gate Target: Medium Difficulty Problems`** (`15 easy solves OR Rating ≥ 300`), **`Hard Difficulty Problems`** (`20 medium solves OR Rating ≥ 1,500`), or **`All Core Problem Tiers Unlocked`**. Progress bar + **`View Ladder`** button. | Navigates to the `Ladder & Ranks` tab. |
| **Enrolled / Recommended Courses** | Header: **`Enrolled Courses & Certifications`** (if any progress) or **`Recommended Courses & Certifications`**. Up to 3 cards with progress ring, `<solved> / <total> exercises`, **`Continue`** / **`Start`** button, and **`All Courses & Certificates`** link (`courses` tab). Empty state has **`Browse Course Catalog`**. | Clicking a card navigates to `/practice/<slug>`. |

#### Step-by-Step Workflows
1. **Filter the Topic Radar:** Click the **`All Topics`** pill inside **Topic Proficiency Radar** and choose **`Mastered`**, **`Proficient`**, or **`Needs Practice`**. Hover any vertex for exact mastery, solved count, and accuracy; click to jump directly to filtered library problems.
2. **Jump to Recommended Practice:** Under **Personalized Next Steps**, click **`Solve Now`** next to any problem to open it in the library solver.
3. **Check Your Next Unlock Gate:** Review the **`Gate Target`** progress bar at the bottom right; click **`View Ladder`** for full unlock requirements.

---

### 3b. Tab 2: Ladder & Ranks (`?tab=ladder`)

#### Complete UI & Options Reference Table

| Section / Control | Exact Labels & Values | Behavior |
|---|---|---|
| **Hero Header** | **`Platform Ladder & Ranks`** with Summit graphic | Introduces competitive standing and global comparison. |
| **Top Card 1: `Global Standing`** | Rating number (or `Unranked`), weekly delta chip, `Top X% worldwide` / `Global Rank #N`, shield ribbon badge, **`View Standings ↓`** button | Smooth-scrolls down to **`Worldwide Platform Standings`**. |
| **Top Card 2: `Level Progression`** | SVG progress ring (`Lv N`, `%`), XP bar, **`Practice for XP →`** button | Navigates to `/practice/library`. |
| **Top Card 3: `Key Stats`** | **`Day Streak`**, **`Problems Solved`**, **`Accuracy`** (`%`), **`E`** / **`M`** / **`H`** pills | Displays core competitive metrics. |
| **`Badges & Achievements (<earned>)`** | 6 catalog hexagonal badges: **`First Steps`** (`First solve`), **`Speed Demon`** (`Solve in < 5 min`), **`Beginner Badge`** (`Path completed`), **`Streak Master`** (`7-day streak`), **`100 Solves`** (`Century milestone`), **`Hard Hitter`** (`Solve 5 Hard`). **`View All →`** link. | Earned badges display colored gradient icons and `✓ Earned`; locked badges show a lock icon. `View All` navigates to `/practice/profile`. |
| **`Difficulty Distribution`** | Interactive SVG donut (`Total Solved` center count) + horizontal bars for **`Easy`** (green), **`Medium`** (amber), **`Hard`** (red) with exact counts and percentages. | Reflects solved problem split. |
| **`Tiered Content Progression`** | 4 tier cards + top alert pill (`Next: Medium Difficulty (X% unlocked)` / `Next: Hard Difficulty (X% unlocked)` / `All Core Problem Tiers Unlocked`):<br>• **`Easy Tier`**: always unlocked → **`Practice Easy →`**<br>• **`Medium Tier`**: **`15 easy solves OR Rating ≥ 300`** → **`Practice Medium →`** when unlocked<br>• **`Hard Tier`**: **`20 medium solves OR Rating ≥ 1,500`** → **`Practice Hard →`** when unlocked<br>• **`Contests Track`**: **`Level 3 OR Rating ≥ 500`** → **`Enter Contests →`** (`/practice/contests`) when unlocked | Shows exact solve/rating progress toward each gate. |
| **`Worldwide Platform Standings`** | • **Scope toggle pills**: **`Global`**, **`By Topic`**<br>• **Topic `<select>`** (shown only when `By Topic` is active; **10 options**): `Array`, `String`, `Hash Table`, `Two Pointers`, `Linked List`, `Tree`, `Graph`, `Dynamic Programming`, `Binary Search`, `Stack`<br>• **Period toggle pills**: **`Monthly`**, **`Weekly`**, **`All Time`** (default)<br>• **Leaderboard Table** (top 25 rows): columns **`#`**, **`Coder`** (highlights current user with **`(You)`** and rank 1 with 👑), **`Level`**, **`Rating`**, **`Solved`**, **`Streak`** | Fetches real-time standings via `getPlatformLeaderboard`. |

#### Step-by-Step Workflows
1. **Compare Worldwide Standings by Topic:** Click **`View Standings ↓`**, select the **`By Topic`** pill, choose a topic (e.g., **`Dynamic Programming`**), and toggle **`Weekly`**, **`Monthly`**, or **`All Time`**.
2. **Unlock Medium, Hard, or Contests:** Check **`Tiered Content Progression`** to see exact remaining solves or rating points. Once unlocked, click **`Practice Medium →`**, **`Practice Hard →`**, or **`Enter Contests →`**.

---

### 3c. Tab 3: Skills & Topics (`?tab=skills`)

#### Complete UI & Options Reference Table

| Section / Control | Exact Labels & Values | Behavior |
|---|---|---|
| **`Skill Reinforcement Targets`** | Up to 4 curated problem cards (title, reason/topic, difficulty badge, acceptance `%`, **`Solve →`** button) + **`View All →`** link (`/practice/library`). Empty state shows **`Browse Library Problems`**. | Targets weakest topics and low-accuracy areas. |
| **Search & Level Filter Bar** | • Search input: **`Search topics (e.g., Arrays, Dynamic Programming)...`**<br>• Level `<select>` with **5 options**: **`All Levels`**, **`Mastered (70+)`**, **`Proficient (50-69)`**, **`Learning (35-49)`**, **`Needs Work (<35)`** | Filters the 2-column topic mastery grid live. |
| **Topic Mastery Cards Grid** | Each card shows 2-letter icon badge, topic name, mastery band, percentage score (green `≥70`, amber `50–69`, orange `35–49`, red `<35`), progress bar, `Solved: <n> / Attempted: <n>`, and `Accuracy: <n>%`. | Defaults to 12 placeholder core concepts if the user has zero history. Clicking navigates to `/practice/library?topic=<name>`. |
| **Right Sidebar: `Skill Proficiency Radar`** | Interactive hexagon radar for top 6 topics with hover tooltip (`mastery` + `solved`). | Clicking any vertex opens that topic in the practice library. |
| **Right Sidebar: `Focus Areas (Weak Topics)`** | Ranked `#1`–`#5` lowest-mastery topics with score percentage. | Clicking opens `/practice/library?topic=<name>`. |

#### Step-by-Step Workflows
1. Type a keyword (e.g., `Graphs`) in the topic search box and select **`Needs Work (<35)`** to isolate weak areas.
2. Click any card in **`Focus Areas (Weak Topics)`** or any **`Skill Reinforcement Targets`** **`Solve →`** button to immediately drill that topic.

---

### 3d. Tab 4: Activity & Trends (`?tab=activity`)

#### Complete UI & Options Reference Table

| Section / Control | Exact Labels & Values | Behavior |
|---|---|---|
| **Top 4 Sparkline Metric Cards** | 1. **`Active Days`** (`Past 365 days`)<br>2. **`Current Streak`** (`All-time best: N days`)<br>3. **`Total Submissions`** (`Practice & Courses`)<br>4. **`Max Daily Solves`** (`on <YYYY-MM-DD>` or `No solves yet`) | Each displays an 8-week dynamic sparkline. |
| **`Year of Code Heatmap`** | • Year navigator: **`<`** (`Previous Year`), **`Jan <YYYY> - Dec <YYYY>`**, **`>`** (`Next Year`)<br>• 52-week × 7-day grid with floating hover tooltip (`<date>: <count> solve(s)`)<br>• 5-level purple legend (**`Less`** → **`More`**) + **`Total Submissions`** counter<br>• 4 Milestone Cards: **`Most Active Day`**, **`Active Days`**, **`Longest Streak`**, **`Current Streak`** | Queries `getActivity(365, year)` when browsing past/other years. |
| **`Skill Velocity & XP Trend`** | • Metric view pills: **`Cumulative`** (default), **`Daily`**<br>• Timeframe `<select>` (**3 options**): **`Last 3 Months`**, **`Last 6 Months`** (default), **`Last 12 Months`**<br>• Dual-axis interactive SVG chart (purple line = Problems Solved; amber area/line = XP Earned) with hover tooltip showing date, Solved, and XP. | Subsamples cleanly when >12 data points exist. |
| **`Precision & Accuracy`** | • 3 KPI boxes: **`Acceptance Rate`**, **`First-Try Solves`**, **`Avg Attempts/Solve`** (`—` if 0 submissions)<br>• 2 progress bars: **`Overall Submission Accuracy`**, **`First Attempt Accuracy`** | Powered by `getAccuracy()`. |
| **`Personal Bests & Records`** | 4 cards: **`Longest Streak`**, **`Peak Rating`** (`Platform ELO`), **`Fastest Solve`** (`<ms>ms`), **`Most in a Day`** (`solves` + date). | Real database personal records. |

#### Step-by-Step Workflows
1. Use the **`<`** / **`>`** arrows on **`Year of Code Heatmap`** to compare coding consistency across calendar years. Hover any cell to see exact solves on that date.
2. Under **`Skill Velocity & XP Trend`**, toggle between **`Cumulative`** and **`Daily`**, and switch the timeframe dropdown between **`Last 3 Months`**, **`Last 6 Months`**, and **`Last 12 Months`**.

---

### 3e. Tab 5: Courses & Certs (`?tab=courses`)

#### Complete UI & Options Reference Table

| Section / Control | Exact Labels & Values | Behavior |
|---|---|---|
| **Top 4 Metric Cards** | **`Enrolled Courses`** (`+N this month`), **`Completed Courses`** (`X% completion`), **`Total Exercises Solved`** (`Across all courses`), **`Verified Certificates`** | Live database totals. |
| **`Earned Verified Certificates (<count>)`** | Shown when ≥1 certificate exists. Each card displays certificate ID, **`Verified`** badge, course title, completion date, **`Download PDF`** button, and **`View`** button (opens Certificate Modal). | Credentials for completed courses. |
| **Search, Filters & Status Bar** | • Search input: **`Search courses or topics…`**<br>• Level `<select>`: **`All Levels`**, **`Beginner`** (`beginner`), **`Intermediate`** (`intermediate`), **`Advanced`** (`advanced`)<br>• Status `<select>`: **`All Status`** (`all`), **`In Progress`** (`in_progress`), **`Completed`** (`completed`), **`Not Started`** (`not_started`)<br>• Technology `<select>`: **`All Technologies`**, **`Python`** (`python`), **`Java`** (`java`), **`DSA`** (`dsa`), **`Web`** (`web`), **`SQL`** (`sql`), **`C++`** (`cpp`), **`AI`** (`ai`)<br>• Segmented status pills: **`All Courses`**, **`In Progress`**, **`Completed`**, **`Not Started`** | All filters combine with AND logic. Empty state includes **`Reset Filters`**. |
| **Sort Dropdown** | **`Recently Added`** (default), **`Progress: High to Low`**, **`Progress: Low to High`**, **`Alphabetical`**, **`Most Exercises`** | Reorders the 4-column Course Catalog grid. |
| **Course Card Actions** | • Main button: **`Start Course`** (`0%`), **`Continue Learning`** (`1–99%`), **`Review Course`** (`100%`)<br>• Bookmark button (persists locally in **`nexlab_bookmarked_courses`**)<br>• **`⋯`** Context Menu: **`Go to Course`**, **`Copy Link`** (`/practice/<slug>`), **`Certificate`** (shown only when `pct >= 100 || cert_eligible`) | Clicking anywhere on a card opens `/practice/<slug>`. |
| **Verified Certificate Modal** | • **Certificate Style selector** (all styles from `CERTIFICATE_VARIANT_LIST`, default **`executive_parchment`** — downloaded PDF matches the selected style)<br>• Live `<CertificateCanvas>` preview<br>• Action buttons: **`Download Official PDF`** / **`Generating PDF…`**, **`Copy Verify Link`** (`/verify/<certId>`), **`Open Verify Page`** (new tab), **`Close`** | Accessible from either `Earned Verified Certificates` → **`View`** or course card `⋯` → **`Certificate`**. |

#### Step-by-Step Workflows
1. **Filter & Bookmark Courses:** Search by title/tag or filter by level, technology, and status pills. Click the bookmark icon on any card to save it locally in your browser.
2. **Customize & Download a Verified Certificate:** Click **`View`** on an earned certificate (or `⋯` → **`Certificate`** on a 100% completed course). Choose your preferred **Certificate Style** pill, preview it live, and click **`Download Official PDF`**.
3. **Share Verification Link:** Click **`Copy Verify Link`** to copy `/verify/<certId>` for résumés or LinkedIn.

---

### 3f. Public Achievement Showcase Modal (`ShowcaseModal`)

Triggered by clicking **`Share Profile`** in the `/practice/progress` header. Press **`Escape`** or click outside to close.

| Control / Element | Exact Label & Behavior |
|---|---|
| **Visibility Toggle** | Switches between **`Public Showcase Active`** (*"Anyone with the share link can view your rank card"*) and **`Private Profile`** (*"Only you can see your analytics data"*). Calls `toggleShowcase(checked)` and returns the unique `profile_slug`. |
| **`Your Shareable Portfolio Link`** | Visible when public. Read-only URL `<origin>/u/<slug>` + **`Copy`** / **`Copied!`** button. |
| **Live Preview Card** | Displays `NEXLAB PLATFORM ATHLETE`, user name, `Level <N> · <levelName>`, **`Rating`**, **`Streak`**, and **`Badges`**. |
| **Bottom Buttons** | **`Open Live Showcase`** (opens `/u/<slug>` in a new tab when public) and **`Done`**. |

### 3.4 Edge Cases, Guards & Troubleshooting Table (`/practice/progress`)

| Symptom / Scenario | Cause | Resolution |
|---|---|---|
| Rating shows **`Unranked`** or no `Top X%` | User has `0` solved problems, rating `0`, or active cohort size `< 20`. | Solve at least 1 problem in `/practice/library` to enter the ranking pool. |
| `Unable to load growth analytics` | Network or API failure loading progress endpoints. | Click **`Retry`** on the error state card. |
| Bookmarked courses missing on another device | Bookmarks are saved in browser `localStorage` (`nexlab_bookmarked_courses`). | Re-bookmark on the new device if needed. |
| Certificate **`Download PDF`** fails | Transient blob generation error (toast: `Could not download certificate. Please try again.`). | Try again or open the certificate modal and download from there. |
| `Medium` or `Hard` tier stays locked despite solving problems | Wrong difficulty solved or threshold not met (`15 Easy / Rating ≥ 300` for Medium; `20 Medium / Rating ≥ 1,500` for Hard; `Lv 3 / Rating ≥ 500` for Contests). | Check exact progress counts in **`Ladder & Ranks`** → **`Tiered Content Progression`**. |

---

## 4. Profile, Preferences, Security & Billing (`/practice/profile`)

### Route, Sidebar Path & Access

| Attribute | Exact Detail |
|---|---|
| **Route** | `/practice/profile` (supports URL query **`?tab=`**: `overview`, `achievements`, `activity`, `preferences`, `security`, `billing`) |
| **Sidebar Path** | Individual Learner Shell → **Profile** (`activePage="Profile"`; browser title `Profile | NexLab`) |
| **Auth Guard** | Redirects unauthenticated visitors to `/login`. |
| **Hero Banner Card** | Avatar/initials + camera icon (opens Edit Profile modal), full name, plan pill (**`NexLab Platform Free`** / **`NexLab Pro`** / **`NexLab Ultimate`**), **`Edit Profile`** button, `@handle`, **`Platform User`** role badge, bio, `Joined <Month Year>`, location (default `Global`), safe website link, and quote (*"Consistency turns problems into progress."*). |
| **Top Quick Stats Row** | Hidden on the **`Billing`** tab. Displays **`Total XP`**, **`Unique Problems Solved`**, **`Unsolved Attempts`**, and **`Practice Submissions`**. |

#### `Edit Profile Information` Modal (accessible from Hero Banner & Overview Tab)

| Field Label | Element Type | Validation & Behavior |
|---|---|---|
| **`Full Name`** | Text input | **Required** |
| **`About / Bio`** | Textarea | Optional bio displayed on hero card |
| **`Phone Number`** | Text input | Optional contact number |
| **`Location`** | Text input | Optional location (defaults to `Global` on banner if blank) |
| **`Personal Website / Portfolio`** | URL input | Validated as safe URL before rendering link |
| **`Cancel`** / **`Save Changes`** | Buttons | Discards or saves profile changes |

---

### 4a. Tab 1: Overview (`?tab=overview`)

| Section / Control | Exact Options & Behavior |
|---|---|
| **`Progress Overview`** | Time-window `<select>` (**3 options**): **`Last 30 Days`** (default), **`Last 90 Days`**, **`All Time`**. Displays 4 radial SVG gauges: **`Easy`**, **`Medium`**, **`Hard`**, **`Acceptance Rate`**. |
| **`Activity Heatmap`** | Range `<select>` (**2 options**): **`Past 12 Months`** (default, 52 weeks), **`Past 6 Months`** (26 weeks). Shows 5-intensity purple scale (**`Less`** → **`More`**) and total activities count. |
| **`Recent Activity`** | Displays top 5 submissions + **`View All`** button (switches to the **`Activity`** tab). |
| **`Account Information`** | 7 read-only account rows + **`Edit`** button (opens **`Edit Profile Information`** modal). |

---

### 4b. Tab 2: Achievements (`?tab=achievements`)

| Section / Control | Exact Options & Behavior |
|---|---|
| **`Platform Rating & Standing`** | 4-metric banner: **`Rating`**, **`Level`**, **`Global Rank`**, **`Active Streak`**. |
| **`Public Showcase Profile`** | Toggle switch enabling/disabling public profile visibility. When enabled, reveals the `/u/<slug>` URL and **`Copy Link`** button. |
| **`Badges & Milestones`** | Shows **`<earned> of 8 Unlocked`**: **`First Steps`**, **`Week Warrior`**, **`Month Master`**, **`Easy Mode`**, **`Rising Star`**, **`Diamond Coder`**, **`Centurion`**, **`Speed Demon`**. |
| **`Verified Certificates`** | Lists earned course certificates, each with a **`PDF`** download button. |

---

### 4c. Tab 3: Activity (`?tab=activity`)

| Section / Control | Exact Options & Behavior |
|---|---|
| **`Full Submissions History`** | Fetches latest **20 submissions**. |
| **Filter Pills** | **`All`**, **`Solved`**, **`Attempted`** |
| **9-Column Table** | **`Status`**, **`Problem Title`** (clickable link to `/practice/library/<slug>`), **`Difficulty`**, **`Topic`**, **`Language`**, **`Test Cases`**, **`Runtime`**, **`XP`**, **`Submitted`**. |

---

### 4d. Tab 4: Preferences (`?tab=preferences`)

> **Important:** All preferences on this tab are saved locally in browser **`localStorage` (`nexlab_prefs`) on this device only** — they do not sync across different browsers or computers.

| Field Label | Element Type | Default | Exact Options |
|---|---|---|---|
| **`Default Programming Language`** | `<select>` | `python` | `python` (`Python 3 (Recommended)`), `cpp` (`C++ (GCC 12)`), `java` (`Java (OpenJDK 17)`), `javascript` (`JavaScript (Node.js 20)`) |
| **`Code Editor Theme`** | `<select>` | `dark` | `dark` (`NexLab Dark`), `light` (`Sleek Clean Light`), `monokai` (`Monokai Pro`) |
| **`Font Size`** | `<select>` | `14px` | `13px` (`Compact`), `14px` (`Standard`), `16px` (`Comfortable`) |
| **`AI Hint Assistant Guidance`** | `<select>` | `socratic` | `socratic` (`Socratic`), `balanced` (`Balanced`), `detailed` (`In-Depth`) |
| **`Daily Practice Reminders`** | Toggle | **`On` (`true`)** | Enables/disables daily reminder preference on this device. |
| **`Streak Protection Alerts`** | Toggle | **`On` (`true`)** | Enables/disables streak alert preference on this device. |
| **`Save Preferences (this device)`** | Primary button | — | Writes all 6 values to `localStorage.nexlab_prefs`. |

---

### 4e. Tab 5: Security (`?tab=security`)

| Section / Control | Fields / Buttons | Validation & Exact Behavior |
|---|---|---|
| **`Change Password`** | **`Current Password`**, **`New Password`** (**min 8 chars**), **`Confirm New Password`** (all with show/hide eye toggles) + **`Update Password`** button | Validates length ≥ 8 and password match before calling password update API. |
| **`Two-Factor Authentication`** | Toggle switch | • **Enabling**: opens **`TwoFactorSetupModal`** to scan/verify TOTP setup.<br>• **Disabling**: opens **`promptDialog`** requesting your **password or 6-digit TOTP code**. |
| **`Active Sessions`** | Session list | Shows **`This device`** / **`Current Device`**. |
| **`Export My Account Data`** | Button | Downloads a JSON archive named **`nexlab_account_export_<id>.json`**. |
| **`Sign Out`** | Button | Logs out of the current session. |

---

### 4f. Tab 6: Billing (`?tab=billing`)

| Section / Control | Exact Options, Prices & Behavior |
|---|---|
| **Pending Upgrade Banner** | Amber banner shown when an upgrade request awaits review: *"Your NexLab Pro upgrade request is pending review."* |
| **`Billing cycle` Toggle** | **`Monthly`** \| **`Yearly Save 20%`** |
| **3-Tier Plan Cards** *(dynamic API values with fallback defaults)* | • **`NexLab Platform Free`** (`basic`): **`₹0`** · **`15`** AI calls/day · **`60`** runs/day<br>• **`NexLab Pro`** (`pro`, **`Most Popular`** badge): **`₹499`/mo** or **`₹399`/mo yearly (`₹4,788`/yr)** · **`100`** AI calls/day · **`300`** runs/day<br>• **`NexLab Ultimate`** (`ultimate`, **`Power Learners`** badge): **`₹999`/mo** or **`₹799`/mo yearly (`₹9,588`/yr)** · **`300`** AI calls/day · **`1,000`** runs/day<br>Clicking the plan CTA submits **`POST /platform-user/billing/upgrade-request`**. |
| **`Invoices & Upgrade Requests` Table** | Columns: **`Date`**, **`Description`**, **`Amount`**, **`Status`**, **`Action`** (**`Download`** printable HTML receipt). |

### Detailed Step-by-Step "How to Use" Workflows (`/practice/profile`)

1. **Edit Your Profile Details:** Click **`Edit Profile`** (or the avatar camera button, or **`Edit`** in Account Information), update **`Full Name`**, **`About / Bio`**, **`Phone Number`**, **`Location`**, or **`Personal Website / Portfolio`**, and click **`Save Changes`**.
2. **Enable or Disable Two-Factor Authentication (2FA):** Open **`Security`** tab → toggle **`Two-Factor Authentication`**. Follow **`TwoFactorSetupModal`** to enable. To disable, toggle it off and enter your **password or 6-digit TOTP code** in the prompt dialog.
3. **Export Your Account Data:** Open **`Security`** tab → click **`Export My Account Data`** to download **`nexlab_account_export_<id>.json`**.
4. **Update Device Preferences:** Open **`Preferences`** tab → adjust default language, editor theme, font size, AI hint mode, and reminder toggles → click **`Save Preferences (this device)`**.
5. **Request a Plan Upgrade & Download Receipts:** Open **`Billing`** tab → choose **`Monthly`** or **`Yearly Save 20%`** → click the upgrade button on **`NexLab Pro`** or **`NexLab Ultimate`** to submit an upgrade request. Once invoices appear in **`Invoices & Upgrade Requests`**, click **`Download`** to save a printable HTML receipt.

### Edge Cases, Guards & Troubleshooting Table (`/practice/profile`)

| Symptom / Scenario | Cause | Resolution |
|---|---|---|
| Top KPI quick-stats row disappears | By design, quick stats are hidden on the **`Billing`** tab. | Switch to any of the other 5 tabs to view KPIs. |
| Preferences reset on a new browser/device | Preferences are stored only in `localStorage` (`nexlab_prefs`). | Re-apply and click **`Save Preferences (this device)`** on each device. |
| Password update rejected | New password is shorter than **8 characters** or does not match confirmation. | Ensure both fields match and contain at least 8 characters. |
| Upgrade stays in pending state | Requests submitted via `/platform-user/billing/upgrade-request` require review before plan activation. | Wait for the amber pending banner to clear, or contact Support (`/practice/support` → category **`Billing & Invoices`**). |
| Activity tab only shows 20 submissions | Table fetches the latest **20 submissions** only. | Use **`My Progress`** → **`Activity & Trends`** for full-year totals and heatmaps. |

---

## 5. Help, Support & Bug Reporting (`/practice/support`)

### 5.1 Route, Sidebar Path & Access

| Attribute | Exact Detail |
|---|---|
| **Route** | `/practice/support` |
| **Sidebar Path** | Individual Learner Shell → **Support** (`activePage="Support"`) |
| **Header & Actions** | Title: **`Help, Support & Bug Reporting`**; top-right **`Refresh`** button (reloads ticket list). |
| **Auth Guard** | Redirects unauthenticated visitors to `/login`. |

### 5.2 Complete UI & Options Reference Table

#### New Ticket / Bug Report Form

| Field Label / ID | Element Type | Default / Validation | Exact Options / Behavior |
|---|---|---|---|
| **`Subject`** (`id="support-subject"`) | Text input | **Required**, `maxLength={255}` | Concise summary of the issue. |
| **`Category`** (`id="support-category"`) | `<select>` | Default: **`bug`** | **7 options:**<br>• `bug` — **`Bug Report`**<br>• `technical` — **`Technical Issue`**<br>• `billing` — **`Billing & Invoices`**<br>• `certificates` — **`Certificates`**<br>• `feature_request` — **`Feature Request`**<br>• `account` — **`Account & Access`**<br>• `general` — **`General Question`** |
| **`Priority`** (`id="support-priority"`) | `<select>` | Default: **`medium`** | **4 options:**<br>• `low` — **`Low`**<br>• `medium` — **`Medium`**<br>• `high` — **`High`**<br>• `urgent` — **`Urgent`** |
| **`Message`** (`id="support-message"`) | Textarea (`rows={5}`) | **Required**, `maxLength={5000}` | Detailed description and reproduction steps. |
| **`Attach diagnostic context (current page, browser, viewport)`** | Checkbox | Default: **`checked` (`true`)** | Automatically attaches `route`, `user_agent`, `viewport`, and `timestamp` to help engineers diagnose bugs faster. |
| **`Submit Ticket`** / **`Submitting…`** | Primary button | Disabled while submitting | Creates the ticket, refreshes **`My Tickets`**, and clears the form. |

#### `My Tickets (<count>)` List & Filter Bar

| Control / Element | Exact Options / Display | Behavior |
|---|---|---|
| **Search Box** | Placeholder: **`Search tickets…`** | Filters tickets by `subject`, `ticket_number`, or `category`. |
| **5 Status Filter Pills** | **`All`** (`all`), **`Open`** (`open`), **`In Progress`** (`in_progress`), **`Resolved`** (`resolved`), **`Closed`** (`closed`) | Filters the visible ticket list by lifecycle status. |
| **Ticket Card Fields** | `ticket_number`, `subject`, status badge, priority badge, `Category: <label>`, reply count, SLA badge (**`SLA overdue`** / **`SLA due in Xd/Xh`**), `Updated <datetime>` | Clicking any card opens the **Ticket Thread Detail Slide-Over Drawer**. |

#### Ticket Thread Detail Slide-Over Drawer (`role="dialog"`)

| Element | Exact Label / Behavior |
|---|---|
| **Header** | `ticket_number`, status badge, `subject`, close button (pressing **`Escape`** also closes the drawer). |
| **Thread Body** | Original ticket message followed by chronological replies labeled **`You`** (learner) vs **`<name> (Support)`** (agent). |
| **Reply Box** | Textarea placeholder: **`Write a reply to support…`** |
| **Action Buttons** | **`Close Ticket`** (shown when active) / **`Reopen Ticket`** (shown when closed), and **`Send Reply`**. |

#### Quick FAQ Accordion

| Element | Exact Behavior |
|---|---|
| **Dynamic FAQ Source** | Fetches **`/help/faqs?audience=platform_user`** and explicitly filters out admin-only bulk upload/CSV FAQs. |
| **Built-In Fallback** | If the API returns empty/fails, displays **4 built-in FAQs** grouped under: **`Execution`**, **`Billing`**, **`Account`**, and **`Progress`**. |

### 5.3 Detailed Step-by-Step "How to Use" Workflows

#### A. Submit a Bug Report or Support Ticket
1. Navigate to **`Support`** (`/practice/support`).
2. Enter a clear **`Subject`** (up to 255 characters).
3. Choose the matching **`Category`** (e.g., **`Bug Report`**, **`Billing & Invoices`**, or **`Certificates`**).
4. Set **`Priority`** (**`Low`**, **`Medium`**, **`High`**, or **`Urgent`**).
5. Write your detailed **`Message`** (up to 5,000 characters), including steps to reproduce any error.
6. Leave **`Attach diagnostic context (current page, browser, viewport)`** checked unless you have a reason to omit browser metadata.
7. Click **`Submit Ticket`**. Wait for the button to switch from **`Submitting…`** back to **`Submit Ticket`**; your new ticket appears under **`My Tickets`**.

#### B. Track, Reply To, Close, or Reopen a Ticket
1. Use **`Search tickets…`** or the **5 status pills** (**`All`**, **`Open`**, **`In Progress`**, **`Resolved`**, **`Closed`**) to find your ticket.
2. Click the ticket card to open the **Slide-Over Thread Drawer**.
3. Read support replies (marked **`<name> (Support)`**).
4. Type a follow-up in **`Write a reply to support…`** and click **`Send Reply`**.
5. When your issue is solved, click **`Close Ticket`**. If the problem recurs, reopen the drawer and click **`Reopen Ticket`**.
6. Press **`Escape`** or click outside the drawer to close it.

#### C. Check Quick FAQs Before Opening a Ticket
1. Scroll to the **Quick FAQ** accordion at the bottom of `/practice/support`.
2. Click any question under **`Execution`**, **`Billing`**, **`Account`**, or **`Progress`** (or live platform FAQs) to expand its answer.

### 5.4 Edge Cases, Guards & Troubleshooting Table

| Symptom / Scenario | Cause | Resolution |
|---|---|---|
| **`Submit Ticket`** does not submit | `Subject` or `Message` is blank, or exceeds `255` / `5,000` characters. | Shorten or complete both required fields before submitting. |
| Ticket shows **`SLA overdue`** badge | Response target window elapsed before support resolution. | Open the ticket drawer and post a follow-up reply to bump visibility. |
| Missing admin bulk-upload FAQs | `/practice/support` intentionally filters out admin-only CSV/bulk-upload FAQs for `platform_user` accounts. | Expected behavior — Individual Learner accounts only see learner-relevant FAQs. |
| Ticket list looks stale after receiving an email notification | Browser view was not re-fetched. | Click the **`Refresh`** button in the top-right header of `/practice/support`. |

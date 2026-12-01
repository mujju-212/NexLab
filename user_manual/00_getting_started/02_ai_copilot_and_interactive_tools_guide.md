# Chapter 02 — AI Copilot & Interactive Tools Guide

> **Applies to:** All NexLab Roles (Platform Admin, Institution Admin, Instructor, Student, Individual Learner)  
> **Quick Shortcuts:** **`Ctrl + /`** (`Cmd + /` on macOS) toggles AI Copilot · **`Ctrl + K`** (`⌘K` on macOS) focuses Global Search · **`Ctrl + Enter`** (`Cmd + Enter`) runs code · **`Ctrl + S`** (`Cmd + S`) saves compiler files · **`Escape`** closes the topmost modal/drawer.

This chapter is the complete, click-by-click reference for every shared AI and interactive tool in NexLab:

1. **NexLab AI Copilot** (`AgentChatPanel` & `AgentRichBlocks`)
2. **NexLab Code Editor** *(custom zero-dependency editor — not Monaco)*
3. **Compiler Playground** (3-column IDE with Docker sandbox & live HTML/CSS preview)
4. **CodeVisualizer** (step-through execution tracer with scopes, call stack & zoom)
5. **Interactive Course Simulations** (53 zero-CDN HTML virtual labs)
6. **Global Keyboard Shortcuts & Command Search** (`Ctrl+K`, `Ctrl+/`, `Esc`)

---

## Tool 1: NexLab AI Copilot

### 1.1 Where It Appears & Role Availability

The floating **Ask AI** launcher appears in the bottom-right corner across all five portals (it auto-hides whenever a page modal/overlay is open so it never blocks dialogs, and can also be triggered from any topbar button or **`Ctrl + /`** / **`Cmd + /`**).

| Role | Portal Branding & Badge | Modes Available | Locked / Disabled States |
| --- | --- | --- | --- |
| **Student** | **NexLab Socratic AI** · `Socratic Tutor` | **Chat only** *(banner: `Socratic Learning Contract Active — Guided Hints & Study Tools`)* | **Agent & Action Mode** disabled. During an **active exam**, emits **zero code blocks, snippets, or direct answers**. Cannot bypass anti-cheat non-leakage. |
| **Individual Learner** (`platform_user`) | **NexLab Coding Coach** · `Self-Learner AI` | **Chat only** *(banner: `Socratic Learning Contract Active — Guided Hints & Study Tools`)* | **Agent & Action Mode** disabled. Spoiler-free Socratic guardrails enforced on all coding help requests. |
| **Instructor** | **NexLab Teaching Copilot** · `v2.0 Instructor` | **Knowledge & Analytics** + **Agent & Action Mode** | Scoped strictly to **assigned sections & subjects**. Cannot run platform-wide config or tenant actions. High-impact mutations require confirmation card. |
| **Institution Admin** | **NexLab AI Copilot** · `v2.0 Admin` | **Knowledge & Analytics** + **Agent & Action Mode** | Scoped strictly to **own institution tenant**. Cannot access cross-tenant telemetry or global `PlatformConfig`. |
| **Platform Admin** (`admin` / `platform_admin`) | **NexLab Platform Copilot** · `Super Admin` | **Knowledge & Analytics** + **Agent & Action Mode** | All state-changing actions still require **HITL confirmation**. Cannot self-approve own queued requests in the Approval Queue. |

> **Governance Lock:** If an institution disables AI via governance policy, sending a message returns HTTP `403` with: *`AI assistance is currently disabled by institution governance policy.`*

---

### 1.2 Every UI Control, Tab, Dropdown, Toggle & Button

#### A. Header, Layout & Context Bar Controls

| Control / Exact Label | Element Type | Options / Limits / Behavior |
| --- | --- | --- |
| **Ask AI** *(floating bottom-right)* | Button | Opens the Copilot panel. Tooltip: `<Role Launcher Label> — Ctrl+/`. Hidden automatically when another modal/overlay has `aria-modal="true"`. |
| **Resize handle** *(left edge, Docked mode)* | Drag separator | Desktop (`≥ 1024 px`) only. Drag horizontally to resize sidebar between **320 px and 580 px** (default **390 px**; saved to `localStorage`). |
| **Conversation History** *(clock icon)* | Toggle button | Opens/closes the **Past Chats** sidebar drawer. |
| **RAG Document Library** *(document icon)* | Button | Opens the **Knowledge Base & RAG Index** drawer. Highlighted when a document is attached. |
| **Manage AI Long-Term Memory** *(brain icon)* | Toggle button | Opens/closes the **AI Long-Term Memory** drawer. |
| **Toggle Docked or Hover Mode** *(panel/layers icon)* | Toggle button | Switches between **Docked Sidebar** (`docked`, shifts main page right) and **Hover / Peek Drawer** (`hover`, floats over page). Exits expanded full view when toggled. |
| **Expand Full View / Exit Full View** *(maximize/minimize icon)* | Toggle button | Toggles full-screen expanded Copilot view. |
| **Close (`×`)** | Button | Closes the Copilot panel (also triggered by **`Escape`** once nested drawers are closed). |
| **Knowledge & Analytics** / **Agent & Action Mode** | Mode switcher tabs | Shown only for **Instructor**, **Institution Admin**, and **Platform Admin**. Preserves separate remembered session IDs per mode. |
| **`Seeing: <Active Screen>`** | Status pill | Live screen awareness pushed via `useRegisterCopilotContext` (150 ms debounce). Displays active experiment, exercise, problem slug, page title, or route + uppercase language chip (e.g., `PYTHON`). |
| **Daily Quota Badge** | Status pill | Displays `<used>/<limit> today · <Tier>` (or `<used> today · Platform Admin`). Turns **red** when **≤ 2** daily calls remain. |

#### B. Past Chats Sidebar Controls

| Control / Exact Label | Element Type | Behavior |
| --- | --- | --- |
| **+ New Conversation** | Button | Clears the active thread for the current mode and returns to the role-tailored starter suggestions. |
| **All (`N`)** / **Knowledge (`N`)** / **Agent (`N`)** | Filter pills | *(Admin & Instructor only)* Filters conversation history by mode. |
| **Pin / Unpin thread** | Icon button | Pins a thread to the top of the list (shows `Pinned` badge). |
| **Rename thread** *(pencil icon)* | Icon button → Input | Inline text edit. **`Enter`** commits; **`Escape`** cancels. |
| **Delete thread** *(trash icon)* | Icon button | Permanently deletes the conversation. If active, starts a fresh conversation. |

#### C. RAG Document Library Drawer Controls

| Control / Exact Label | Element Type | Accepted Formats / Limits / Behavior |
| --- | --- | --- |
| **Visibility: Private (only me)** / **Share with Institution** | Toggle pills | *(Institution & Platform Admins only)* Controls whether uploaded documents are visible only to you or shared across your tenant. |
| **Upload Document (`.pdf, .docx, .xlsx, .csv, .md`)** | File picker button | Accepts `.pdf`, `.docx`, `.xlsx`, `.csv`, `.md`, `.txt`, `.png`, `.jpg`, `.jpeg`, `.webp`. Shows **`Indexing Document...`** while chunking/embedding and auto-attaches on success. |
| **Attach for RAG / Attached** | Toggle pill | Attaches or detaches a single indexed document as active RAG context (`doc_id`). |
| **Delete document** *(trash icon)* | Icon button | Deletes the indexed document and detaches it if active. |

#### D. AI Long-Term Memory Drawer Controls

| Control / Exact Label | Element Type | Options / Behavior |
| --- | --- | --- |
| **Category dropdown** | `<select>` | **`Preference`** (`preference`), **`Goal`** (`goal`), **`Learning Style`** (`learning_style`), **`Workflow`** (`workflow`). |
| **Memory input** | Text input | Placeholder: `e.g. Prefer Python 3 examples with Big-O notes...`. Press **`Enter`** or click **Save**. |
| **Active / Paused** | Toggle button | Enables or pauses a memory item without deleting it (paused items appear faded at 55% opacity). |
| **Delete memory** *(trash icon)* | Icon button | Permanently removes the memory entry. |

#### E. Composer & Message Controls

| Control / Exact Label | Element Type | Limits / Exact Behavior |
| --- | --- | --- |
| **Web Search / Web: Active** | Toggle pill | Toggles live web grounding (`web_search: true/false`). |
| **Attach Doc** *(or active doc chip)* | Button / Chip | Opens RAG Document Library; when attached, shows filename with **`×`** to detach. |
| **Image** *(or `Image (N)`)* | Button + Clipboard paste | Accepts **PNG, JPEG, WEBP**, max **4 MB** per file, up to **4 images** per message (older entries beyond 3 kept + new). Supports direct **`Ctrl+V` / `Cmd+V`** screenshot paste inside the textarea. |
| **Async Job** | Button | *(Instructor & Admin only)* Launches a background job (`bulk_autograde` for instructors, `report_export` for admins) with a live progress card (`0–100%`, polled every **1.5 s**). |
| **Prompt textarea** | Textarea | **`Enter`** sends (respects IME composition); **`Shift + Enter`** inserts a newline. Supports paste of clipboard images. |
| **Voice input** *(mic icon)* | Toggle button | Uses browser Web Speech API (Chrome, Edge, Safari). Disabled at 40% opacity on unsupported browsers. |
| **Send** *(paper plane icon)* | Submit button | Enabled when text is non-empty **or** ≥ 1 image is attached. |
| **Stop generating** *(square icon)* | Button | Replaces Send while busy. Aborts the SSE stream, cancels the server run, and logs `Generation stopped.` |
| **Helpful? 👍 / 👎** | Feedback buttons | Appears under saved assistant replies. Clicking again clears the rating. Downvotes are flagged for **Trace Inspector** review. |
| **Proactive Nudges Strip** | Pills (max **3**) | Click any nudge pill to immediately submit its prompt; click **`×`** to dismiss it. |

#### F. HITL Approval Card Controls (32 Registered Action Types)

Shown inside assistant messages whenever **Agent & Action Mode** proposes a state-changing action (e.g., `schedule_lab_session`, `create_user`, `institution_bulk_import_users_confirmed`, `instructor_create_experiment`, `instructor_bulk_autograde`, `admin_force_logout`, `platform_provision_institution`, `platform_update_config`).

| Control / Exact Label | Element Type | Exact Behavior |
| --- | --- | --- |
| **Edit Fields / Done Editing** | Toggle button | Switches flat fields, `args` fields, and CSV preview cells (`name`, `email`) into live editable inputs. Shows **`Edited before apply`** badge when modified. |
| **Reset** | Button | Appears after edits; restores the card's original proposed payload. |
| **CSV Repair Preview** *(bulk imports)* | Table + pills | Shows **`Valid`**, **`Auto-Repaired`**, and **`Flagged`** counts, **`Quota check`**, up to 5 inline `before → after` auto-repairs, and up to 8 editable preview rows. |
| **Send to Approval Queue** | Button | *(Instructor, Institution Admin, Platform Admin)* Queues the action for peer/admin review with a tracking reference (e.g., `#A1B2C3D4`) and expiration timestamp (**24 h** default, range `1–168 h`). Disables **Confirm & Apply**. |
| **Dismiss** | Button | Cancels the proposed run and appends `*(Action proposal dismissed)*`. |
| **Confirm & Apply** | Primary button | Executes the action (passing any edits and `preview_digest`), refreshes studio views, and displays **`Executed & Recorded in Audit Log`**. |

#### G. Rich Output Blocks & Citation Pills

| Block Type | Visual Element | Limits / Interactive Behavior |
| --- | --- | --- |
| **`kpi_grid`** | Colored KPI tiles (`violet`, `emerald`, `amber`, `rose`, `slate`) | Up to **6** visible tiles (`+N more` footer if exceeded). |
| **`bar_chart`** | Horizontal progress bars with unit labels | Up to **8** visible bars; negative values render in rose with right border. |
| **`data_table`** | Scrollable table | Up to **15** visible rows (`+N more rows` footer if exceeded). |
| **`followups`** | Quick-prompt chips | Up to **4** clickable chips; clicking immediately sends that follow-up. |
| **`editor_annotations`** | Severity-coded line cards + **Highlight in Editor** | Up to **6** visible items. Clicking **Highlight in Editor** pushes line markers directly into the active `CodeEditor`. |
| **Code blocks** | Syntax-labeled block + **Copy** button | One-click clipboard copy (`Copied` feedback for 1.8 s). |
| **Generated Deliverables** | Card with `<title>.<format>` + **Download** button | Downloads AI-generated files (e.g., CSV reports, study sheets). |
| **Sources & References** | Document (`rag-citation-chip`) & web (`web-citation-chip`) pills | Clicking any document pill with an excerpt expands the quoted passage (`filename · p.<page> · <section>`) inline with an **Open** link when available. |

---

### 1.3 Step-by-Step Workflows — AI Copilot

#### Workflow A: Opening Copilot & Switching Threads
1. Press **`Ctrl + /`** (`Cmd + /` on macOS) or click the floating **Ask AI** button.
2. Verify the context bar shows **`Seeing: <Your Page>`**.
3. Click the **History** icon in the header.
4. *(Instructor/Admin)* Click **All**, **Knowledge**, or **Agent** to filter threads.
5. Click any saved thread to load its messages, **or** click **+ New Conversation** to start fresh.
6. Hover a thread to **Pin**, **Rename** (`Enter` to save, `Esc` to cancel), or **Delete**.

#### Workflow B: Requesting Socratic Hints Without Spoiling Solutions (Student / Individual Learner)
1. Open your lab experiment, practice problem, or Compiler file so the context bar shows **`Seeing: <Title>`** and your active language.
2. Press **`Ctrl + /`** to open **NexLab Socratic AI** / **NexLab Coding Coach**.
3. Type a focused prompt such as:
   - `"Give me a Level 1 Socratic hint for my current lab code"`
   - `"Why does my loop fail on an empty input? Highlight the line without giving me the fix."`
4. If the reply includes an **Inline Socratic Diagnostics** block, click **Highlight in Editor** to pin line markers directly above your code.
5. Click a line chip (e.g., **`L4`**) in the editor bar to jump to that line and reason through the fix.

#### Workflow C: Approving, Editing, Queueing, or Rejecting an AI Tool Action (Instructor / Admin)
1. Click **Agent & Action Mode** in the Copilot header.
2. Describe the action (e.g., `"/schedule Schedule weekly Tue/Thu 10 AM lab sessions for Section A for the next 8 weeks"` or upload a roster CSV).
3. Wait for the **Execution Plan** checklist and **Action Confirmation Card** to appear.
4. *(Optional)* Click **Edit Fields**, tweak any field or CSV cell, and click **Done Editing** (verify **`Edited before apply`** appears).
5. Choose one:
   - Click **Confirm & Apply** to run immediately and log **`Executed & Recorded in Audit Log`**.
   - Click **Send to Approval Queue** to route for review (a **`Queued for Approval (#REF)`** badge appears; remember you cannot approve your own queued item).
   - Click **Dismiss** to cancel without making any changes.

#### Workflow D: Grounding Answers with a RAG Document & Verifying Citations
1. Click **Attach Doc** above the message box.
2. *(Admins)* Select **Private (only me)** or **Share with Institution**.
3. Click **Upload Document** and pick a supported file (`.pdf`, `.docx`, `.xlsx`, `.csv`, `.md`, `.txt`, or image).
4. Once indexed, the document chip appears above the composer. Ask your question.
5. Scroll to **Sources & References (`N`)** beneath the answer and click a document chip to expand and verify the exact excerpt and page number.

---

## Tool 2: NexLab Code Editor

> **Note:** NexLab uses a **custom zero-dependency Code Editor** (transparent `<textarea>` layered over a syntax-highlighted `<pre>` backdrop with a scroll-synced line-number gutter), **not Monaco Editor**. This preserves instant load times and native browser undo/redo (`Ctrl+Z`).

### 2.1 Where It Appears & Role Availability
Shared across **Student** labs & Compiler, **Individual Learner** practice & Compiler, **Instructor** Compiler & experiment authoring, and **Exam** coding questions. Read-only mode (`readOnly={true}`) is enforced when viewing locked/submitted attempts.

### 2.2 Every Shortcut, Mode & Control

| Shortcut / Feature | Exact Behavior |
| --- | --- |
| **`Ctrl / Cmd + Enter`** | Runs code (calls `onRun`, or refreshes live preview for HTML/CSS). Works even in `readOnly` mode if wired. |
| **`Ctrl / Cmd + /`** | Toggles line comments across all touched lines using the active language's `line_comment` marker (`#`, `//`, or `--`). |
| **`Tab`** *(no newline selected)* | Advances to the next **4-space** tab stop. |
| **`Tab`** *(multi-line selection)* | Indents every non-empty selected line by **4 spaces**. |
| **`Shift + Tab`** | Outdents every selected line by up to 4 spaces (or 1 tab). |
| **`Enter`** | Carries current line indentation; adds +4 spaces after `(`, `[`, `{`, or `:`; if pressed between an empty pair (e.g., `{|}`), expands to a 3-line indented block. |
| **`Backspace`** | Inside an empty pair (`()`, `[]`, `{}`, `""`, `''`, `` `` ``), deletes **both** characters at once. |
| **Auto-pair & wrap** | Typing `(`, `[`, `{`, `"`, `'`, or `` ` `` wraps highlighted text or inserts the closing pair (skipped mid-word for quotes so `don't` never becomes `don"t`). Typing an existing closer steps over it. |
| **Syntax Highlighter Modes (`10`)** | `python`, `clike` (C, C++, C#, Java, Kotlin, Go, Rust, Swift), `javascript` (JS/TS), `sql`, `shell`, `r`, `ruby`, `php`, `matlab`, `plain`. |
| **Themes** | **`dark`** (default) and **`light`**. |
| **Editor Defaults** | 4-space tab size, UTF-8, `wrap="off"` (horizontal scroll), spellcheck/autocomplete/autocorrect/autocapitalize all disabled. |
| **AI Inline Diagnostics Bar** | Appears when Copilot sends `nexlab:editor-annotations`. Click any **`L<line>`** chip (red = error, amber = warning, violet = info) to jump to and highlight that line; click **Clear markers ✕** to dismiss. |

---

## Tool 3: Compiler Playground

### 3.1 Where It Appears & Role Availability
Available in the **Student** (`/student/compiler`), **Individual Learner** (`/practice/compiler`), and **Instructor** (`/instructor/compiler`) portals. Works offline for **HTML** and **CSS** (browser iframe); requires the backend Docker runner for the 11 server-side languages.

### 3.2 Every UI Control, Tab, Dropdown & Limit

#### A. Top Toolbar & Status Banners

| Control / Exact Label | Type | Exact Behavior / Limits |
| --- | --- | --- |
| **Status Pill** (`Loading…` / `Live Preview` / `Offline` / `Unavailable` / `Ready`) | Status indicator | Reflects live catalog and Docker runner health. |
| **Language Dropdown** | `<select>` grouped into 3 `<optgroup>` sections | Loads **13 catalog entries** (see table below), saves selection in `localStorage`, and switches starter/draft buffer. |
| **Run / Preview / Running… / Runner Offline** (`#runCodeBtn`) | Primary button | Executes via `POST /api/execution/playground` (`180 s` HTTP client timeout) or refreshes live HTML/CSS iframe. Shortcut: **`Ctrl / Cmd + Enter`**. |
| **Trace** | Toggle button | Opens the **Trace** (`CodeVisualizer`) tab in the right Inspector and expands the pane if collapsed. Disabled when runner is offline. |
| **Stop** | Button | Active only while running; aborts the active HTTP request and resets terminal to `Execution stopped.` |
| **Save / Saving…** | Button | Persists current file (`title`, `language`, `code`, `stdin_data`) to **My Files** cloud storage. Shortcut: **`Ctrl / Cmd + S`**. |
| **Language Hint Bar** | Note banner | Shows quirks automatically (e.g., Java `Main` class requirement, Kotlin 3–5 s compile time, SQL fresh empty DB). |
| **Mobile Pane Switcher** (`Files` / `Editor` / `Inspector`) | Tab bar | Shown on viewports **≤ 860 px**. |

#### B. All 13 Supported Languages

| Group | Language | Version / Runtime | Engine | Default File | Line Comment | Special Note / Preinstalled Packages |
| --- | --- | --- | --- | --- | --- | --- |
| **Popular** | Python | 3.12 (SciPy/Matplotlib) | Docker | `main.py` | `#` | Preinstalled: `matplotlib`, `numpy`, `pandas`, `scipy`, `requests`, `pillow`, `w1thermsensor`. Auto-hooks `plt.show()` → `matplotlib_auto_plot.png`. |
| **Popular** | Java | JDK 25 | Docker | `Main.java` | `//` | Public class **must** be named `Main`. |
| **Popular** | C | GCC 16 / C23 | Docker | `main.c` | `//` | Compiled with `gcc -O1 -std=c23 -lm`. |
| **Popular** | C++ | GCC 16 / C++23 | Docker | `main.cpp` | `//` | Compiled with `g++ -O1 -std=c++23`. |
| **Popular** | C# | .NET 10 / C# 14 | Docker | `Main.cs` | `//` | `Program.Main()` or top-level statements. |
| **Popular** | JavaScript | Node.js 24 | Docker | `main.js` | `//` | Executed via `node main.js`. |
| **Popular** | TypeScript | 7.0 / Node 24 | Docker | `main.ts` | `//` | Avoid top-level `name` / `length` (`lib.dom` clash). |
| **Popular** | HTML | Browser | Browser | `index.html` | *(none)* | Sandboxed iframe (`allow-scripts`), auto-refreshes **300 ms** after typing. |
| **Popular** | CSS | Browser | Browser | `style.css` | *(none)* | Applied live to a built-in demo HTML document. |
| **JVM & Systems** | Kotlin | 2.4 / JDK 25 | Docker | `Main.kt` | `//` | Compilation takes **3–5 s** — normal. |
| **Data & Scripting** | R | 4.5+ | Docker | `main.r` | `#` | R statistics/data scripting. |
| **Data & Scripting** | SQL | SQLite 3.5x | Docker | `script.sql` | `--` | Fresh empty DB per run — include `CREATE TABLE`. |
| **Data & Scripting** | Bash | 5.3 | Docker | `main.sh` | `#` | Shell scripting. |

#### C. Left Panel (`My Files`), Center Editor, Output Terminal & Right Inspector

| Area | Controls & Exact Labels | Limits / Behavior |
| --- | --- | --- |
| **My Files** *(resizable **180–480 px**, default **220 px**, collapsible)* | **`+`** / **`New File`** (inline filename prompt), **`Search files...`**, file rows (**Active** badge for unsaved buffer), **`...` → Delete**, storage bar (`N files · X.X KB used` against 500 KB visual scale), **auto-save status** (`Unsaved changes` / `Saved at HH:MM` / `Draft synced locally`). | Drafts auto-save to `localStorage` **800 ms** after typing. Resizer supports mouse drag + **Left/Right Arrow** keys (`±20 px`) + **`Enter`** to collapse. |
| **Editor Tabs & Status Bar** | Active tab + **Copy code** button, **`+`** (New Tab), **Reset starter** (`Reset? Yes / No`), **Download file**, bottom bar showing language badge, **`Ln X, Col Y`**, `Spaces: 4`, `UTF-8`, engine pill (`Browser` / `Sandbox`), **Shortcuts** button (`Keyboard Shortcuts` modal). | Opens modal listing `Ctrl/Cmd + Enter`, `Ctrl/Cmd + S`, `Ctrl/Cmd + /`, `Escape`. |
| **Live Preview** *(HTML/CSS only)* | Header + **Refresh** button + sandboxed `<iframe sandbox="allow-scripts">`. | Updates live **300 ms** after edits or instantly on **Preview**. |
| **Output Terminal** | **Clear** button, typewriter-animated output lines, styled **`Compiler Output`** block for compile diagnostics, error lines, and verdict row (`Process completed in X.XXs · X.X MB · exit N`). | Shows `(no output)` when stdout/stderr are both empty. |
| **Inspector: `Trace`** *(resizable **280–720 px**, default **340 px**, collapsible)* | Embeds **CodeVisualizer** (see Tool 4 below). Shows client-side notice for HTML/CSS. | Resizer supports mouse drag + **Arrow** keys (`±20 px`) + **`Enter`** to collapse. |
| **Inspector: `Input`** | Multi-line `stdin` textarea + **Clear** button. | Values fed sequentially to `input()`, `cin`, `Scanner`, etc. API limit: **`20,000` chars**. |
| **Inspector: `Metrics`** | **Execution Time** (`<150 ms` Ultra Fast, `<1000 ms` Optimal, `≥1000 ms` Slow Latency), **Memory Overhead** (`<30 MB` Low RAM, else Standard RAM), **Optimization Status** (`Well Optimized` / `Moderately Optimized` / `Needs Optimization`), **Time Complexity**, **Space Overhead**, **Loop Construct**, **Recursion**, **Sandbox Constraints** (`2.00s max` / `256 MB max`), **Run Code to Measure Metrics** button. | Also note API/backend ceilings: **`60,000` char** code, **`20,000` char** `stdin`, **`20` extra files / `1 MB` total** (individual extra file ≤ `2 MB`), **`--network none`**, default Docker run timeout **`5 s`** (`EXEC_RUN_TIMEOUT_SEC`). |

### 3.3 Step-by-Step Workflow: Running Multi-File Code with `stdin`
1. Open the **Compiler** and select your language (e.g., **Python — 3.12**).
2. Click **`+`** in **My Files**, type a filename (e.g., `two_sum.py`), and press **`Enter`** (this creates and saves your cloud file).
3. To keep helper scripts or alternate test cases organized, click **New File** to save additional cloud files in **My Files** and switch between them anytime with a single click. *(For lab exercises or API runs that bundle companion CSV/JSON/helper files, NexLab writes them directly into `/work` alongside your main script.)*
4. Click the **Input** tab in the right **Inspector** and enter each `stdin` value on its own line.
5. Click **Run** (or press **`Ctrl / Cmd + Enter`**).
6. Read stdout/stderr in the **Output** terminal, then switch to **Metrics** to verify execution time, memory usage, and estimated Big-O complexity.
7. Press **`Ctrl / Cmd + S`** (or click **Save**) to sync your latest code and `stdin` to **My Files**.

---

## Tool 4: CodeVisualizer (Step-Through Execution Tracer)

### 4.1 Where It Appears & Role Availability
Embedded inside the Compiler Playground's **Inspector → Trace** tab (with an **Expand** button to launch full-screen modal mode) and inside coding lab views.
- **Python fast path:** Runs native CPython `sys.settrace` inside the Docker sandbox (compiles user code into `<viz-user>` for 1:1 line mapping).
- **Other backend languages (C, C++, Java, JS, C#, Go, Kotlin, etc.):** Falls back automatically to NexLab's universal execution tracer (`executionService.tracePlayground`).
- **Not available for:** Client-side **HTML** / **CSS** or when the Docker runner is offline.

### 4.2 Every UI Control & Limit

| Control / Exact Label | Mode | Behavior / Exact Limit |
| --- | --- | --- |
| **First step (`⏮`)** | Embedded + Full | Jumps to step `1`, stops auto-play. |
| **Previous (`◀`)** | Embedded + Full | Steps back one event (`call` / `line` / `return`). |
| **Auto-play / Pause (`▶` / `‖`)** | Embedded + Full | Steps forward automatically every **700 ms** until the final step. |
| **Next (`▶`)** | Embedded + Full | Steps forward one event. |
| **Last step (`⏭`)** | Embedded + Full | Jumps to the final captured step. |
| **Step Counter (`X/Y`)** | Embedded + Full | Shows current step index / total captured steps. |
| **Progress bar** | Full only | Gradient bar reflecting completion percentage. |
| **Zoom out (`−`) / Zoom in (`+`)** | Full only | Scales code, output, scope, and explanation font sizes between **70% and 150%** (step **10%**). |
| **Re-run trace** | Full only | Re-executes the trace against the current code and `stdin`. |
| **Expand to fullscreen modal (`⤢`)** | Embedded | Opens full 2-column visualizer modal. |
| **Close visualizer (`×`)** | Full only | Exits the fullscreen visualizer modal. |
| **Tracer Caps** *(Python `sys.settrace`)* | Backend | Max **`300` steps** (`_VIZ_LIMIT`), max **`12` local variables** per scope frame, values truncated at **`48` chars** (`45` + `"..."`), modules/functions/code objects hidden. |

### 4.3 Step-by-Step Workflow: Stepping Through Frames, Scopes & Call Stack
1. Write or open a backend-language program (e.g., Python) in the **Compiler**.
2. Click **Trace** in the top toolbar (or select the **Trace** tab in the right **Inspector**). Wait for `Tracing execution…` to finish.
3. Click the **Expand (`⤢`)** icon to open the spacious full-screen visualizer modal.
4. Click **Next (`▶`)** or **Auto-play** to advance line by line:
   - The **left panel** highlights the active line with a green bar and **`◀`** marker.
   - The **Output** panel accumulates `stdout` up to the current step.
   - The **Variables & Scopes** panel renders stacked frame boxes from outermost (`Main Block` / `<module>`) to innermost (`function <name>()`), showing each live variable's name and current value — letting you watch the **call stack** grow on recursive/nested calls and shrink on returns.
   - The **Explanation of this step** panel shows the active source line plus a plain-English summary (e.g., function calls, return values, `input()` assignments, loops, conditionals).
5. Use **Zoom out / Zoom in (`70%–150%`)** if presenting on a projector or inspecting long lines.
6. If the program throws an error mid-run, inspect the **`Stopped early:`** red banner at the top of the visualizer to see the exact failing line and final error line.
7. Click **Close (`×`)** to return to the editor.

---

## Tool 5: Interactive Course Simulations

### 5.1 Where It Appears & Role Availability
All **53 production HTML simulations** are served statically at `/simulations/<module>/<slug>.html` with **zero external CDN calls** (using locally vendored `/vendor/tailwind-sim.css` and `/vendor/fontawesome-sim.css`). Available to all learners inside courses/labs that embed them:
- **Artificial Intelligence** (6 labs)
- **Data Structures 1** (6 labs)
- **Data Structures 2** (4 labs)
- **Machine Learning Lab** (14 files, incl. slug-variant pairs)
- **OOP Concepts** (9 files, incl. slug-variant pair)
- **Python Programming Lab** (9 labs)
- **Python Programming Lab — Advanced** (5 labs)

### 5.2 The 6-Tab Virtual Lab Controls & Step-by-Step Workflow
1. **Theory** — Read conceptual overview, formulas, and diagrams.
2. **Procedure** — Follow the numbered experiment steps.
3. **Pre-Test** — Complete readiness MCQs. *(Note: quiz grading is stubbed with `alert('Submitted!')` in AI and OOP modules.)*
4. **Simulation** — Manipulate sliders, inputs, and DOM/Canvas controls to observe algorithm/concept behavior step by step.
5. **Post-Test** — Test comprehension *(note: missing in the ML PCA lab)*.
6. **AI Assistant** — In-page keyword helper. *(For full Socratic tutoring with live context, press **`Ctrl + /`** to open the main **NexLab AI Copilot**.)*

> **Accuracy Note (`Logic_Audit_Report.md`):** 17 older simulations (all 6 AI labs, several DS-1/DS-2 labs, ML PCA, and ML SVM) currently run scripted/canned visualizations rather than full live computation. Always verify numeric results in the **Compiler Playground**.

---

## Tool 6: Global Keyboard Shortcuts Summary

| Shortcut | Scope | Action |
| --- | --- | --- |
| **`Ctrl + /`** (`Cmd + /`) | Global | Toggle **NexLab AI Copilot** open/closed |
| **`Ctrl + K`** (`⌘K`) | Admin / Institution Shells | Focus **Global Search** bar (`AdminShell`, `InstitutionShell`, `shell-widgets`) |
| **`Ctrl + Enter`** (`Cmd + Enter`) | Code Editor / Compiler | Run code or refresh live HTML/CSS preview |
| **`Ctrl + S`** (`Cmd + S`) | Compiler Playground | Save current file to **My Files** cloud storage |
| **`Ctrl + /`** *(inside Code Editor focus)* | Code Editor | Toggle line comments *(note: global Copilot also listens to `Ctrl+/`; if typing inside the editor, the editor handles comment toggling first via `preventDefault()`)* |
| **`Tab` / `Shift + Tab`** | Code Editor | Indent / outdent lines or advance to 4-space tab stop |
| **`Escape`** | Global | Closes innermost modal/drawer (rename input → Memory → RAG Docs → History → Copilot; or Shortcuts modal) |
| **`←` / `→` / `Enter`** | Compiler pane resizers | Resize My Files / Inspector (`±20 px`) or collapse pane |

---

## Part 7: Status Badges, Exact Error Messages & Troubleshooting

| Exact Message / Symptom | Likely Cause | Fix |
| --- | --- | --- |
| *`AI assistance is currently disabled by institution governance policy.`* (`HTTP 403`) | Institution Admin turned off AI access in governance policy. | Contact your Institution Admin to enable AI features. |
| *`Daily AI token limit reached. Resets at midnight UTC.`* (`HTTP 429`) | Daily AI call/token quota exhausted (quota pill turns red at ≤ 2 remaining). | Wait until midnight UTC reset, or ask your Admin to raise your quota / upgrade plan. |
| *`The AI task is still running in the background. I will check back and show the result as soon as it is saved.`* | Long Agent task outlived the initial HTTP wait. | Keep the panel open — NexLab polls every **15 s** (up to **240 s**) and inserts the answer automatically once saved. |
| *`Please select a PNG, JPEG, or WEBP image.`* / *`Image must be 4 MB or smaller.`* | Invalid image attachment format or size. | Export as PNG/JPEG/WEBP and compress to **≤ 4 MB** (max 4 attached). |
| *`Supported document formats: .pdf, .docx, .xlsx, .csv, .md, .txt, .png, .jpg, .jpeg, .webp`* | Unsupported file uploaded to RAG Library. | Convert the file to one of the listed formats and re-upload. |
| *`Voice input requires a browser supporting Web Speech API.`* | Browser lacks Web Speech API (e.g., Firefox). | Switch to **Chrome**, **Edge**, or **Safari**, or type your prompt. |
| *`Requesters cannot review or approve their own AI approval requests.`* | Separation-of-duties rule in Approval Queue. | Have a different authorized reviewer/admin approve the queued request. |
| *`The server-side code runner is currently disabled. HTML/CSS browser preview is still available.`* | Docker runner is offline (`Runner Offline` button). | Use HTML/CSS live preview, continue editing/saving/downloading, or contact your Admin. |
| *`Source is too large (limit 60,000 characters).`* (`HTTP 413`) | Code exceeds `MAX_CODE_CHARS`. | Split or trim code under **60,000 characters**. |
| *`Input is too large (limit 20,000 characters).`* (`HTTP 413`) | `stdin` exceeds `MAX_STDIN_CHARS`. | Reduce `stdin` under **20,000 characters**. |
| *`Too many files (limit 20).`* / *`Total file size exceeds 1,048,576 bytes limit.`* | Companion `extra_files` exceeded API cap. | Keep extra files to **≤ 20** and **≤ 1 MB total**. |
| *`Step-through tracing is unavailable while server-side execution is disabled.`* | Docker runner is offline when opening **Trace**. | Re-enable the runner or switch back to editing until service resumes. |
| **`Stopped early:`** *(red banner in CodeVisualizer)* | Program exited with a runtime error or hit a limit during trace. | Read the last error line shown in the banner and inspect the highlighted line and **Variables & Scopes** panel. |
| **Trace stops before end of long loop** | Python `sys.settrace` hit the **`300` step cap** (`_VIZ_LIMIT`). | Test with smaller loop bounds or smaller `stdin` input when stepping through with `CodeVisualizer`. |
| **`pip install` / network call fails in Compiler** | Sandbox enforces `--network none`. | Use only preinstalled Python packages (`matplotlib`, `numpy`, `pandas`, `scipy`, `requests`, `pillow`, `w1thermsensor`). |
| **Java / TypeScript / SQL errors on valid code** | Sandbox runtime requirement. | **Java:** public class must be `Main`. **TypeScript:** avoid top-level `name`/`length`. **SQL:** add `CREATE TABLE` (fresh empty SQLite DB per run). |

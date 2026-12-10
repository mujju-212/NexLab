# Student Manual — Chapter 04: Analytics, Rankings, Certificates, Announcements, More, Profile & Practice Track

This chapter is a complete, page-by-page, option-by-option, click-by-click guide to your growth, recognition, communication, account, and self-paced practice tools in the NexLab Student Portal.

Every UI label, tab, filter value, button, chart, metric formula, and troubleshooting tip below is documented directly from the live student portal pages.

---

## Quick Navigation Index

| Page / Module | Route | Sidebar / Nav Path | Primary Purpose |
| :--- | :--- | :--- | :--- |
| **Performance Analytics** | `/student/analytics` | **Performance Analytics** | Dual-track dashboard (`Overview`, `Academic`, `Platform`, `Knowledge Map`) |
| **Leaderboard & Rankings** | `/student/rankings` | **Ranking** | Academic cohort standings (`Section`, `Subject`, `Department`, `Institution`) & Competitive Platform ladders (`Global`, `Institution`) |
| **Certificates & Records** | `/student/certificates` | **Certificates & Records** | Download official lab record PDFs, view experiment receipts, copy credential IDs & download study plan certificates |
| **Campus & Lab Announcements** | `/student/announcements` | **Announcements** | Filter, search, read, like, and inspect attachments from Platform, Institution, and Instructor notices |
| **More Menu** | `/student/more` | **More** | Quick-access hub for Practice, Courses, Academics, Analytics, Lab Tools, Profile & Logout |
| **My Profile** | `/student/profile` | **Profile** (or **More → Profile card**) | View dual-track stats, edit bio/contact/GitHub/LinkedIn, inspect enrolled subjects & change password |
| **Practice Library** | `/student/practice` | **Practice Library** | Browse, filter, search, bookmark, and organize coding problems & study plans |
| **Problem Solver** | `/student/practice/[slug]` | Click any problem | Multi-language IDE (`Python`, `C++`, `Java`, `JavaScript`), custom stdin, hints, visualizer & submission |
| **Daily Challenge** | `/student/practice/daily` | **Daily Challenge** | Daily coding problem, streak calendar, and weekly rewards |
| **Skill Quests & XP** | `/student/practice/quest` | **Quest** | Daily, Weekly, and Skill/Milestone quests + Badges Catalog |
| **Study Plans (Redirect)** | `/student/practice/study-plans` | **Study Plans** | Redirects directly to `/student/practice?tab=plans` |
| **Study Plan Detail** | `/student/practice/study-plans/[slug]` | Click any study plan | Track structured problem lists, search by title/topic & download completion certificate PDF |

---

## 1. Performance Analytics (`/student/analytics`)

### 1.1 Route, Sidebar Path & Access
- **Route:** `/student/analytics`
- **Sidebar Path:** **Performance Analytics** (`activePage="Performance Analytics"`)
- **Title / Subtitle:** **`Performance Analytics`** — *`"Track your academic progress, practice journey, and build a stronger you."`*
- **URL Query Parameters:**
  - `?tab=overview|academic|platform|knowledge` (default: `overview`)
  - `?subject=<section_subject_id>` (synced by **Academic** tab)
- **Global Top Bar Controls:**
  - **Date Range Dropdown** (`aria-label="Filter analytics date range"`): **`Last 30 Days`** (`30`, default), **`Last 60 Days`** (`60`), **`Last 90 Days`** (`90`), **`All Time`** (`all`)
  - **Refresh Telemetry** button (rotate icon): Invalidates and refetches all analytics TanStack query caches (`student-analytics`, `overview`, `academic`, `platform`, `knowledge-map`, `study-plans-overview`)
- **4 Primary Navigation Tabs:** **`Overview`**, **`Academic`**, **`Platform`**, **`Knowledge Map`**

---

### 1.2 Complete UI & Options Reference Table

#### Tab 1: Overview (`?tab=overview` — `OverviewTab.tsx`)

| Row / Component | Exact Card Headings / Metrics | How to Read It |
| :--- | :--- | :--- |
| **Row 1: `TopStandingsRow`** | **3 Cards:** `Student Profile`, `Academic Standing`, `Platform Standing` | Shows identity (`name`, `roll_number`, `department`, `subjectCount`), academic rank/grade/attendance, and platform Elo rating/level/streak |
| **Row 2: `MetricSummaryCards`** | **4 KPI Cards:** 1. `Overall Progress` (*Blended mastery score*, `%`, delta badge + green `Sparkline`). 2. `Concepts Mastered` (*Across academic + practice*, `mastered / total`). 3. `Experiments Completed` (*Out of assigned total*, `completed / assigned`, `%` + orange linear progress bar). 4. `Practice Problems Solved` (*Easy • Medium • Hard*, count + optional delta badge) | Missing API values render as **`—`** rather than placeholder numbers |
| **Row 3 Left: `LearningTrendCard`** | Heading: **`Learning Trend`** | Tracks recent progress trend over the selected date range |
| **Row 3 Right: `StrongestWeakestCard`** | Heading: **`My Strongest & Weakest Areas`** | Highlights top strengths and priority focus topics; links directly to other analytics tabs |
| **Row 4 (3 Columns)** | 1. **`Recent Activity`** (`RecentActivityCard` + **`All Recent Activity`** expandable modal). 2. **`Upcoming Goals`** (`UpcomingGoalsCard`). 3. **`Achievements`** (`AchievementsCard`) | Recent lab/practice actions, pending milestones, and earned badges |

> **Note on `TwoTrackHero` & `LevelRing` Components:** Where used, `TwoTrackHero` displays **Track 1 · Academic Surface** (standing pill: `On track` / `Needs focus` / `Guidance available` / `Standing unavailable`, Institution rank, Avg Course Grade, `CompletionRing` for Lab Completion, Attendance, Mastery Score) alongside **Track 2 · Platform Competitive** (Rating, Global rank & percentile, `LevelRing` XP progress ring, Problems Solved, `E / M / H` pills, and `Next:` unlock badge).

#### Tab 2: Academic (`?tab=academic` — `AcademicTab.tsx`)

| Section / Subcomponent | Exact Headings / Options | Key Details |
| :--- | :--- | :--- |
| **Subject Filter** | Syncs selected subject to `?subject=<id>` | Scopes deep-dive academic stats to one subject or overall |
| **Core Cards** | `Attendance`, `Completion Progress`, `Subject Performance`, `Academic Performance Trend`, `Risk & Guidance` | Displays attendance rate, lab completion, subject breakdown, and academic wellness guidance |
| **Concept & Grade Lists** | `Concept Mastery (Academic)`, `Recent Grades`, plus expandable modals: **`All Academic Concept Mastery`**, **`All Experiment Grades & Feedback`** | Click **`Close`** to dismiss expanded modals; **`Retry`** on error |
| **Shared Academic Subcomponents** | **`AcademicRanksGrid`** (*Multi-Scope Academic Standing*: `Section`, `Subject`, `Batch / Year`, `Department`, `Institution-Wide` with 5-Factor Composite Score bar: Mastery 30%, Engagement 20%, Effort 20%, Efficiency 15%, Consistency 15%). **`GentleStandingCard`** (*Academic Wellness & Guidance*: `Summary Assessment`, `Recommended Actions`, `Attendance & Participation`, `Proctor Integrity Confidence`). **`StudentTrendsForecast`** (*Performance Trajectory & 95% Forecast*: `Actual Grade (%)`, `Auto Grade`, `Projected (%)`, `95% Confidence Band`, slope badge `pts/lab · IMPROVING / DECLINING / STABLE`) | Visualizes where you stand across every campus scope and projects upcoming lab scores with 95% confidence intervals |

#### Tab 3: Platform (`?tab=platform` — `PlatformTab.tsx`)

| Section / Subcomponent | Exact Headings / Options / Buttons | Key Details |
| :--- | :--- | :--- |
| **KPI & Distribution Cards** | `Problems Solved`, `Acceptance Rate`, `Avg. Time per Problem`, `Hints Used`, `Difficulty Distribution` | Core competitive coding telemetry |
| **Trend & Period Controls** | **`Practice Activity Trend`** with period options: **`Last 4 Weeks`**, **`Last 8 Weeks`**, **`Last 12 Weeks`** | Shows submission velocity over selectable week windows |
| **Leaderboards & Unlocks** | **`Leaderboards (Platform)`** (`PlatformLeaderboardView`), **`Next Unlocks`** (`ContentUnlockCard` / `UnlockTracker`) | Progression tiers: **Easy** (always unlocked), **Medium** (15 Easy Solves OR Rating ≥ 300), **Hard** (20 Medium Solves OR Rating ≥ 1,500), **Grandmaster Contests** (Level 5 OR Rating ≥ 3,000) |
| **Topics, Badges & History** | `Topic Performance`, `Comprehensive Topic Mastery`, `Achievements & Badges`, `Badges`, `Recent Practice Submissions`, `Practice Submission History` | Full breakdown of self-paced practice mastery |
| **Profile Quote Editor** | **`Edit Profile Quote`**, placeholder `"e.g. Solve today, grow tomorrow."`, buttons **`Save Quote`** / **`Cancel`** | Personalizes your competitive profile tagline |

#### Tab 4: Knowledge Map (`?tab=knowledge` — `KnowledgeMapTab.tsx`)

| Control / Section | Exact Labels / Options | Behavior |
| :--- | :--- | :--- |
| **View Mode Toggle** | **`Map View`** / **`List View`** | Switches between interactive concept graph and structured list |
| **Source Filter Toggle** | **`Blended (Academic + Practice)`**, **`Academic Only`**, **`Practice Only`** | Filters radar/map scores by evidence source (blended formula: **60% Academic · 40% Practice**) |
| **Radar Chart (`BlendedKnowledgeRadar`)** | Series: **`Academic (60%)`** (purple), **`Practice (40%)`** (green); Bands: `Mastered`, `Proficient`, `Developing` / `Learning`, `Needs Practice`; **Confidence:** `High` / `Medium` / `Low` | Displays **`Prerequisite Diagnostic`** warning banner when a topic is blocked by unmastered prerequisites |
| **Detail Panels & Modals** | `Top Strengths` (+ **`All Top Strengths`**), `Focus Next` (+ **`All Focus Next Areas`**), `Recommended Next Steps`, `Learning Path & Unlocks` (`Learning Path & Topic Milestones`), `Concept Details` (`Why focus on this?`, tabs: `Overview`, `Experiments`, `Practice`) | Buttons: **`Start Practice`**, **`Got It`**, **`Done`**, **`Close`**, **`Retry`** |

---

### 1.3 Detailed Step-by-Step "How to Use" Workflows

1. **Change your analytics time window:** In the top-right header of `/student/analytics`, open the date range dropdown and choose **`Last 30 Days`**, **`Last 60 Days`**, **`Last 90 Days`**, or **`All Time`**. Click the **Refresh** button to force-fetch fresh data.
2. **Switch between tracks:** Click **`Overview`**, **`Academic`**, **`Platform`**, or **`Knowledge Map`**. Your active tab is stored in the URL (`?tab=...`) so you can bookmark or share it.
3. **Inspect academic strengths & grade feedback:** Open **`Academic`**, choose a specific subject if desired, and open **`All Academic Concept Mastery`** or **`All Experiment Grades & Feedback`**.
4. **Update your platform profile quote:** Open **`Platform`**, click **`Edit Profile Quote`**, enter a tagline (e.g., `"Solve today, grow tomorrow."`), and click **`Save Quote`**.
5. **Diagnose prerequisite gaps:** Open **`Knowledge Map`**, switch source mode between **`Blended (Academic + Practice)`**, **`Academic Only`**, and **`Practice Only`**, and check any amber **`Prerequisite Diagnostic`** banner. Click a topic to open **`Concept Details`** and hit **`Start Practice`**.

---

### 1.4 Edge Cases, Guards & Troubleshooting

| Symptom / Guard | Cause | Resolution |
| :--- | :--- | :--- |
| **Cards display `—` instead of numbers** | API returned no measured value yet (NexLab does not fabricate placeholder scores) | Complete assigned lab experiments or practice problems to populate metrics |
| **Percentile says `"Cohort too small for a percentile"` or `"Only student in cohort"`** | Fewer than `5` students exist in your cohort | Expected; percentiles are shown only when cohort size is **≥ 5** |
| **`Could not load your analytics right now.`** | Transient network or server error | Click the purple **`Retry`** button (or the top-right **Refresh Telemetry** icon) |
| **`No measured concept mastery yet`** | No graded experiments or practice submissions tagged with concepts | Complete experiments/problems linked to concepts to illuminate your radar chart |
| **Medium/Hard/Grandmaster tiers show `Gated`** | Solve count / rating threshold not yet met | Check the progress bar in **`Tiered Content Progression`** for the exact target |

---

## 2. Leaderboard & Rankings (`/student/rankings`)

### 2.1 Route, Sidebar Path & Access
- **Route:** `/student/rankings`
- **Sidebar Path:** **Ranking** (`activePage="Ranking"`)
- **Title:** **`Leaderboard & Rankings`**
- **Subtitle:** Dynamic — *`"Live academic cohort rankings and performance across enrolled subjects"`* (Academic) or *`"Global and campus competitive coding rankings across NexLab"`* (Competitive)

---

### 2.2 Complete UI & Options Reference Table

#### Track Selector & Filters

| Control | Exact Options / Values | Default | Behavior |
| :--- | :--- | :--- | :--- |
| **Track Selector Tabs** | **`Academic Curriculum`** (`academic`), **`Competitive Platform`** (`competitive`) | `Academic Curriculum` | Switches between 5-factor holistic academic rankings and global/campus Elo coding ladder |
| **Academic Cohort Scope** | **`Section`** (`section`), **`Subject`** (`subject`), **`Department`** (`department`), **`Institution`** (`institution`) | `Section` | Changes cohort leaderboard scope |
| **Quick Subject Pills** *(only when `scope === 'subject'`)* | All enrolled subjects (`{subject_code} · {subject_name}`) | First ranked/enrolled subject | Filters subject leaderboard |
| **Academic Search** | Placeholder: `"Search students in cohort by name or roll number…"` | Empty | Filters by name, `student_id`, `roll_number`, or `usn` |
| **Platform Scope** | **`Global`** (`global`), **`Institution`** (`institution`) | `Global` | Switches competitive coding arena |
| **Platform Period** | **`All Time`** (`all_time`), **`This Month`** (`monthly`), **`This Week`** (`weekly`) | `All Time` | Filters competitive leaderboard window |
| **Platform Search** | Placeholder: `"Search competitors by name or ID…"` | Empty | Filters competitive coders by name or ID |

#### Academic Track Display
- **My Standings Across Enrolled Subjects:** Cards per enrolled subject showing rank (`#N` or `—`), cohort size, **Holistic Composite Score** (`pts`), `Academic basis:` (`Grade` or `Mastery`), **5-factor breakdown bars**:
  - **Mastery / Grade** (`30%`, purple `#9333ea`)
  - **Engagement** (`20%`, green `#10b981`)
  - **Effort** (`20%`, amber `#f59e0b`)
  - **Efficiency** (`15%`, pink `#ec4899`)
  - **Consistency** (`15%`, violet `#7c3aed`)
  - Action button: **`View Subject Board →`** (or **`Active in Leaderboard`** indicator)
- **Top 3 Visual Podium:** Displayed arranged **`[2nd, 1st, 3rd]`** when `academicItems.length >= 3` and search box is empty.
- **Inline Current User Position Card:** Shows `#position`, cohort size, percentile, and composite score (`pts`).
- **Cohort Table (`10` rows/page, `Previous` / `Next` pagination):** `Rank`, `Student` (with **`YOU`** tag on your row), `Holistic Score`, `Percentile`, `Mastery`, `Engagement`, `Effort`, `Efficiency`, `Consistency`.

#### Competitive Platform Track Display
- **Your Competitive Standing Card:** Shows `#position`, `of N competitors`, percentile, `Campus Peers` / `Global Arena`, and **`PLATFORM RATING`**.
- **Competitive Arena Table:** `Rank` (Trophy/Medal/Award icons for top 3), `Coder` (`YOU` tag), `Rating`, `Level` (`Lv.{level} {level_name}`), `Solved`, `Difficulty Breakdown` (`Easy` · `Med` · `Hard`).

---

### 2.3 Detailed Step-by-Step "How to Use" Workflows

1. **Check your holistic rank across subjects:** Stay on **`Academic Curriculum`** and review the **`My Standings Across Enrolled Subjects`** cards. Click any card (or **`View Subject Board`**) to jump straight to that subject's full leaderboard.
2. **Compare yourself across campus scopes:** Click **`Section`**, **`Subject`**, **`Department`**, or **`Institution`** under **Cohort Scope**.
3. **Check the Global or Campus competitive ladder:** Click **`Competitive Platform`**, select **`Global`** or **`Institution`**, and choose **`All Time`**, **`This Month`**, or **`This Week`**.
4. **Search for a classmate or competitor:** Type a name, roll number, or ID into the search box. Note that searching hides the top-3 podium temporarily to display filtered table rows cleanly.

---

### 2.4 Edge Cases, Guards & Troubleshooting

| Symptom / Guard | Cause | Resolution |
| :--- | :--- | :--- |
| **Top-3 Podium is hidden** | Fewer than 3 students in cohort **or** a search query is active | Clear the search box to restore the podium (when cohort ≥ 3) |
| **Factor bar shows `—` / empty bar** | That factor is unmeasured for the current subject | Expected; unmeasured factors are never filled with zero or invented scores |
| **Percentile shows `"Cohort too small for a percentile"`** | Cohort has fewer than 5 students | Ranks `#N` remain visible; percentile requires **≥ 5** students |

---

## 3. Certificates & Records (`/student/certificates`)

### 3.1 Route, Sidebar Path & Access
- **Route:** `/student/certificates`
- **Sidebar Path:** **Certificates & Records** (`activePage="Certificates & Records"`)
- **Title / Subtitle:** **`Certificates & Records`** — *`"Accredited academic records and verified platform credentials"`*
- **Dual Tab Switcher:**
  - **`Academic Lab Records (N)`** (`academic`, default)
  - **`Platform Skill Certifications (N)`** (`platform`)

---

### 3.2 Complete UI & Options Reference Table

| Tab | Section / Card | Exact Labels, Options & Actions |
| :--- | :--- | :--- |
| **Academic Lab Records** | **Accreditation Banner** | `Accredited Institutional Lab Records` |
| **Academic Lab Records** | **Consolidated Subject Lab Record** | Dropdown: `"Select an enrolled laboratory subject…"` (`{subject_name} ({subject_code})`). Button: **`Generate Official Record PDF`** (disabled when no subject selected or busy). Fallback link when popup blocked: **`Open / Download Lab Record PDF`** |
| **Academic Lab Records** | **Verified Experiment Receipts Table** | Columns: `Experiment Title` (with up to 3 `concept_tags`), `Test Suites` (`passed / total passed` or `Assessed`), `Evaluated Grade` (`pct/100` + letter badge: **`A+`** ≥90, **`A`** ≥80, **`B`** ≥70, **`C`** ≥50, **`F`** <50), `Completion Date`, `Verification Seal` (**`OFFICIAL ATTESTED`**) |
| **Platform Skill Certifications** | **4 Summary Cards** | `Certificates Earned`, `Course XP Mastered`, `Exercises Cracked`, `Catalog Tracks Finished` (`completed / total`) |
| **Platform Skill Certifications** | **Earned Competency Certificates Grid** | **Course Certificates:** `NexLab Verified Credential`, `course_title`, `ID: {certificate_id}`, `Issued: {date}`, `100% Solved`, buttons **`View Track`** (opens `/student/courses/[slug]`), **`Copy ID`** (`Copied!` feedback). **Study Plan Certificates:** `NexLab Study Plan Credential`, `plan.title`, `PLAN: {SLUG}`, `{total_problems} Problems Solved`, `100% Completed`, buttons **`Download PDF`**, **`Copy ID`** |
| **Platform Skill Certifications** | **In-Progress Course Tracks** *(shown when any course is `>0%` and not yet eligible)* | Cards showing title, difficulty pill, `{solved_count} of {exercise_count} solved`, `%`, progress bar, `+{xp_earned} XP`, and **`Continue →`** button |

---

### 3.3 Detailed Step-by-Step "How to Use" Workflows

1. **Generate your official subject lab record PDF:**
   1. Open **`Academic Lab Records`** tab.
   2. In **`Consolidated Subject Lab Record`**, select a subject from the dropdown.
   3. Click **`Generate Official Record PDF`**.
   4. If your browser blocks the popup tab, click the **`Open / Download Lab Record PDF`** link that appears directly underneath the button.
2. **Download a completed Study Plan certificate PDF:**
   1. Switch to **`Platform Skill Certifications`**.
   2. Locate the **`NexLab Study Plan Credential`** card.
   3. Click **`Download PDF`**.
3. **Copy a credential or plan ID for your resume/LinkedIn:** Click **`Copy ID`** on any certificate card (button flips to **`Copied!`** for 2 seconds).

---

### 3.4 Edge Cases, Guards & Troubleshooting

| Symptom / Guard | Cause | Resolution |
| :--- | :--- | :--- |
| **`Popup blocked by browser` message** | Browser prevented automatic new tab open after PDF generation | Click the direct **`Open / Download Lab Record PDF`** link shown below the button |
| **Empty `Verified Experiment Receipts`** | No graded lab experiments yet (`historyRows.length === 0`) | Complete lab sessions and wait for instructor grading to generate attested receipts |
| **Partial data alert banner** | One of the 4 parallel API calls (`lab history`, `subjects`, `course certificates`, `study plans`) failed | Refresh the page to retry; other sections remain usable |

---

## 4. Campus & Lab Announcements (`/student/announcements`)

### 4.1 Route, Sidebar Path & Access
- **Route:** `/student/announcements`
- **Sidebar Path:** **Announcements** (`activePage="Announcements"`)
- **Title:** **`Campus & Lab Announcements`**
- **Subtitle:** Dynamic — *`"You have N unread announcement(s)"`* or *`"You are all caught up!"`*
- **Live Updates:** Subscribes to Socket.IO event `new_announcement` and shows a toast + auto-refreshes the feed.

---

### 4.2 Complete UI & Options Reference Table

| Control / Element | Exact Labels / Options | Behavior |
| :--- | :--- | :--- |
| **Header Action** | **`Mark All Read`** *(visible only when `unreadCount > 0`)* | Marks every announcement as read and resets unread count to `0` |
| **Search Box** | Placeholder: `"Search announcements, authors, or topics..."` | Filters by `title`, `message`, `author_name`, or `audience_label` |
| **Source Filter Buttons** | **`All Sources`** (`all`), **`Platform`** (`platform`), **`Institution`** (`institution`), **`Instructors`** (`instructor`) | Filters by notice origin |
| **Category Filter Chips** | **`All (N)`**, **`Unread (N)`**, **`Important`** *(matches `important` or `urgent`)*, **`Exams`** (`exam`), **`Schedules`** (`schedule` or `cancellation`), **`Events`** (`event`) | Filters by status/category |
| **Announcement Card** | Badges: `Platform` / `Institution` / `Class`, `Pinned`, `Urgent`, `Important`, category pill; `AttachmentPreview` (compact); buttons: **`Like`** (shows count), **`Mark as Read`** / **`Read`**, **`View Details`** | Clicking **`View Details`** opens modal & automatically marks unread notices as read |
| **Detail Modal** | Closes on `Escape`, backdrop click, **`X`**, or **`Close`**. Displays title, author, timestamp, badges (including `audience_label`), full body, full `AttachmentPreview`, **`Like`**, and read status indicator | Accessible dialog (`role="dialog"`, `aria-modal="true"`) |

---

### 4.3 Detailed Step-by-Step "How to Use" Workflows

1. **Catch up on urgent notices:** Click **`Important`** chip (or filter by **`Unread`**). Click **`View Details`** on a card to read the full notice and automatically mark it as read.
2. **Filter by sender:** Click **`Platform`**, **`Institution`**, or **`Instructors`** in the source group.
3. **Clear all unread indicators:** Click **`Mark All Read`** in the top-right header.
4. **Acknowledge / like a notice:** Click **`Like`** on either the card or inside the detail modal.

---

### 4.4 Edge Cases, Guards & Troubleshooting

| Symptom / Guard | Cause | Resolution |
| :--- | :--- | :--- |
| **Like or Mark as Read reverts immediately** | API call failed | Optimistic UI rolls back automatically and displays an error toast; retry once connection stabilizes |
| **`Mark All Read` button is hidden** | `unreadCount === 0` | Expected; you are all caught up |

---

## 5. More Menu (`/student/more`)

### 5.1 Route, Sidebar Path & Access
- **Route:** `/student/more`
- **Sidebar Path:** **More** (`activePage="More"`)
- **Access:** Authenticated **Student**

---

### 5.2 Complete UI & Options Reference Table

| Section | Items & Target Routes | Badges |
| :--- | :--- | :--- |
| **Profile Card** | Avatar initials, `full_name`, `email` → `/student/profile` | — |
| **Platform Offered** (*Practice & Upskilling*) | `Practice Library` (`/student/practice`), `Platform Courses` (`/student/courses`), `Study Plans` (`/student/practice/study-plans`), `Daily Challenge` (`/student/practice/daily`), `Skill Quests` (`/student/practice/quest`), `Live Coding Lab` (`/student/live-lab`) | `Certified` (Courses), `Streak` (Daily), `Rewards` (Quests) |
| **Academics & Curricular** (*Institution*) | `My Exams` (`/student/exams`), `My Subjects` (`/student/subjects`), `Announcements` (`/student/announcements`), `My Submissions` (`/student/submissions`) | — |
| **Progress & Recognition** (*Growth*) | `Performance Analytics` (`/student/analytics`), `Leaderboard & Ranks` (`/student/rankings`), `Certificates & Records` (`/student/certificates`) | — |
| **Lab Tools & Sandbox** | `Pre-Lab Prep` (`/student/pre-lab`), `Cloud Compiler` (`/student/compiler`) | — |
| **Promo Banner** | **`Keep Learning / Go Further`** → `/student/practice` | — |
| **Account & Session** | **`Log out`** (calls `authService.logout()`, clears auth store, redirects to `/login`) | — |

---

### 5.3 Detailed Step-by-Step "How to Use" Workflows

1. **Navigate to any secondary tool:** Open **More** (`/student/more`) and tap any row card to jump directly to that feature.
2. **Sign out securely:** Scroll to **Account & Session** and click **`Log out`**.

---

### 5.4 Edge Cases, Guards & Troubleshooting

| Symptom / Guard | Cause | Resolution |
| :--- | :--- | :--- |
| **Profile card shows `"Student"` / `"View profile & settings"`** | Auth store hasn't loaded full user fields yet | Tap the Profile card to open `/student/profile`, which fetches fresh data from `/auth/me` |

---

## 6. My Profile (`/student/profile`)

### 6.1 Route, Sidebar Path & Access
- **Route:** `/student/profile`
- **Sidebar Path:** **Profile** (`activePage="Profile"`)
- **Title / Subtitle:** **`My Profile`** — *`"Academic credentials, dual-track mastery snapshot, and account settings"`*

---

### 6.2 Complete UI & Options Reference Table

| Column / Card | Exact Labels, Fields & Behavior |
| :--- | :--- |
| **Left — Identity Card** | Avatar initials, `full_name`, `Enrolled Student`, `roll_number` tag, `Section {name}` tag, `email`, `institution_name` (fallback: `Institution Affiliated` / `Independent Scholar`), `department_name`, `program` / `batch_name` |
| **Left — Active Engagement Card** | `Daily Activity Streak` (`X Days`), `Total Code Submissions`, `Lab Completion Progress` (`%`), `Assistance Hints Used` (`X today`) |
| **Right — Academic Track Box** (*Curricular*) | `Average Lab Grade` (`%`), `Cohort Rank` (`#N` or `Unranked`), `Enrolled Subjects` (count), `Mastered Concepts` (count with `mastery_score >= 80`) |
| **Right — Platform Track Box** (*Global Ladder*) | `Elo Rating`, `Problems Solved`, `Competency Rank` (`Level N` + XP progress text `{totalXp} XP · {pct}% through Level N (next at {nextXp} XP)` or `Max Level`), `Certificates Earned` (`completed_courses + completedPlansCount`) |
| **Right — Student Profile & Developer Presence Form** | **`Save Profile`** button (top & bottom). Fields: `Bio & Research Interests` (textarea, 3 rows), `Contact Phone` (placeholder `"+91 98765 43210"`), `Location / Campus`, `GitHub Username / Profile URL`, `LinkedIn Profile URL` |
| **Right — Enrolled Laboratory Subjects** | Color-coded chip grid showing `subject_code` and `subject_name` for every enrolled subject |
| **Right — Account Security Form** | `Current Password`, `New Password` (placeholder `"At least 8 characters"`), `Confirm New Password`, **`Update Password`** button (disabled until all 3 fields are non-empty) |

---

### 6.3 Detailed Step-by-Step "How to Use" Workflows

1. **Update your bio and portfolio links:** Edit **`Bio & Research Interests`**, **`Contact Phone`**, **`Location / Campus`**, **`GitHub Username / Profile URL`**, or **`LinkedIn Profile URL`**, then click **`Save Profile`**.
2. **Change your password:** Scroll to **`Account Security`**, fill **`Current Password`**, **`New Password`** (≥8 chars), and **`Confirm New Password`** (must match), then click **`Update Password`**.

---

### 6.4 Edge Cases, Guards & Troubleshooting

| Symptom / Guard | Cause | Resolution |
| :--- | :--- | :--- |
| **`Update Password` button is disabled** | One or more of the 3 password fields is empty | Fill Current, New, and Confirm password fields |
| **`New password must be at least 8 characters.`** | Password length `< 8` | Enter a password of 8 or more characters |
| **`New password and confirmation do not match.`** | Confirmation field differs from New Password | Re-type both fields identically |

---

## 7. Student-Track Practice Routes (`/student/practice/*`)

All 6 routes under `/student/practice` share the `StudentShell` layout and reuse the unified NexLab practice engine with `baseRoute="/student/practice"`.

| # | Route | Sidebar `activePage` | Shared Component |
| :- | :--- | :--- | :--- |
| **1** | `/student/practice` | `Practice Library` | `PracticeLibraryPage` (`force-dynamic`, `useSearchParams`) |
| **2** | `/student/practice/[slug]` | `Practice Library` | `ProblemSolverPage` |
| **3** | `/student/practice/daily` | `Daily Challenge` | `DailyChallengePage` |
| **4** | `/student/practice/quest` | `Quest` | `QuestPage` |
| **5** | `/student/practice/study-plans` | *(Redirect)* | `redirect('/student/practice?tab=plans')` |
| **6** | `/student/practice/study-plans/[slug]` | `Study Plans` | `StudyPlanDetailPage` |

---

### 7.1 Practice Library (`/student/practice`)
- **UI & Options:**
  - Sections: **`Popular Study Plans`**, **`Topics & Categories`**
  - Search input: **`"Search problems…"`**
  - Filter Dropdowns:
    - **Difficulty:** `Difficulty: All`, `Easy`, `Medium`, `Hard`
    - **Status:** `Status: All`, `Solved`, `Attempted`
    - **Acceptance:** `Acceptance: All`, `< 40%`, `40% – 60%`, `> 60%`
    - **Sort:** `Sort: Most Relevant`, `Difficulty: Easy to Hard`, `Acceptance: High to Low`, `Acceptance: Low to High`
  - Bookmark / Collection modal: `"Collection name (e.g. 'Binary Trees revision')"`, buttons **`Create`**, **`Remove`**, **`Close`**, **`Retry`**
- **Workflow:** Filter or search problems → click a problem to launch `/student/practice/[slug]` → or switch to `?tab=plans` to open a study plan.

---

### 7.2 Problem Solver (`/student/practice/[slug]`)
- **UI & Options:**
  - Split panes: **`Problem`**, **`Code`**
  - Language selector: **`Python`**, **`C++`**, **`Java`**, **`JavaScript`**
  - Input & helper buttons: **`Custom Input`** (placeholder `"Enter custom stdin input, then click Run…"`), **`Load Sample 1`**, **`Show Hint 1`**, **`Visualize`**, **`Reset`**, **`Prev`**, **`Back to Practice Library`** / **`Practice Library`**, **`Retry`**
- **Workflow:** Read the problem statement → choose a language → write code → test with **`Load Sample 1`** or **`Custom Input`** → optionally click **`Show Hint 1`** or **`Visualize`** → submit to update solved counts, XP, streaks, and knowledge map scores.
- **Troubleshooting:** If **`Problem not found`** displays, return via **`Back to Practice Library`** and verify the problem slug.

---

### 7.3 Daily Challenge (`/student/practice/daily`)
- **UI & Options:** **`Daily Challenge`**, **`Challenge Calendar`**, **`Streak Progress`**, **`Rewards This Week`**, **`Recent Daily Challenges`**, **`How Daily Challenge Works`** (*`Solve Daily`*, *`Maintain Streak`*, *`Earn Rewards`*, *`Improve Consistently`*).
- **Workflow:** Open `/student/practice/daily` → launch today's featured problem → solve it before the daily reset to increment your streak and claim weekly rewards.

---

### 7.4 Skill Quests & XP (`/student/practice/quest`)
- **UI & Options:**
  - Title: **`Quests & XP`**
  - Tabs / Filters: **`All Quests`**, **`Daily Quests`**, **`Weekly Quests`**, **`Skills & Milestones`**
  - Sections: **`Daily Quests`**, **`Weekly Quests`**, **`Weekly Progress`**, **`Skill & Achievement Quests`**, **`Badges Catalog`**
- **Workflow:** Switch between quest tabs to check completion progress, solve matching practice problems, and unlock XP rewards and catalog badges.

---

### 7.5 Study Plans Redirect (`/student/practice/study-plans`)
- Automatically performs a server-side redirect to **`/student/practice?tab=plans`**. Bookmarks and links from **More → Study Plans** land seamlessly on the Study Plans tab inside the Practice Library.

---

### 7.6 Study Plan Detail (`/student/practice/study-plans/[slug]`)
- **UI & Options:**
  - Search input: **`"Search title or topic…"`**
  - Buttons: **`Back to Study Plans`**, **`Retry`**
  - Badges / states: **`Pro Study Plan`**, **`Plan Completed! Outstanding Work!`**, **`Study Plan Not Found`**, **`Unable to Load Study Plan`**
- **Workflow:** Open a study plan card from `/student/practice?tab=plans` → search by title or topic → solve every problem in the plan → once 100% complete, return to `/student/certificates` (**Platform Skill Certifications** tab) to click **`Download PDF`** for your Study Plan Certificate.

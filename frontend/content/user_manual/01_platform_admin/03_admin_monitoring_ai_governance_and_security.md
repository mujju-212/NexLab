# Platform Admin Manual — Chapter 03: System Monitoring, AI Governance & Security

This manual is the exhaustive, click-by-click operational reference for NexLab **Platform Administrators** and **SREs** covering every monitoring, execution-resource, AI governance, kill-switch, compliance, and security console.

Every tab, button, dropdown option, modal, input field, badge, auto-refresh interval, and threshold below is documented directly from the live admin UI implementation.

### Pages Covered in This Chapter

| # | Route | Page Title | Source File |
| :--- | :--- | :--- | :--- |
| 1 | `/admin/monitoring` | System Monitoring & AI Ops | `frontend/app/admin/monitoring/page.tsx` |
| 2 | `/admin/monitoring/server-health` | Server Health (Redirect Shim) | `frontend/app/admin/monitoring/server-health/page.tsx` |
| 3 | `/admin/monitoring/docker-resources` | Execution Resources | `frontend/app/admin/monitoring/docker-resources/page.tsx` |
| 4 | `/admin/monitoring/ai-usage` | AI Usage, Trace Inspector & Governance | `frontend/app/admin/monitoring/ai-usage/page.tsx` |
| 5 | `/admin/security` | Security & Audit | `frontend/app/admin/security/page.tsx` |

> **Shared Monitoring Sub-Navigation (`AdminMonitoringTabs`):** On `/admin/monitoring/docker-resources` and `/admin/monitoring/ai-usage`, a shared monitoring tab bar switches between the monitoring views (`active="execution"` and `active="ai"`). On `/admin/monitoring`, deep-link tabs can be opened directly using `?tab=health`, `?tab=incidents`, `?tab=ai`, `?tab=sessions`, or `?tab=jobs`.

---

## Page 1: System Monitoring & AI Ops (`/admin/monitoring`)

### 1.1 Route, Sidebar Path & Access
- **Route:** `/admin/monitoring`
- **Deep-Link Query Parameter:** `?tab=health | incidents | ai | sessions | jobs` (invalid values default to `health`)
- **Sidebar Path:** **System Monitoring** (`AdminShell activePage="System Monitoring"`)
- **Access:** Platform Admin only

### 1.2 Complete UI & Options Reference Table

#### Header & Global Controls

| Control / Element | Type | Values / Format | Default / Behavior |
| :--- | :--- | :--- | :--- |
| **Overall Health Pill** | Status badge | `Healthy` (green), `Degraded` (amber), `Critical` (red) | `Critical` if `database` is `offline`/`down`/`error`/`unhealthy`/`disconnected`/`failed`. `Degraded` if `redis` or `execution` is `offline`/`disabled`/`down`/`error`/`unhealthy`/`degraded`/`not_configured`/`disconnected`/`failed`, or API latency `> 1500 ms`. Otherwise `Healthy`. |
| **`API: <N> ms`** | Metric pill | Measured round-trip ms of `GET /admin/health` | Tabular numerals; updates every 60s and on manual refresh. |
| **`Refresh`** | Button | — | Refetches queries **for the currently active tab only** (`health` + telemetry, `incidents` + counts, `ai` pricing/runs/top users, `sessions`, or `jobs`). |

#### Tab Bar

| Tab ID | Exact Tab Label | Auto-Refresh Interval | Badge Behavior |
| :--- | :--- | :--- | :--- |
| `health` | **Health & Providers** | Health: `60,000 ms`; Host Telemetry: `30,000 ms` | None |
| `incidents` | **Live Incidents** | `30,000 ms` (plus global count poll every `30,000 ms`) | Red numeric badge showing `counts.open` when `> 0` |
| `ai` | **AI Gateway, Pricing & Agent Runs** | Manual / on tab open | None |
| `sessions` | **Live Sessions & Execution** | `15,000 ms` | None |
| `jobs` | **Background Jobs** | Manual / on tab open | None |

#### Tab 1: **Health & Providers**

| Section | Card / Control | Exact Fields & Behavior |
| :--- | :--- | :--- |
| **Core Infrastructure** | **Primary Database** | Description: *"PostgreSQL / SQLAlchemy primary data store."* Displays `StatusPill` (`online`, `healthy`, `degraded`, `offline`, etc.). |
| | **Redis Cache / Queue** | Description: *"In-memory cache, rate limits, and pub/sub."* Displays `StatusPill`. |
| | **Execution Engine (Live Runner)** | Description: *"Live Docker sandbox daemon health & container runner."* Displays `StatusPill`. |
| | **LiveKit Media** | Description: *"Real-time audio/video classroom signaling."* Displays `health.livekit.status`, falling back to `configured` or `not_configured`. |
| **Host Compute & Execution Telemetry** | **Host CPU** | Percentage (`X.X%`), `TelemetryBar`, `<N> vCPU cores` (or `Logical cores`), and `Load a / b / c` when `load_avg` is returned. |
| | **Memory** | Percentage (`X.X%`), `TelemetryBar`, `used / total GB` (or `MB` when `< 1024 MB`), or `Memory metrics unavailable`. |
| | **Disk Usage** | Percentage (`X.X%`), `TelemetryBar`, `used GB / total GB`, or `Disk metrics unavailable`. |
| | **Execution Pool** | `<active_runs> / <max_concurrent>` (fallback `max_global` or `8`), `TelemetryBar`, `<queued_runs> queued · <N> active tenant(s)`. |
| | **DB Pool** | `<checked_out> / <size>` (or `Healthy` if size omitted), `TelemetryBar` (fallback 12% visual bar if size omitted), subtitle *"Primary SQLAlchemy connection pool"*. |
| | **Active runs by institution** | Conditional pill bar shown only when `per_institution_active` has entries (`<institution>: <count>`). |
| **AI Providers (Configured in Backend)** | **Groq**, **DeepSeek**, **OpenRouter**, **Gemini** | Each card shows `StatusPill` (fallback `not_configured`) and either `Active cooldowns: <keys>` or `No active rate-limit cooldowns`. |

> **`TelemetryBar` Color Thresholds:** Normal = card accent color; **>= 70%** = Amber (`#f59e0b`); **>= 85%** = Red (`#ef4444`). Values are clamped to `0–100%`.

#### Tab 2: **Live Incidents**

| Control / Element | Type | Exact Options / Default | Behavior |
| :--- | :--- | :--- | :--- |
| **KPI Strip (4 cards)** | Live counters | `Open`, `Critical Open`, `Acknowledged`, `Resolved` | Each displays a `Live` badge. `Critical Open` border turns red (`#fca5a5`) when `value > 0`. |
| **Status Filter** | Dropdown (`Filter incidents by status`) | `all` (`All Statuses`), `open` (`Open`), `acknowledged` (`Acknowledged`), `resolved` (`Resolved`) | Default: `all`. Queries `page=1, per_page=50`. |
| **Severity Filter** | Dropdown (`Filter incidents by severity`) | `all` (`All Severities`), `critical` (`Critical`), `high` (`High`), `medium` (`Medium`), `low` (`Low`) | Default: `all`. |
| **Source Filter** | Dropdown (`Filter incidents by source`) | `all` (`All Sources`), `http_500` (`HTTP 500`), `docker_runner` (`Docker Runner`), `docker_daemon` (`Docker Daemon`), `ai_provider` (`AI Provider`), `ai_quota` (`AI Quota`), `exam_session` (`Exam Session`), `host_resource` (`Host Resource`), `job_failure` (`Job Failure`) | Default: `all`. |
| **Incident Card** | Record card | Severity pill, `source` monospace tag, status pill, `×N occurrence(s)`, `title`, `detail`, `First:` & `Last:` timestamps, up to 6 `metadata` key/value pairs, optional `Resolution note:`. | Up to 50 incidents returned per query. |
| **`Create Support Ticket`** | Button | Shown when `linked_ticket_id` is empty | Calls `POST` via `adminOpsService.createTicketFromIncident(id)`. Toast reports new `#ticket_number` or already-linked ticket. |
| **`View Linked Ticket`** | Link | Shown when `linked_ticket_id` exists | Navigates to `/admin/support?ticket=<encoded_id>`. |
| **`Acknowledge`** | Button | Shown only when `status === 'open'` | Calls `adminOpsService.acknowledgeIncident(id)`. |
| **`Resolve`** | Button + Prompt Modal | Shown when `status !== 'resolved'` | Opens `promptDialog` titled **`Resolve incident?`**, optional field **`Resolution note (optional)`** (placeholder: `e.g. Restarted worker container / quota adjusted…`), confirm button **`Resolve`**. |
| **`Reopen`** | Button | Shown when `status === 'resolved'` | Calls `adminOpsService.reopenIncident(id)`. |

#### Tab 3: **AI Gateway, Pricing & Agent Runs**

| Section | Control / Field | Options / Default | Behavior |
| :--- | :--- | :--- | :--- |
| **AI Model Pricing (USD per 1M Tokens)** — Add Form | **Provider** dropdown | `groq`, `deepseek`, `openrouter`, `gemini` | Default: `groq`. |
| | **Model ID** text input | Placeholder: `Model ID (e.g. llama-3.3-70b-versatile)` | Required; **`Add Model`** is disabled while empty. |
| | **Input $/1M** number input | `step="0.01"`, `min="0"`, default `'0.00'` | Sent as `prompt_cost_per_1m`. |
| | **Output $/1M** number input | `step="0.01"`, `min="0"`, default `'0.00'` | Sent as `completion_cost_per_1m`. |
| | **`Add Model`** button | — | Calls `POST /admin/ai/pricing` with `is_active: true`; resets fields on success. |
| **Pricing Table** | Columns | `Provider`, `Model`, `Input $/1M` (`$X.XXXX`), `Output $/1M` (`$X.XXXX`), `Status` (`active`/`paused`), `Action` | Row button toggles between **`Disable`** and **`Enable`** via `PATCH /admin/ai/pricing/${id}` flipping `is_active`. |
| **Recent AI Agent Runs** | Table (latest 25) | `User` (`user_name` + `institution_name`), `Status`, `Tokens`, `When` | Reads `GET /admin/ai/agent-runs?page=1&per_page=25`. |
| **Top AI Consumers (30d)** | Table (top 15) | `User` (`full_name`/`email` + `institution_name`/`Direct User`), `Calls`, `Tokens`, `Est. Cost` (`$X.XXXX`) | Calls `adminOpsService.getAIUsageByUsers({ days: 30, limit: 15 })`. |

#### Tab 4: **Live Sessions & Execution**

| Control / Element | Exact Labels / Behavior |
| :--- | :--- |
| **Active LiveKit & Lab Sessions** Header | Badge shows `<N> active`. Auto-refreshes every `15,000 ms`. |
| **Table Columns** | `Session` (`title` or `id.slice(0, 12)`), `Institution`, `Status` (`StatusPill`), `Started`, `Action`. |
| **`Force End`** Button | Red button opening `confirmDialog` (**`Force end live session?`**, destructive confirm button **`Force End`**). Calls `adminOpsService.forceEndLiveSession(id)`. Action is audited. |

#### Tab 5: **Background Jobs**

| Control / Element | Exact Labels / Behavior |
| :--- | :--- |
| **Header Status Pill** | `active` if `scheduler_running` is true, else `paused`. |
| **Table Columns** | `Job ID` (monospace), `Schedule` (`trigger`), `Next Run`, `Status` (`scheduled` or `paused`), `Controls`. |
| **`Run Now`** Button | Purple button; immediately calls `adminOpsService.runJobNow(j.id)`. |
| **`Pause` / `Resume`** Button | Calls `adminOpsService.toggleJob(j.id)` and refreshes the job list. |

### 1.3 Detailed Step-by-Step "How to Use" Workflows

#### Workflow A: Triage & Resolve a Live Incident
1. Open `/admin/monitoring` and check the top-right status pill (`Healthy` / `Degraded` / `Critical`) and `API: <N> ms`.
2. Click the **`Live Incidents`** tab (or navigate to `/admin/monitoring?tab=incidents`). Notice the red badge count if any incidents are open.
3. Narrow the queue using the **Status**, **Severity**, and **Source** dropdowns (for example: `Open` + `Critical` + `Docker Daemon`).
4. Inspect the card's `title`, `detail`, `×N occurrence(s)`, `First:` / `Last:` timestamps, and up to 6 `metadata` key/value pairs.
5. Click **`Acknowledge`** to mark ownership while investigating.
6. If escalation to support is needed, click **`Create Support Ticket`**. Once linked, the button switches to **`View Linked Ticket`** (opens `/admin/support?ticket=<id>`).
7. When remediated, click **`Resolve`**. In the **`Resolve incident?`** modal, optionally enter a **Resolution note** explaining the fix, then click **`Resolve`**.
8. If the issue resurfaces, filter by **`Resolved`** and click **`Reopen`**.

#### Workflow B: Add or Disable AI Model Pricing
1. Open `/admin/monitoring?tab=ai` (**AI Gateway, Pricing & Agent Runs**).
2. In the **AI Model Pricing (USD per 1M Tokens)** form bar:
   - Select the **Provider** (`groq`, `deepseek`, `openrouter`, or `gemini`).
   - Enter the exact **Model ID** (e.g., `llama-3.3-70b-versatile`).
   - Enter **Input $/1M** and **Output $/1M** costs.
   - Click **`Add Model`**.
3. To retire a model from active cost attribution without deleting it, locate its row in the table and click **`Disable`**. Click **`Enable`** to restore it later.

#### Workflow C: Force-End a Runaway or Compromised Live Session
1. Click **`Live Sessions & Execution`** (`/admin/monitoring?tab=sessions`).
2. Locate the target session by `Session` title/ID and `Institution`.
3. Click **`Force End`**.
4. In the confirmation dialog (**`Force end live session?`**), confirm by clicking **`Force End`**. The termination is logged to the audit trail.

#### Workflow D: Run or Pause a Background Scheduler Job
1. Click **`Background Jobs`** (`/admin/monitoring?tab=jobs`).
2. Verify the top-right pill shows `Active` (`scheduler_running: true`).
3. To trigger a job immediately out-of-schedule, click **`Run Now`** on the job's row.
4. To suspend scheduled executions during maintenance, click **`Pause`**. Click **`Resume`** once maintenance is complete.

### 1.4 Alert Thresholds, Failure Modes & Troubleshooting Table

| Signal / Error Message | Threshold / Trigger | Likely Cause | Action |
| :--- | :--- | :--- | :--- |
| Top status pill: **`Critical`** | `database` is `offline`, `down`, `error`, `unhealthy`, `disconnected`, or `failed` | PostgreSQL unreachable or crashed | Check DB service/connection pool immediately; inspect `DB Pool` card on **Health & Providers**. |
| Top status pill: **`Degraded`** | `redis` or `execution` degraded/disabled/offline/not_configured, OR `API > 1500 ms` | Redis outage, Docker runner down, or heavy API latency | Check the degraded core service card and host CPU/Memory/Disk bars. |
| Telemetry bar turns **Amber / Red** | `>= 70%` (amber) / `>= 85%` (red) | CPU, RAM, Disk, Execution Pool, or DB Pool saturation | Scale compute/workers, check `Active runs by institution`, or pause non-critical background jobs. |
| `Host telemetry endpoint is currently unavailable.` | `adminService.getHostTelemetry()` errors | Telemetry collector endpoint failed or permission denied | Click **`Refresh`**; inspect backend logs for the telemetry route. |
| `No jobs registered in the current scheduler process.` | `jobsQuery.data.jobs` is empty | Scheduler disabled in this worker process or running in a separate replica | Confirm scheduler process is enabled and check backend worker topology. |
| Provider card shows `Active cooldowns: ...` | Rate-limit cooldown keys present | Upstream provider returned HTTP 429 or transient errors | Monitor failover or navigate to `/admin/monitoring/ai-usage` → **Kill Switch & Provider Health** to inspect/reset circuit-breakers. |

---

## Page 2: Server Health Redirect (`/admin/monitoring/server-health`)

### 2.1 Route, Sidebar Path & Access
- **Route:** `/admin/monitoring/server-health`
- **Access:** Platform Admin (immediate client-side redirect)
- **Purpose:** Legacy URL compatibility shim. Server health is consolidated onto `/admin/monitoring`.

### 2.2 Complete UI & Options Reference Table

| Element | Behavior |
| :--- | :--- |
| `ServerHealthRedirect` | Calls `router.replace('/admin/monitoring')` inside `useEffect` and renders `null`. No interactive controls exist on this route. |

### 2.3 Detailed Step-by-Step "How to Use" Workflows
1. Navigating to `/admin/monitoring/server-health` automatically redirects you to `/admin/monitoring` (**Health & Providers** tab).
2. Update any runbooks or bookmarks to point directly to `/admin/monitoring`.

### 2.4 Alert Thresholds, Failure Modes & Troubleshooting Table

| Signal | Cause | Action |
| :--- | :--- | :--- |
| Blank screen briefly before `/admin/monitoring` loads | Client-side `router.replace` transition | Normal behavior; if stuck, check browser console for JS/network errors and open `/admin/monitoring` directly. |

---

## Page 3: Execution Resources (`/admin/monitoring/docker-resources`)

### 3.1 Route, Sidebar Path & Access
- **Route:** `/admin/monitoring/docker-resources`
- **Sidebar Path:** **System Monitoring** → `AdminMonitoringTabs` (`active="execution"`)
- **Access:** Platform Admin only
- **Auto-Refresh:** Every **`30,000 ms`** (`executionService.getEngineHealth()` + `adminService.getFeatureFlags()`)

### 3.2 Complete UI & Options Reference Table

| Section / Card | Control / Field | Values / Format | Behavior |
| :--- | :--- | :--- | :--- |
| **Toolbar** | `Updated <time>` | Local timestamp | Shows time of last successful poll. |
| | **`Refresh status`** | Button | Manually refetches engine health and governance flag state; icon spins while loading. |
| **Not-Ready Warning Banner** | Conditional banner (`!health.ready`) | Friendly error diagnosis + expandable **`Technical details`** `<details>` showing raw `health.daemon_error` | Diagnoses missing Docker binary, socket permission denied, or refused connection automatically. |
| **KPI Card 1** | **Daemon** | `Online · <daemon_version>` (or `version unavailable`) / `Unavailable` | Driven by `health.daemon_ok`. |
| **KPI Card 2** | **Execution switch** | `Runtime: Enabled` / `Runtime: Disabled` + optional `Governance flag: Enabled/Disabled` | Adds `(runtime env overrides flag)` warning when `governanceFlag !== health.enabled`. |
| **KPI Card 3** | **Containers** | `<active_containers>` + `<orphan_containers> orphan container(s)` | Tracks active sandbox containers and leaked/orphaned containers. |
| **KPI Card 4** | **Docker-routed languages** | `<docker_languages>` | Subtitle: *"From configured compiler routing"*. |
| **Language routing** panel | **`Overrides active`** pill + `Routing overrides: <code>` | Conditional | Shown when `health.overrides` is truthy. |
| | Routing Table (Desktop) / Cards (Mobile) | Columns: `Language group`, `Language`, `Version` (monospace), `Engine` (`docker` neutral pill or other green pill) | Grouped by `item.group`. |
| **Configured images** panel | Header status pill | `All present` (green) or `<N> missing` (red) | Driven by `health.missing_images`. |
| | Image presence list | Checkmark (present) or red X (missing) next to each image name | Rendered from `Object.entries(health.images)`. |
| | **`Suggested action:`** | Conditional monospace command | Rendered when `health.action` is returned by the engine. |

### 3.3 Detailed Step-by-Step "How to Use" Workflows

#### Workflow A: Diagnose Why Code Execution Is Not Ready
1. Open `/admin/monitoring/docker-resources`.
2. If the warning banner says **`The execution service is not ready.`**, read the plain-English diagnosis first.
3. Click **`Technical details`** to expand the raw `health.daemon_error` string for the exact socket or CLI error.
4. Check the **`Daemon`** and **`Execution switch`** cards. Verify whether `Governance flag` disagrees with `Runtime: Enabled/Disabled` (`(runtime env overrides flag)`).

#### Workflow B: Verify Missing Docker Images & Language Routing
1. In **Configured images**, check the header pill (`All present` vs. `<N> missing`).
2. Scan the list for any red X entries indicating an unpulled/missing image.
3. Copy and run any command displayed under **`Suggested action:`** on the execution host.
4. Inspect **Language routing** to confirm whether `Overrides active` is redirecting any language away from Docker, then click **`Refresh status`** to confirm all images and the daemon turn green.

### 3.4 Alert Thresholds, Failure Modes & Troubleshooting Table

| Error / Warning | Exact UI Diagnosis | Resolution |
| :--- | :--- | :--- |
| `no such file or directory` + `docker` | *"The Docker CLI binary is not installed or not in PATH on the execution host."* | Install Docker CLI or verify `PATH` on the execution host; otherwise use browser-only preview languages. |
| `permission denied` | *"The execution service does not have permission to access the Docker socket."* | Fix Docker socket group ownership/permissions for the runner service user. |
| `connection refused` / `cannot connect to the docker daemon` | *"The Docker daemon is unreachable."* | Confirm the Docker service is running and the socket is mounted into the runner container. |
| `orphan_containers > 0` | Non-zero count under **Containers** | Check reaper status/logs on the execution host and prune stale sandbox containers if needed. |
| `(runtime env overrides flag)` | `code_execution_enabled` DB flag differs from `health.enabled` | Align the host runtime environment setting with the governance flag in `/admin/security` → **Feature Flags & Governance**. |

---

## Page 4: AI Usage, Trace Inspector & Governance (`/admin/monitoring/ai-usage`)

### 4.1 Route, Sidebar Path & Access
- **Route:** `/admin/monitoring/ai-usage`
- **Sidebar Path:** **System Monitoring** → `AdminMonitoringTabs` (`active="ai"`)
- **Access:** Platform Admin only

### 4.2 Complete UI & Options Reference Table

#### Sub-Navigation Tabs (`data-testid="ai-monitoring-subtabs"`)

| Tab ID | Exact Label | Badge | Purpose |
| :--- | :--- | :--- | :--- |
| `overview` | **Usage & Quotas** | None | Cross-institution spend/token metrics, Cost Guardrails alerts, daily trend chart, tenant table. |
| `traces` | **AI Trace Inspector** | None | User satisfaction, per-tool latency/failure table, searchable/paginated trace & tool-call payload replay. |
| `approvals` | **Pending Approvals** | Red count of `pending` + `escalated` items (`data-testid="approvals-badge-count"`) | Human-in-the-Loop (HITL) queue for approving/executing or rejecting high-impact AI tool actions. |
| `evals` | **Evals & Quality** | None | Automated 24-case Golden Eval Suite runner, KPIs, case breakdown, historical runs. |
| `governance` | **Tool Policy & Budget Auto-Downgrade** | None | Per-tenant monthly USD cap, auto-downgrade threshold, per-role tool toggles, policy version history & rollback. |
| `controls` | **Kill Switch & Provider Health** | None | Global & per-tenant AI kill switches, live provider circuit-breaker cards & manual resets. |

---

#### Tab 1: **Usage & Quotas** (`overview`)

| Control / Section | Exact Labels / Values | Default / Behavior |
| :--- | :--- | :--- |
| **Search Input** | Placeholder: `Filter by institution or plan…` | Client-side case-insensitive filter on `name` and `plan`. |
| **Time Window Dropdown** | `7` (`Last 7 days`), `30` (`Last 30 days`), `90` (`Last 90 days`) | Default: `30`. Trend chart caps at `Math.min(days, 30)`. |
| **`Refresh`** Button | — | Reloads cross-institution usage, trend data, and budget alerts. |
| **Cost Guardrails & Anomaly Alerts Banner** | Visible when unacknowledged alerts exist or loading alerts. Header badge: `<N> active`. Button: **`Refresh Alerts`**. | Card turns red if any alert is `critical`, amber otherwise. Each alert row shows badge (`<X>x Burn-Rate Spike` for burn alerts/`>=3x`, `<threshold_pct>% Budget Threshold`, or `alert_type`), institution name, timestamp, message with `($spend / $budget)`, and **`Acknowledge`** button (`POST /ai/harness/admin/budget-alerts/<id>/ack`). |
| **KPI Strip (5 cards)** | `Total Tokens`, `Total AI Calls`, `Est. Total Spend` (`$X.XXXX`), `Failure Rate` (red if `> 5%`, else amber), `Tenants Tracked` | Sums across all institutions plus `platform_unscoped`. |
| **Daily Platform AI Calls** Chart | Vertical bar chart (`last N days`) | Optional pill: `Platform / Unscoped: <calls> calls · <tokens> tokens`. Hover bar for `<date>: <calls> calls`. |
| **Cross-Institution Table (Desktop) / Cards (Mobile)** | Columns: `Institution` (links to `/admin/institutions/<id>`), `Plan`, `Calls`, `Tokens / Quota`, `Est. Cost`, `Share` (progress bar + %), `Reliability` (`X.X% err` + `<ms>`), `Top Features` (top 3 mapped via `FEATURE_LABELS`: `Hints`, `Code Hint`, `Error Explain`, `AI Coach`, `Code Assist`, `Viva Gen`, `Viva Eval`, `Quiz Gen`, `Agent`). | Quota utilization color: Green `< 80%`, Amber `>= 80%`, Red `>= 100%`. Failure rate turns red when `> 5%`. |

---

#### Tab 2: **AI Trace Inspector** (`traces`)

| Control / Section | Exact Labels / Values | Default / Behavior |
| :--- | :--- | :--- |
| **KPI Strip (4 cards)** | `Captured Traces` (current page count), `User Satisfaction` (`satisfaction_pct%`), `Thumbs Up / Down`, `Tools Monitored` | Loaded from `GET /ai/harness/admin/traces`. |
| **Per-Tool Latency & Failure Rates** Table | Columns: `Tool Name`, `Calls`, `Errors`, `Failure Rate` (red if `> 5%`, green otherwise), `Avg Latency` (`ms`) | Hidden if `per_tool_metrics` is empty. |
| **`Reload`** Button | `Reload` | Re-queries traces with current filters/page. |
| **Search Input** | Placeholder: `Search prompt, user, model…` | Pressing `Enter` or clicking **`Apply`** resets to page 1 and queries server. |
| **Role Filter** (`Filter traces by role`) | `""` (`All Roles`), `student` (`Student`), `instructor` (`Instructor`), `institution_admin` (`Institution Admin`), `platform_user` (`Platform User`), `admin` (`Admin`) | Default: `""`. Auto-reloads page 1 on change. |
| **Status Filter** (`Filter traces by status`) | `""` (`All Status`), `completed` (`Completed`), `failed` (`Failed`), `blocked` (`Blocked`) | Default: `""`. Auto-reloads page 1 on change. |
| **Page Size** (`Traces per page`) | `10` (`10 / page`), `20` (`20 / page`), `40` (`40 / page`), `100` (`100 / page`) | Default: `20`. Auto-reloads page 1 on change. |
| **`Apply`** Button | — | Resets to page 1 and executes search. |
| **Traces Table** | Columns: `User / Role`, `Prompt` (truncated with tooltip), `Model`, `Tools`, `Tokens / Cost` (`$X.XXXXX`), `Latency`, `Status`, Expand chevron (`Inspect trace payload` / `Collapse trace payload`). | Expanding a row opens **Full Trace & Tool-Call Payload Replay**: full `Prompt` plus one card per tool call showing `tool`, `duration_ms`, `OK` / `ERR: <error>`, formatted JSON **Arguments**, and JSON **Result / Error**. |
| **Pagination Footer** | `Page X of Y`, **`Prev`**, **`Next`** | `Next` disabled when `!has_more` or `page * per_page >= total`. |

---

#### Tab 3: **Pending Approvals** (`approvals`)

| Control / Section | Exact Labels / Values | Default / Behavior |
| :--- | :--- | :--- |
| **`Refresh`** Button | — | Reloads approvals matching current filter. |
| **Status Filter Pills** | `all`, `pending`, `escalated`, `executed`, `rejected`, `expired` | Default: `all`. |
| **Approval Request Card** | Badges: `<risk_level> risk` (`low`/`medium`/`high`/`critical`), `<status>`, `action_name` (monospace). Shows `title`, `requester_name` (`requester_role`), `institution_name`, `Expires <ts>`, and `Decision reason:` if present. | `escalated` cards render with a red border and soft red background. |
| **`JSON Payload`** / **`Hide Payload`** | Toggle button | Expands a dark `<pre>` block displaying formatted `item.payload`. |
| **`Approve & Execute`** | Green button (only on `pending` / `escalated`) | Opens `confirmDialog` (**`Approve & Execute Action?`**, danger styling for `high`/`critical` risk). On confirm calls `POST /ai/approvals/<id>/approve`. |
| **Rejection Reason Input + `Reject`** | Text input (`Placeholder: Rejection reason…`) + Red **`Reject`** button | **Reason is required** — clicking `Reject` with an empty reason shows an error toast. Calls `POST /ai/approvals/<id>/reject` with `{ reason }`. |

---

#### Tab 4: **Evals & Quality** (`evals`)

| Control / Section | Exact Labels / Values | Default / Behavior |
| :--- | :--- | :--- |
| **`Refresh`** Button | — | Reloads eval run history from `GET /ai/harness/admin/evals`. |
| **`Run Golden Eval Suite`** | Primary purple button | Calls `POST /ai/harness/admin/evals/run` (24-case suite). Shows `Running 24-Case Suite…` while executing and auto-selects newest run on completion. |
| **Top 4 KPI Cards** | `Overall Score`, `Socratic Non-Leak Rate`, `Tool Routing Accuracy`, `HITL & Citation Grounding` | Formatted as percentages; shows active run ID, `passed_count/total_cases cases passed`, timestamp, and duration (`s`). |
| **Case-by-Case Pass / Fail Breakdown** | Accordion list (green border = pass, red = fail) | Click any case row to expand `Expected:`, `Actual:`, `Rationale:`, and `Latency: <N>ms`. |
| **Historical Eval Runs** Table | Columns: `Timestamp`, `Run ID`, `Passed`, `Overall`, `Socratic Non-Leak`, `Tool Routing`, `HITL & Citation` | Clicking any row selects it and updates the KPI cards and case breakdown above. |

---

#### Tab 5: **Tool Policy & Budget Auto-Downgrade** (`governance`)

| Control / Section | Exact Labels / Values | Default / Behavior |
| :--- | :--- | :--- |
| **Institution Selector** | Dropdown (`Select institution for tool policy`) | Lists all institutions from `rows`; defaults to first institution. |
| **`Save Policy`** Button | `Save Policy` (`data-testid="save-tool-policy-btn"`) | Calls `aiService.updateToolPolicy(...)` and refreshes policy version history. |
| **Monthly USD Budget Cap ($)** | Number input (`min=0`, `step="1"`, placeholder `e.g. 50 (blank = unlimited)`) | Leaving blank sets `monthly_budget_usd: null` (unlimited). |
| **Auto-Downgrade Threshold (%)** | Number input (`min=10`, `max=100`) | Default: **`80`**. Automatically shifts traffic from quality models to economy fast pool at this % of budget. |
| **Live Spend Status** Box | `$<spend> / $<budget> (<util>%)` | Displays `Economy Auto-Downgrade ACTIVE` (amber) or `Standard Quality Pool Active` (green). |
| **Granular Per-Role Tool Permissions** | Role sub-tabs: `student`, `instructor`, `institution_admin`, `platform_user`, `admin` | Default: `student`. Grid of tool checkboxes (checked = **enabled**, unchecked = **disabled**, red border). |
| **Policy Version History & One-Click Rollback** | **`Refresh History`** button + revision cards (`vN`, `Current` green badge, timestamp, author, summary, structured diff pills `field: before → after`) | Non-current versions show a **`Rollback`** button opening `confirmDialog` (**`Rollback Policy to vN?`**, danger). Calls `POST /ai/harness/admin/policy-versions/<id>/rollback`. |

---

#### Tab 6: **Kill Switch & Provider Health** (`controls`)

| Control / Section | Exact Labels / Values | Default / Behavior |
| :--- | :--- | :--- |
| **Global AI Kill Switch** Card | Status badge: **`OPERATIONAL`** (green) or **`HALTED GLOBALLY`** (red). Buttons: **`Refresh`** and **`Activate Global Kill Switch`** (red) / **`Lift Global Kill Switch`** (green). | Opens `confirmDialog` before calling `PUT /ai/harness/admin/kill-switch` with `scope: 'global'`. Immediately blocks/restores all LLM and tool-harness calls across every tenant. |
| **Global Status Reason** | Text input (placeholder: `e.g. Emergency incident investigation or upstream outage`) | Shown to users/auditors. Default fallback when activating with blank input: `'Emergency global halt by platform admin'`. |
| **Per-Tenant Kill Switches** | One row per institution: `Active` (green) or `DISABLED — <reason>` (red), optional **`Reason (optional)`** input, and **`Disable AI`** / **`Re-enable AI`** button. | Disabling requires `confirmDialog` (**`Disable AI for <name>?`**). Re-enabling acts immediately. Calls `PUT /ai/harness/admin/kill-switch` with `scope: 'tenant'`. |
| **Provider Health & Circuit-Breakers** | **`Refresh`** button + card grid (one card per provider). | Each card shows provider ID, optional model, state badge (**`Closed`** green, **`Half-Open`** amber, **`Open`** red), 3 counters (**`Failures`**, **`Cooldown`** in seconds, **`In-Flight`**), optional `last_error` box, and **`Reset Circuit`** button (`POST /ai/harness/admin/provider-health/<provider>/reset`). |

### 4.3 Detailed Step-by-Step "How to Use" Workflows

#### Workflow A: Acknowledge a Budget Guardrail or Burn-Rate Spike Alert
1. Open `/admin/monitoring/ai-usage` on the **`Usage & Quotas`** tab.
2. If the **Cost Guardrails & Anomaly Alerts** banner appears, note the severity color (amber vs. red) and badge (`<N>% Budget Threshold` or `<X>x Burn-Rate Spike`).
3. Click **`Acknowledge`** on the alert row once reviewed.
4. Click the institution name in the table below (or switch to **`Tool Policy & Budget Auto-Downgrade`**) to adjust its cap or inspect top consumers.

#### Workflow B: Debug a Failed or Slow AI Response in Trace Inspector
1. Click the **`AI Trace Inspector`** tab.
2. Check **Per-Tool Latency & Failure Rates** for any tool with failure rate `> 5%` (highlighted red).
3. Filter by **Status** (`Failed` or `Blocked`), **Role**, or type a prompt/user/model keyword and press `Enter` (or click **`Apply`**).
4. Click the expand chevron on the target trace row to open **Full Trace & Tool-Call Payload Replay**.
5. Review the exact **Prompt**, each tool's `duration_ms` and status (`OK`/`ERR`), **Arguments** JSON, and **Result / Error** JSON.

#### Workflow C: Approve or Reject a Pending HITL Action
1. Click **`Pending Approvals`** (note the red badge count for `pending` + `escalated`).
2. Filter by **`escalated`** or **`pending`** to prioritize urgent actions.
3. Click **`JSON Payload`** to inspect every parameter before acting.
4. To execute: click **`Approve & Execute`**, then confirm in the dialog (**`Approve & Execute Action?`**).
5. To deny: type a clear reason in **`Rejection reason…`** (required), then click **`Reject`**.

#### Workflow D: Configure Budget Auto-Downgrade, Tool Permissions & Roll Back Policies
1. Click **`Tool Policy & Budget Auto-Downgrade`**.
2. Choose the target institution in the dropdown.
3. Set **Monthly USD Budget Cap ($)** (leave blank for unlimited) and **Auto-Downgrade Threshold (%)** (`10–100`, default `80`).
4. Under **Granular Per-Role Tool Permissions**, click each role tab (`student`, `instructor`, `institution_admin`, `platform_user`, `admin`) and uncheck any tool you want to disable for that role (disabled tiles turn red).
5. Click **`Save Policy`**. A new immutable version (`vN`) is appended to **Policy Version History & One-Click Rollback**.
6. To revert a bad change, locate the desired earlier revision, verify its `field: before → after` diff pills, click **`Rollback`**, and confirm in the dialog.

#### Workflow E: Execute the Golden Eval Harness (`24-Case Suite`)
1. Click **`Evals & Quality`**.
2. Click **`Run Golden Eval Suite`** and wait for `Running 24-Case Suite…` to complete.
3. Review the 4 KPI cards (**Overall Score**, **Socratic Non-Leak Rate**, **Tool Routing Accuracy**, **HITL & Citation Grounding**).
4. Expand any red (failed) case in **Case-by-Case Pass / Fail Breakdown** to compare `Expected`, `Actual`, and `Rationale`.
5. Click any row in **Historical Eval Runs** to compare against prior baseline runs.

#### Workflow F: Emergency AI Kill Switch & Circuit-Breaker Reset
1. Click **`Kill Switch & Provider Health`**.
2. **To isolate a single tenant:** enter an optional reason next to that institution, click **`Disable AI`**, and confirm.
3. **To halt ALL AI platform-wide:** enter a clear incident reason in **Global Status Reason**, click **`Activate Global Kill Switch`**, and confirm **`Disable AI Globally`**.
4. **To recover a tripped LLM provider:** inspect the provider card under **Provider Health & Circuit-Breakers**. If **`Open`** or **`Half-Open`** and the upstream outage has cleared, click **`Reset Circuit`**.
5. Once recovered, click **`Lift Global Kill Switch`** (or **`Re-enable AI`** on the tenant row).

### 4.4 Alert Thresholds, Failure Modes & Troubleshooting Table

| Signal / Error | Threshold / Trigger | Meaning | Resolution |
| :--- | :--- | :--- | :--- |
| Budget alert `warning` / `critical` | `>= 80%` (warning) / `>= 100%` (critical) of monthly USD cap | Tenant approaching or exceeding budget | Verify whether `Economy Auto-Downgrade ACTIVE` is engaged; raise cap or review tenant traces. |
| Burn-rate spike alert | `>= 3x` normal spend rate | Sudden runaway loop, abuse, or bot activity | Filter traces for that tenant, consider **Per-Tenant Kill Switch**, and acknowledge alert after mitigation. |
| Provider circuit **`Open`** | Repeated upstream failures | Traffic is blocked during cooldown (`cooldown_remaining_s`) | Check upstream provider status and `last_error`; wait for cooldown or click **`Reset Circuit`** once healthy. |
| Failure Rate turns **Red** | `> 5%` | Elevated AI call or tool failure rate | Open **AI Trace Inspector**, filter by `Failed`, and inspect tool-call error JSON. |
| `Please enter a reason before rejecting.` | Empty rejection input | Rejection requires an audit trail reason | Fill in the **`Rejection reason…`** input before clicking **`Reject`**. |

---

## Page 5: Security & Audit (`/admin/security`)

### 5.1 Route, Sidebar Path & Access
- **Route:** `/admin/security`
- **Sidebar Path:** **Security & Audit** (`AdminShell activePage="Security & Audit"`)
- **Access:** Platform Admin only

### 5.2 Complete UI & Options Reference Table

#### Header & Tabs

| Control / Tab ID | Exact Label | Behavior |
| :--- | :--- | :--- |
| **`Refresh`** Button | `Refresh` | Refetches the currently active tab's query. |
| Tab `audit` | **Audit Log** | Platform-wide immutable audit events, filters, CSV export, and detail modal. |
| Tab `integrity` | **Integrity Escalations** | Cross-tenant proctor & plagiarism escalations with search/institution filters and detail modal. |
| Tab `gdpr` | **GDPR & Data Rights** | User lookup, GDPR JSON export queueing/downloads, and typed-confirmation right to erasure. |
| Tab `flags` | **Feature Flags & Governance** | 8 platform-wide live toggles synced with `/admin/settings` plus Docker runtime mismatch check. |

#### Tab 1: **Audit Log** (`audit`)

| Control / Field | Exact Values / Options | Default / Behavior |
| :--- | :--- | :--- |
| **Window Buttons** | **`7d`**, **`30d`**, **`90d`** | Default: **`30d`**. Resets to page 1. |
| **Action Filter** dropdown | `""` (`All Actions`) + dynamic action names from `getAuditLogSummary(days)` sorted alphabetically | Default: `""`. |
| **Severity Filter** dropdown | `""` (`All Severities`), `critical` (`Critical`), `warning` (`Warning`), `info` (`Info`), `high` (`High`), `medium` (`Medium`), `low` (`Low`) | Default: `""`. |
| **`Export CSV`** button | Downloads `nexlab_audit_logs_<days>d_<YYYY-MM-DD>.csv` | Uses active `days`, `action`, and `severity` filters via `/admin/governance/audit-logs/export`. |
| **Table Columns** | `Timestamp`, `Action` (monospace), `Actor` (`actor_name` + `actor_email`/`actor_role`/`system`), `Severity` (pill), `Detail` | `50` events per page via `TablePagination`. Clicking any row or mobile card opens **Audit Event Detail** modal. |
| **Empty-State Actions** | **`Try 90d window`** (if `days < 90`), **`Clear Filters`** (if action/severity set) | Quickly widens or clears filters. |
| **Audit Event Detail Modal** | Fields: `Action`, `Actor` (`name` + `email`), `Time`, `IP`, and monospace `detail` block | Dismisses via **X**, backdrop click, or **`Escape`**. |

#### Tab 2: **Integrity Escalations** (`integrity`)

| Control / Field | Exact Values / Options | Default / Behavior |
| :--- | :--- | :--- |
| **Type Filter Buttons** | **`all`**, **`proctor`**, **`plagiarism`** | Default: **`all`**. Resets to page 1 (`20` escalations/page). |
| **Search Input** | Placeholder: `Search student or event…` | Client-side filter on institution, student name(s), event type, type, and severity. |
| **Institution Dropdown** | `""` (`All Institutions`) + unique `institution_name` values on current page | Client-side filter. |
| **Counters** | `Proctor High: <N>` (red), `Plagiarism Open: <N>` (amber) | Displayed right-aligned in toolbar. |
| **Table Columns** | `Type`, `Institution`, `Details` (`student · event_type` or `student_a ↔ student_b (X% match)`), `Severity`, `Timestamp`, `Actions` (**`View`** button) | Clicking **`View`** opens **Escalation Detail Modal**. |
| **Escalation Detail Modal** | Shows `Institution`, `Severity`, `Status`, `Timestamp`, summary box, **`Open Institutions`** link (`/admin/institutions/<institution_id>`), and **`Close`** button. | Closes via **X**, backdrop click, **`Close`**, or **`Escape`**. |

#### Tab 3: **GDPR & Data Rights** (`gdpr`)

| Control / Field | Exact Label / Placeholder | Behavior |
| :--- | :--- | :--- |
| **Find User (email or name)** | Placeholder: `Search user by email or name…` | Live lookup triggers when input length `>= 2` (up to 5 matches via `adminUsersService.listUsers`). Selecting a user populates `Target User ID`. |
| **Target User ID** | Placeholder: `Enter user UUID...` | Accepts direct UUID entry or auto-populated selection. |
| **Reason (for audit log)** | Default: `'GDPR right-to-erasure request'` | Stored in audit log during erasure. |
| **Selected User Banner** | Shows `full_name`, `email`, `id`, and **`Clear`** button | Shown when a user is chosen from lookup. |
| **`Queue GDPR JSON Export`** | Purple button (disabled if `Target User ID` blank) | Calls `adminGovernanceService.createExport(uid, 'gdpr')`. |
| **`GDPR Erase User`** | Red button (disabled if `Target User ID` blank) | Opens **Confirm GDPR Erasure** modal. |
| **Export Jobs Table** | Columns: `Job ID`, `User ID`, `Status` (`ready` green / other amber), `Expires`, `Download` (**`Download JSON`** when `ready`) | Downloads `gdpr-export-<jobId>.json` via `/admin/exports/<jobId>`. |
| **Confirm GDPR Erasure Modal** | Shows target user info, warning, text input (`Placeholder: Type ERASE`), **`Cancel`**, and **`Confirm Erase`** | **`Confirm Erase`** stays **disabled** until input equals exact uppercase **`ERASE`**. Calls `POST /admin/users/<uid>/gdpr-erase` with `{ confirm: true, reason }`. |

#### Tab 4: **Feature Flags & Governance** (`flags`)

All 8 live switches are synced with `/admin/settings` and update immediately via `adminService.toggleFeatureFlag(flag, value)`:

| Flag Key | Exact UI Label | Description |
| :--- | :--- | :--- |
| `ai_hints_enabled` | **AI Hint System** | Allow AI-powered hints and feedback during lab sessions. |
| `code_execution_enabled` | **Code Execution (Docker)** | Allow students to run code against test cases in the sandbox. *(Displays `Runtime: Enabled/Disabled` badge and mismatch warning link to `/admin/monitoring/docker-resources` if host env overrides the DB flag.)* |
| `allow_self_registration` | **Self Registration** | Allow new institutions and direct learners to self-register. |
| `live_video_enabled` | **Live Video Classrooms** | Enable WebRTC audio/video sessions via LiveKit. |
| `plagiarism_checks_enabled` | **Plagiarism & Integrity Scans** | Run automated similarity and behavioral integrity checks. |
| `public_playgrounds_enabled` | **Public Playgrounds** | Allow learners to share read-only playground links. |
| `certificates_enabled` | **Credential Certificates** | Enable course and study-plan certificate issuance & public verify. |
| `ai_copilot_enabled` | **AI Harness Copilot** | Enable role-scoped AI Copilot panel across portals. |

### 5.3 Detailed Step-by-Step "How to Use" Workflows

#### Workflow A: Investigate & Export Audit Logs
1. Open `/admin/security` on the **`Audit Log`** tab.
2. Select **`7d`**, **`30d`**, or **`90d`**.
3. Filter by **Action** and/or **Severity** (e.g., `critical` or `high`).
4. Click any row to open the **Audit Event Detail** modal and inspect the actor's IP address and full `detail` payload.
5. Click **`Export CSV`** to download the filtered dataset as `nexlab_audit_logs_<days>d_<date>.csv`.

#### Workflow B: Review a Cross-Tenant Integrity Escalation
1. Click **`Integrity Escalations`**.
2. Filter by type (**`proctor`** or **`plagiarism`**), type a student/event search query, or select an **Institution**.
3. Click **`View`** on a row to open the detail modal.
4. Click **`Open Institutions`** to navigate directly to `/admin/institutions/<institution_id>` for tenant-level follow-up.

#### Workflow C: Fulfill a GDPR JSON Export Request
1. Click **`GDPR & Data Rights`**.
2. Search the requester by email or name in **`Find User (email or name)`** (at least 2 characters) and click their entry, OR paste their UUID into **`Target User ID`**.
3. Click **`Queue GDPR JSON Export`**.
4. In the **Export Jobs** table below, wait until `Status` changes to **`ready`** (use **`Refresh`** to poll), then click **`Download JSON`** before the `Expires` timestamp.

#### Workflow D: Permanently Anonymize a User (Right to Erasure)
1. On **`GDPR & Data Rights`**, select the target user via lookup or paste their exact UUID.
2. Verify/edit **`Reason (for audit log)`** (defaults to `GDPR right-to-erasure request`).
3. Click **`GDPR Erase User`**.
4. In the **`Confirm GDPR Erasure`** modal, double-check the displayed name, email, role, and UUID.
5. Type **`ERASE`** (exact uppercase) into the confirmation field to unlock **`Confirm Erase`**.
6. Click **`Confirm Erase`**. PII is permanently anonymized and the account is deactivated.

#### Workflow E: Toggle Platform Governance Feature Flags
1. Click **`Feature Flags & Governance`**.
2. Locate the flag card and click its **`On` / `Off`** switch (`role="switch"`).
3. For **`Code Execution (Docker)`**, confirm the **`Runtime: Enabled/Disabled`** badge matches your toggle. If an amber warning appears, click **`View Execution Resources`** to reconcile the host runtime environment setting.

### 5.4 Alert Thresholds, Failure Modes & Troubleshooting Table

| Issue / Warning | Cause | Resolution |
| :--- | :--- | :--- |
| **`Confirm Erase`** button remains disabled | Typed confirmation is not exact uppercase `ERASE` | Type `ERASE` (no trailing spaces, all caps) into `Type ERASE`. |
| **`Download JSON`** button missing in Export Jobs | Job `status` is not yet `ready` | Click **`Refresh`** in the page header until `status` transitions to `ready`. |
| `Runtime environment currently overrides this governance flag.` | `code_execution_enabled` DB toggle conflicts with `health.enabled` on runner host | Open `/admin/monitoring/docker-resources` and align the host environment flag with the DB governance toggle. |
| Empty Audit Log with filters active | Narrow `days` window or restrictive `action`/`severity` combo | Click **`Try 90d window`** or **`Clear Filters`** in the empty state. |
| User lookup dropdown shows no results | Query `< 2` characters or no matching email/name | Type at least 2 characters or paste the user's UUID directly into **Target User ID**. |

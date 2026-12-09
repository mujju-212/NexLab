<div align="center">

<img src="files/logo.png" alt="NexLab Logo" width="240" />

# NexLab
### Next-Generation AI-Powered Virtual Laboratory & Learning Experience Platform

**Enterprise multi-tenant virtual lab engineered for engineering colleges, autonomous universities, and self-serve programmers.**  
Live proctored coding labs · 65 role-scoped AI agent tools · PostgreSQL 17 FORCE RLS · Dockerized code execution · Invariant-driven automated grading · ML behavioral focus scoring · MOSS-grade plagiarism clustering · 2,700+ problem practice tier.

[![Python 3.13](https://img.shields.io/badge/Python-3.13-3776AB?style=flat-square&logo=python&logoColor=white)](https://www.python.org/)
[![Flask 3.0](https://img.shields.io/badge/Flask-3.0.3-000000?style=flat-square&logo=flask&logoColor=white)](https://flask.palletsprojects.com/)
[![Next.js 15](https://img.shields.io/badge/Next.js-15.5_(App_Router)-000000?style=flat-square&logo=next.js&logoColor=white)](https://nextjs.org/)
[![React 19](https://img.shields.io/badge/React-19-61DAFB?style=flat-square&logo=react&logoColor=black)](https://react.dev/)
[![TypeScript](https://img.shields.io/badge/TypeScript-5.x-3178C6?style=flat-square&logo=typescript&logoColor=white)](https://www.typescriptlang.org/)
[![PostgreSQL 17](https://img.shields.io/badge/PostgreSQL-17_(FORCE_RLS)-4169E1?style=flat-square&logo=postgresql&logoColor=white)](https://www.postgresql.org/)
[![Socket.IO](https://img.shields.io/badge/Socket.IO-v4-010101?style=flat-square&logo=socket.io&logoColor=white)](https://socket.io/)
[![LiveKit](https://img.shields.io/badge/LiveKit-WebRTC_Cloud-002B36?style=flat-square)](https://livekit.io/)
[![AI Router](https://img.shields.io/badge/AI-Groq%20%7C%20OpenRouter%20%7C%20Gemini-F05A28?style=flat-square)](https://groq.com/)
[![Docker Runner](https://img.shields.io/badge/Code_Runner-Docker_Sandbox-2496ED?style=flat-square&logo=docker&logoColor=white)](https://www.docker.com/)
[![GitDiagram](https://img.shields.io/badge/GitDiagram-Interactive_Map-7C3AED?style=flat-square)](https://gitdiagram.com/mujju-212/nexlab)

<br />

<img src="files/hero.png" alt="NexLab Hero Banner" width="100%" />

<br />

[Overview](#-executive-overview) •
[Architecture](#-system-architecture) •
[Role Portals](#-role-based-portals) •
[AI Harness](#-ai-copilot--agent-harness) •
[ML & Proctoring](#-ml-behavioral-proctoring--integrity) •
[Security & Billing](#-security-multi-tenant-rls--billing) •
[Code Execution](#-sandboxed-code-execution-engine) •
[Quickstart](#-quickstart--local-setup) •
[Demo Credentials](#-default-demo-credentials) •
[Invariants](#-the-8-system-invariants) •
[Documentation](#-documentation-index)

</div>

## Executive Overview

Traditional computer science and engineering laboratory courses struggle with three recurring gaps:

1. **Passive "Copy-Paste" Labs**: Students submit code written elsewhere with no visibility into independent problem-solving or process.
2. **Blind Live Observation**: Instructors cannot monitor 40–80 simultaneous coding sessions, resulting in unobserved malpractice and delayed feedback.
3. **Subjective & Brittle Grading**: Evaluation is manual, inconsistent across sections, and vulnerable to grade inflation or audit omissions.

**NexLab** closes all three gaps by unifying a **network-isolated Docker coding IDE**, **continuous ML behavioral proctoring**, a **mathematically invariant grading engine**, **enterprise PostgreSQL Row-Level Security**, and **role-scoped AI agents** into a single multi-tenant platform.

### Key Capabilities

- **Institutional Multi-Tenancy with FORCE RLS**: Strict `institution_id` isolation across PostgreSQL 17 tables, per-request session context (`app.current_institution_id`), authentication flows, institutional RAG documents, and audit logs.
- **Continuous Behavioral Proctoring**: Mandatory screen share on join, automated 30-second canvas snapshots, tab-switch and fullscreen telemetry, LiveKit WebRTC supervision, and a Random Forest focus risk classifier (`ROC-AUC = 0.9266`).
- **Interactive Experiment Studio & Invariant Grading**: Structured lab authoring with theory notes, starter templates, public/hidden test suites, and 5-part weighted rubrics summing to 100 points—excluding unassessed components from the denominator rather than scoring them as zero.
- **Claw-Code AI Harness**: 65 role-scoped tools across 5 personas with multi-turn planning, mandatory SHA-256 Human-in-the-Loop (HITL) approval digests, institutional RAG memory, SSRF-pinned provider egress, and strict anti-hallucination guarantees.
- **Socratic Tutoring**: Escalating 3-tier algorithmic guidance that never leaks full solutions, paired with small, capped rubric deductions.
- **Authoritative Multi-Currency Billing & Fail-Closed Quotas**: Server-authoritative Razorpay and Stripe checkout using ISO 4217 minor units, atomic `WebhookEvent` deduplication, immutable paid invoices, and fail-closed AI and Docker compute quotas.
- **Free Practice Platform Tier**: Standalone self-serve portal with **2,700+ curated DSA and systems problems**, daily challenges, gamified XP, streaks, study plans, and community leaderboards.

## System Architecture

NexLab is structured across four decoupled tiers: five Next.js 15 App Router portals, an edge middleware & Flask-SocketIO real-time gateway, a modular Flask 3.0 backend with background workers, and isolated data, compute, WebRTC, and AI provider backends.

<p align="center">
  <img src="files/diagrams/system-architecture.png" alt="NexLab System Architecture" width="100%" />
</p>

### End-to-End Codebase Workflow

How each of the 5 user personas flows from Next.js 15 App Router modules through Flask 3.0 blueprints, core engines, and PostgreSQL `FORCE RLS` storage. Open the standalone [Interactive Architecture Explorer](files/architecture-map.html) (pan, zoom, search, flow highlighting &amp; direct GitHub links) or browse the [live GitDiagram map](https://gitdiagram.com/mujju-212/nexlab).

<p align="center">
  <img src="files/diagrams/codebase-workflow.png" alt="NexLab End-to-End Codebase Workflow Map" width="100%" />
</p>

<details>
<summary><b>Interactive Clickable Flowchart (GitHub Native Mermaid)</b></summary>

```mermaid
flowchart LR
  subgraph ACTORS["01 · Actors"]
    A1(["Platform Admin"])
    A2(["Institution Admin"])
    A3(["Instructor"])
    A4(["Student"])
    A5(["Practice Learner"])
  end

  subgraph FE["02 · Frontend Portals (Next.js 15)"]
    F1["Admin Web App<br/>frontend/app/admin/"]
    F2["Institution Web App<br/>frontend/app/institution/"]
    F3["Instructor Web App<br/>frontend/app/instructor/"]
    F4["Student Lab IDE<br/>frontend/app/student/"]
    F5["Practice Portal<br/>frontend/app/practice/"]
  end

  subgraph BE["03 · API Blueprints (Flask 3.0)"]
    B1["Platform Admin API<br/>admin/platform.py"]
    B2["Institution API<br/>institution/routes.py"]
    B3["Instructor API<br/>instructor/routes.py"]
    B4["Student Lab API<br/>student/routes.py"]
    B5["Practice API<br/>practice/routes.py"]
  end

  subgraph ENG["04 · Core Engines & Services"]
    E1["Claw-Code AI Harness<br/>ai/harness_v3.py · role_tools.py"]
    E2["Code Execution Engine<br/>exec_engine/ (Docker)"]
    E3["ML & Analytics<br/>ml/ · analytics/"]
    E4["Core Domain Services<br/>services/"]
  end

  subgraph DATA["05 · Data, RLS & Runtime"]
    D1[("ORM Models<br/>backend/app/models/")]
    D2["Tenant RLS Context<br/>backend/app/db_rls.py"]
    D3[("PostgreSQL 15/17<br/>FORCE RLS · pgvector(768)")]
    D4["Docker · LiveKit<br/>Groq / OpenRouter / Gemini"]
  end

  A1 --> F1
  A2 --> F2
  A3 --> F3
  A4 --> F4
  A5 --> F5

  F1 -->|/api/admin| B1
  F2 -->|/api/institution| B2
  F3 -->|/api/instructor| B3
  F4 -->|/api/student| B4
  F5 -->|/api/practice| B5

  B1 --> E1
  B1 --> E4
  B2 --> E1
  B2 --> E3
  B2 --> E4
  B3 --> E1
  B3 --> E3
  B3 --> E4
  B4 --> E2
  B4 --> E3
  B4 --> E1
  B5 --> E2
  B5 --> E1

  E1 --> D2
  E1 --> D4
  E2 --> D4
  E3 --> D1
  E4 --> D1
  D1 --> D3
  D2 --> D3

  click F1 "https://github.com/mujju-212/NexLab/tree/main/frontend/app/admin"
  click F2 "https://github.com/mujju-212/NexLab/tree/main/frontend/app/institution"
  click F3 "https://github.com/mujju-212/NexLab/tree/main/frontend/app/instructor"
  click F4 "https://github.com/mujju-212/NexLab/tree/main/frontend/app/student"
  click F5 "https://github.com/mujju-212/NexLab/tree/main/frontend/app/practice"
  click B1 "https://github.com/mujju-212/NexLab/blob/main/backend/app/admin/platform.py"
  click B2 "https://github.com/mujju-212/NexLab/blob/main/backend/app/institution/routes.py"
  click B3 "https://github.com/mujju-212/NexLab/blob/main/backend/app/instructor/routes.py"
  click B4 "https://github.com/mujju-212/NexLab/blob/main/backend/app/student/routes.py"
  click B5 "https://github.com/mujju-212/NexLab/blob/main/backend/app/practice/routes.py"
  click E1 "https://github.com/mujju-212/NexLab/blob/main/backend/app/ai/harness_v3.py"
  click E2 "https://github.com/mujju-212/NexLab/tree/main/backend/app/exec_engine"
  click E3 "https://github.com/mujju-212/NexLab/tree/main/backend/app/ml"
  click E4 "https://github.com/mujju-212/NexLab/tree/main/backend/app/services"
  click D1 "https://github.com/mujju-212/NexLab/tree/main/backend/app/models"
  click D2 "https://github.com/mujju-212/NexLab/blob/main/backend/app/db_rls.py"
  click D3 "https://github.com/mujju-212/NexLab/blob/main/backend/migrations/versions/f6a7b8c9d0e2_reconcile_rls_and_live_schema.py"
```

</details>

## Role-Based Portals

NexLab ships with 5 dedicated, role-tailored interfaces behind unified HttpOnly cookie authentication and Next.js edge middleware:

| Role | Route Base | Target Audience | Primary Responsibilities |
|---|---|---|---|
| **Platform Super Admin** | `/admin` | Cloud Operations & Platform Leads | Tenant provisioning, global billing & MRR/ARR analytics, two-person approvals, impersonation governance, AI kill-switches |
| **Institution Admin** | `/institution` | Deans, HODs, Lab Superintendents | Academic hierarchy, department/batch/section setup, faculty & student rosters, AI token budgeting, audit logs, billing |
| **Lab Instructor** | `/instructor` | Professors, TAs, Lab Assistants | Experiment authoring studio, live lab conductor room, automated grading hub, viva voce grading, 11-tab cohort analytics |
| **Enrolled Student** | `/student` | College Students in Enrolled Cohorts | Proctored live lab IDE, pre-lab quizzes, Socratic AI hints, exam runner with offline queue, mastery & ranking dashboards |
| **Free Platform User** | `/practice` | Self-Directed Learners & Developers | 2,700+ problem practice bank, tracks, daily quests, XP progression, ad-hoc playground, public profile showcase |

### 1. Platform Super Admin (`/admin/dashboard`)
- **Tenant & Lifecycle Governance**: Provision, suspend, and configure institutions with custom plan caps, compute quotas, and AI token budgets.
- **Two-Person Approvals & Safe Impersonation**: Enforces multi-step approvals for sensitive actions and read-only impersonation sessions with DB row locks and partial unique constraints.
- **Global Observability & Revenue**: Tracks active Docker containers, execution latency, AI provider consumption, and currency-grouped MRR/ARR across institutional and individual subscriptions.

### 2. Institution Admin (`/institution/dashboard`)
- **Academic Structure Hierarchy**: Manage Academic Years → Departments → Batches → Sections → Subjects.
- **User & Roster Lifecycle**: Bulk onboarding with CSV repair assistance, credential issuance, role assignment, and immediate session revocation.
- **AI Quota & Billing Control**: Enforce daily/monthly token meters per tenant, manage Razorpay/Stripe plan upgrades and quota-checked downgrades, and export sanitized invoices.
- **Compliance & Audit Trails**: Tamper-evident audit logs covering administrative actions, grade edits, and security anomalies.

### 3. Lab Instructor (`/instructor/dashboard`)
- **Experiment Authoring Studio**: Author rich labs with markdown instructions, starter code, hidden/public test suites, and customizable 100-point rubrics.
- **Live Conductor Conference**: Broadcast announcements, run live polls, inspect student screen and camera streams one at a time via LiveKit WebRTC, extend lab durations, grant extra attempts, and score viva voce inline.
- **Automated Grading Hub & 11-Tab Analytics**: Review automated verdicts, inspect code diffs and plagiarism clusters, and analyze Overview, Students, Experiments, Attendance, Engagement, Mastery, Rankings, Integrity, Trends, and AI Usage.

### 4. Enrolled Student (`/student/dashboard`)
- **Proctored Lab IDE**: Distraction-free editor supporting Python, C, C++, and Java with real-time sandbox test execution and pre-lab quiz gates.
- **Socratic AI Tutor**: Three escalating hint tiers (`Tier 1: -3 pts`, `Tier 2: -7 pts`, `Tier 3: -12 pts`, capped at `-15 pts` total) focused strictly on conceptual and algorithmic guidance.
- **Personal Mastery & Rankings**: Concept mastery radar charts, historical score distributions, certificates with public verification codes (`/verify/[code]`), and viva feedback.

### 5. Free Practice Platform (`/practice/dashboard`)
- **2,700+ Curated Problems**: Taxonomy spanning Data Structures, Algorithms, Mathematics, and Systems Programming with study plans and custom problem creator tools.
- **Gamification & Playground**: XP gains, levels, streak freezes, daily/weekly quests, interactive multi-language playground, and public showcase profiles (`/u/[slug]`).

## AI Copilot & Agent Harness

NexLab runs a shared **Claw-Code Multi-Turn Agent Harness** (`backend/app/ai/harness.py`, `harness_v3.py`, `worldclass_routes.py`) where the verified JWT deterministically binds each request to its role catalog, tenant RLS context, kill-switch policies, and token budget.

<p align="center">
  <img src="files/diagrams/ai-harness-architecture.png" alt="Claw-Code AI Copilot and Agent Harness Pipeline" width="100%" />
</p>

### Role-Scoped Tool Catalog (65 Tools)
- **Institution Admin (30 Tools)**: Campus provisioning, department/subject creation, student enrollment, quota adjustments, institutional RAG search, and executive report compilation.
- **Instructor (14 Tools)**: Live lab conductor actions, bulk autograding, experiment/assignment creation, and section analytics extraction (restricted from admin-only confirmation actions).
- **Student (10 Tools)**: Socratic code analysis, test failure explanation, syntax diagnosis, and experiment study summaries.
- **Platform User (11 Tools)**: Algorithm hints, complexity analysis, problem search, and study plan recommendations.

### Multi-Provider Resilience & Safety Controls
- **3-Tier Failover Chain**: Primary **Groq LPU** (`qwen/qwen3.8-27b`, `openai/gpt-oss-120b`, `openai/gpt-oss-20b`) → Secondary **OpenRouter Free Pool** → Tertiary **Gemini 2.5/3.0 Flash**, with automatic HTTP cooldowns (`429` → 60s, `400/404` → 3600s, `5xx` → 300s).
- **SSRF-Pinned Outbound Transport**: All provider and RAG embedding calls route through `_SSRFPinnedSyncBackend` (`httpcore`) with `follow_redirects=False`, validating resolved IPs at socket connection time to eliminate DNS-rebinding TOCTOU.
- **HITL Approval Integrity**: Destructive actions require explicit confirmation cards with mandatory SHA-256 `expected_digest` verification (`409 PREVIEW_DIGEST_MISMATCH`) and fresh DB requester re-validation before execution.
- **Honest AI & Socratic Guarantees**: No action is reported as completed without a verified database observation, and student/practice agents never reveal direct copy-paste solutions.

## ML Behavioral Proctoring & Integrity

NexLab combines real-time Socket.IO telemetry with Scikit-Learn ML pipelines to preserve exam-grade integrity without intrusive native spyware:

<p align="center">
  <img src="files/diagrams/ml-proctoring-pipeline.png" alt="ML Behavioral Proctoring and Academic Integrity Pipeline" width="100%" />
</p>

- **Real-Time Focus Risk Scoring**: 30-second telemetry windows (tab switches, fullscreen exits, keystroke burst dynamics, mouse/idle intervals, and WebRTC frame hashes) feed a trained Random Forest classifier (`ROC-AUC = 0.9266`) outputting live **Normal (0–30)**, **Suspicious (31–70)**, and **Critical (71–100)** risk bands.
- **Live Screen Sampling**: Client canvas capture uploads 30-second snapshots to tenant-scoped storage for instructor timeline playback.
- **MOSS-Grade Plagiarism Clustering**: Post-lab workers run a two-stage similarity pipeline—fast `difflib` token overlap pre-filtering followed by TF-IDF N-gram cosine similarity—automatically clustering pairs scoring `>= 0.85` with side-by-side diffs.
- **Bayesian Knowledge Tracing (BKT)**: Models latent concept mastery across attempts to surface weak topics and recommend targeted revision exercises.

## Security, Multi-Tenant RLS & Billing

NexLab enforces defense-in-depth across session handling, application boundaries, payment processing, and PostgreSQL storage:

<p align="center">
  <img src="files/diagrams/security-rls-billing.png" alt="Multi-Tenant Security, RLS, and Billing Defense-in-Depth" width="100%" />
</p>

- **Cookie-Only Auth & Immediate Revocation**: HttpOnly cookie JWTs (no `localStorage` token fallbacks), direct per-request DB revocation checks (`force_logout_at`), two-step signed email-change verification (`/api/auth/verify-email-change`), and authenticated pre-existence checks on file-serving routes.
- **Impersonation Safeguards**: Blocks all mutating HTTP requests during impersonation (`403 IMPERSONATING`), rejects inactive/suspended targets, and enforces single active session per admin via `.with_for_update()` and a PostgreSQL partial unique index (`uq_impersonation_sessions_active_admin`).
- **Authoritative Billing & Webhooks**: Server-authoritative Razorpay order and Stripe Checkout creation (failing closed with `503`), ISO 4217 minor-unit conversion (`0`-, `2`-, and `3`-decimal currencies), atomic `WebhookEvent` deduplication, immutable `paid` invoices, and quota-checked plan downgrades.
- **PostgreSQL 17 FORCE RLS**: Dedicated non-superuser application role (`init-rls-role.sh`) with `FORCE ROW LEVEL SECURITY` across tenant tables and scoped `rls_bypass_context` for pre-auth login/password-reset transactions.

## Sandboxed Code Execution Engine

User code from live labs, exams, and the practice playground executes inside ephemeral Docker containers (`backend/app/exec_engine/` and `backend/app/execution/`):

- **Network-Isolated (`--net=none`)**: Blocks outbound network access and data exfiltration.
- **Resource & Quota Capped**: Hard memory ceiling (default `256MB`), CPU quota (`0.5 vCPU`), fail-closed institutional compute quota gate (`429`/`503`), and unprivileged non-root execution on a read-only root filesystem.
- **Timeout Reaper**: Terminates runaway loops and fork bombs within 2–5 seconds.

### Standardized Verdict Table

| Verdict | Name | Description |
|---|---|---|
| **AC** | Accepted | Code executed within time and memory limits; output matched all test cases. |
| **WA** | Wrong Answer | Execution completed cleanly, but output differed from the expected oracle. |
| **TLE** | Time Limit Exceeded | Execution exceeded the per-problem CPU time threshold (e.g., `2.0s`). |
| **MLE** | Memory Limit Exceeded | Memory consumption breached container memory quota (e.g., `256MB`). |
| **CE** | Compilation Error | Language compiler exited non-zero; compiler stderr returned to the user. |
| **RE** | Runtime Error | Process exited with an uncaught runtime exception or signal (e.g., `SIGSEGV`). |

## Tech Stack

| Domain | Technology | Version | Architectural Role |
|---|---|---|---|
| **Frontend Framework** | **Next.js** | 15.5.x | App Router, edge middleware, API rewrites, 114 statically verified routes |
| **UI Library** | **React** | 19.x | Reactive portal interfaces, custom hooks, live conductor UI |
| **Styling** | **CSS Modules** | Standard | Zero-runtime scoped styling with dark-mode glassmorphic design tokens |
| **Backend Framework** | **Flask** | 3.0.3 | Modular blueprint API, app factory, CLI & background job orchestration |
| **Database** | **PostgreSQL** | 17.x | Multi-tenant tables, UUID PKs, `FORCE ROW LEVEL SECURITY`, JSONB analytics |
| **ORM & Migrations** | **SQLAlchemy / Alembic** | 3.1 / 1.13 | Declarative models and linear Alembic migration chain (`f6a7b8c9d0e2`) |
| **Real-Time & Workers** | **Flask-SocketIO / Worker** | 5.3.6 | Bidirectional live lab & proctoring events, Redis/in-memory state store, async workers |
| **WebRTC Video** | **LiveKit Cloud** | Modern | Low-latency screen sharing and instructor viva conference rooms |
| **Sandboxed Runner** | **Docker** | Optional | Disposable, network-isolated execution containers per submission |
| **AI & ML** | **Groq / OpenRouter / Gemini / Scikit-Learn** | Modern | SSRF-pinned multi-provider LLM router, Random Forest focus model, TF-IDF plagiarism, BKT |

## Quickstart & Local Setup

### Prerequisites
- **Python**: `3.11` to `3.13`
- **Node.js**: `18.x` or `20.x` LTS (with `npm` 9+)
- **PostgreSQL**: `16` or `17` (listening on port `5432` or `5433`)
- **Docker** *(Optional)*: Required for isolated container code execution (`DOCKER_RUNNER_ENABLED=true`).

### Step 1: Clone the Repository
```bash
git clone https://github.com/mujju-212/NexLab.git
cd NexLab
```

### Step 2: Configure Environment Variables

Copy `backend/.env.example` to `backend/.env`:
```bash
# Linux / macOS
cp backend/.env.example backend/.env

# Windows (PowerShell)
Copy-Item backend/.env.example backend/.env
```

Verify core settings in `backend/.env`:
```env
FLASK_ENV=development
SECRET_KEY=nexlab-local-dev-secret-key-32bytes
JWT_SECRET_KEY=nexlab-jwt-secure-signing-secret
DATABASE_URL=postgresql://postgres:postgres@localhost:5432/virtuallab
GROQ_API_KEY=gsk_your_groq_key_here
DOCKER_RUNNER_ENABLED=false
```

Verify `frontend/.env.local`:
```env
NEXT_PUBLIC_API_URL=http://127.0.0.1:5000/api
NEXT_PUBLIC_SOCKET_URL=http://127.0.0.1:5000
```

### Step 3: Install Dependencies, Migrate & Seed

#### Linux / macOS
```bash
chmod +x setup.sh
./setup.sh --seed

cd backend
flask db upgrade
python3 bootstrap_superadmin.py superadmin@nexlab.io 'SuperAdmin@2026' "Platform Super Admin"
python3 database/seed_complete_demo.py
cd ..
```

#### Windows (PowerShell)
```powershell
cd backend
python -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
flask db upgrade
python bootstrap_superadmin.py superadmin@nexlab.io "SuperAdmin@2026" "Platform Super Admin"
python database/seed_complete_demo.py
cd ..

cd frontend
npm install
cd ..
```

### Step 4: Launch the Platform

- **Windows One-Click**: `.\start_all.ps1` (or double-click `start_all.bat`)
- **Linux / macOS**: `chmod +x up.sh && ./up.sh`
- **Manual Launch**:
  - Terminal 1 (Backend): `cd backend && python run.py`
  - Terminal 2 (Frontend): `cd frontend && npm run dev`
  - Optional Background Worker: `cd backend && python worker.py`

Open **http://localhost:3000** in your browser.

## Default Demo Credentials

The demo seeder (`backend/database/seed_complete_demo.py`) initializes a complete two-month academic semester (`SKIT` college tenant) with realistic attendance, submissions, proctoring telemetry, and analytics:

| Portal / Role | Email Address | Password | Context / Notes |
|---|---|---|---|
| **Platform Super Admin** | `admin@nexlab.io` | `Admin@123` | Global multi-tenant administration & approvals |
| **Institution Admin** | `admin@skit.edu.in` | `SkitAdmin@2026` | SKIT engineering college tenant administrator |
| **Lab Instructor** | `anitha.rao@skit.edu.in` | `Instructor@2026` | Senior Professor (DSA & Algorithms Lab) |
| **Student (Baseline)** | `rahul.sharma@skit.edu.in` | `Student@2026` | Enrolled in Semester 3 CSE Section A |
| **Cohort Students** | `priya.deshmukh@skit.edu.in` (or `SKIT2026002…016`) | `TempStud@2026` | Diverse student profiles across grades & attendance |
| **Free Platform User** | `dev.patel@gmail.com` | `Platform@2026` | Self-serve learner on the public practice tier |

## The 8 System Invariants

NexLab enforces 8 strict architectural invariants across its backend and AI layers:

1. **Rubric Sum Invariant**: Rubric weights sum to exactly `100`. Unassessed components are excluded from the denominator (never scored as `0`), and unassessed submissions remain `NULL`.
2. **Hint Penalty Invariant**: Socratic AI hints deduct `L1 = -3`, `L2 = -7`, and `L3 = -12` points, strictly capped at `-15` total points.
3. **One-at-a-Time Proctoring**: Instructors inspect live WebRTC student streams one at a time, preventing browser overload while maintaining high-detail supervision.
4. **Socratic AI Guarantee**: Student and practice AI tutors guide conceptually and never output direct copy-paste solutions.
5. **Honest AI Guarantee**: Agents never claim an action succeeded without a verified database observation returned by a tool.
6. **Strict Tenant Boundaries**: Every tenant-scoped query enforces `institution_id` isolation at both application and PostgreSQL `FORCE RLS` layers.
7. **Truthful Empty States**: UI views never synthesize mock placeholder metrics over empty institutional or cohort datasets.
8. **Fail-Closed Governance**: Unavailable AI token meters, compute quota checks, or payment gateway secrets fail closed (`429`/`503`) rather than allowing unmetered usage.

## Repository Structure

```text
NexLab/
├── backend/
│   ├── app/
│   │   ├── admin/                # Superadmin governance, impersonation, billing & webhooks
│   │   ├── ai/                   # Claw-Code harness, 65 tools, HITL approvals, SSRF-pinned providers, evals
│   │   ├── analytics/            # Institutional analytics engines, risk models, daily KPIs
│   │   ├── auth/                 # Cookie JWT auth, two-step email verification, immediate revocation
│   │   ├── exec_engine/          # Docker sandbox lifecycle, resource caps, canonical verdicts
│   │   ├── execution/            # Code runner routes with fail-closed compute quota gate
│   │   ├── institution/          # Academic hierarchy, rosters, billing, quotas & audit logs
│   │   ├── instructor/           # Experiment studio, live conductor, exams & grading hub
│   │   ├── ml/                   # Random Forest focus classifier, TF-IDF plagiarism, BKT
│   │   ├── models/               # SQLAlchemy declarative models (billing, AI, governance, exams)
│   │   ├── platform_rank/        # Blended rankings, Elo/rating, mastery unlocks & leaderboards
│   │   ├── platform_user/        # Individual learner upgrade & billing routes
│   │   ├── practice/             # 2,700+ problem bank, creator studio, quests & XP engine
│   │   ├── services/             # Email, PDF, certificates, grading, storage & background jobs
│   │   ├── sockets/              # Socket.IO live lab events & Redis/memory state store
│   │   ├── student/              # Student live lab runner, pre-lab quizzes & exam submission
│   │   ├── student_analytics/    # Academic, knowledge-map & platform dashboard builders
│   │   ├── db_rls.py             # PostgreSQL FORCE RLS session context & bypass helpers
│   │   └── rate_limit_storage.py # Rate-limiting storage backend
│   ├── database/                 # Schema DDL & idempotent demo seeders
│   ├── docker/                   # App/DB Compose files & non-superuser RLS role bootstrap
│   ├── migrations/versions/      # Linear Alembic migration history (head: f6a7b8c9d0e2)
│   ├── tests/                    # 350+ pytest security, RLS, billing, AI & E2E tests
│   ├── run.py                    # Flask + Socket.IO application entry point
│   └── worker.py                 # Standalone background worker process
├── frontend/
│   ├── app/                      # Next.js 15 App Router (/admin, /institution, /instructor, /student, /practice)
│   ├── components/               # Portal shells, IDE/editor, analytics charts, live conductor & practice UI
│   ├── services/                 # Typed API clients, auth interceptors & checkout service
│   ├── store/                    # Zustand auth & workspace state
│   ├── lib/                      # Offline exam queue, Socket.IO, URL safety & markdown utilities
│   ├── middleware.ts             # Next.js edge route protection & cookie checks
│   └── next.config.ts            # API & Socket.IO proxy rewrites
├── files/
│   ├── logo.png & hero.png       # NexLab brand assets
│   └── diagrams/                 # System, AI harness, ML proctoring & security architecture diagrams
├── user_manual/                  # Complete 6-section multi-role User Manual (Getting Started through Practice)
├── docs/user-manual/             # Legacy QA reports & acceptance test ledgers
├── docker-compose.prod.yml       # Production multi-container deployment stack
├── setup.sh / up.sh              # Linux/macOS bootstrap & launch scripts
├── start_all.ps1 / start_all.bat # Windows one-click dual-server launchers
└── walkthrough.py                # 34-step end-to-end API lifecycle walkthrough
```

## Testing & Verification

### Backend Automated Test Suite (350+ Tests)
```bash
cd backend
# Run full backend regression, RLS, billing, AI red-team, and Round 3 security suites
pytest --ignore=tests/test_playground_route.py -q

# Verify single linear Alembic migration head
flask db heads
```

### Frontend Type-Check & Production Build
```bash
cd frontend
npx tsc --noEmit
npm run build
```

### End-to-End Lifecycle Walkthrough
```bash
python walkthrough.py
```

## Documentation Index

- **Role-Based User Manual** ([`user_manual/README.md`](user_manual/README.md)):
  - [Getting Started, Auth & AI Copilot](user_manual/00_getting_started/01_onboarding_auth_and_account_security.md)
  - [Platform Super Admin Guide](user_manual/01_platform_admin/01_admin_dashboard_and_tenant_management.md)
  - [Institution Admin Guide](user_manual/02_institution_admin/01_institution_dashboard_and_academic_structure.md)
  - [Lab Instructor Guide](user_manual/03_instructor/01_instructor_dashboard_experiments_and_content.md)
  - [Enrolled Student Guide](user_manual/04_student/01_student_dashboard_subjects_and_prelab.md)
  - [Individual Practice Learner Guide](user_manual/05_individual_learner/01_practice_dashboard_courses_and_library.md)
- **QA & Acceptance Ledgers** ([`docs/user-manual/`](docs/user-manual/README.md)):
  - [Complete User Manual Archive](docs/user-manual/NexLab_Complete_User_Manual.md)
  - [Real-User Acceptance Test Cases](docs/user-manual/NexLab_Real_User_Test_Cases.md)
  - [5-Role Visual QA Report](docs/user-manual/NexLab_5Role_Visual_QA_Report.md)

## License

Developed for major project evaluation and institutional deployment. Distributed under the **MIT License**.

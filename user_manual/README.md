# NexLab Complete User Manual

Welcome to the official **NexLab User Manual** — an exhaustive, page-by-page, option-by-option, and step-by-step operational guide covering **all 137 routes** across every NexLab portal and user role.

Every chapter is audited directly against the current NexLab frontend and backend source code and documents every tab, KPI card, filter dropdown, form field, toggle, modal, button, click-by-click workflow, and troubleshooting fix.

---

## Quick Start by Role

| Role | Portal Entry | Pages Covered | Start Here |
| :--- | :--- | :---: | :--- |
| **All Users** | `/`, `/login`, `/register`, `/verify/[code]`, `/u/*` | 6 | [Onboarding, Authentication & Account Security](./00_getting_started/01_onboarding_auth_and_account_security.md) |
| **Platform Admin** | `/admin/dashboard` | 33 | [Admin Dashboard & Tenant Management](./01_platform_admin/01_admin_dashboard_and_tenant_management.md) |
| **Institution Admin** | `/institution/dashboard` | 18 | [Institution Dashboard & Academic Structure](./02_institution_admin/01_institution_dashboard_and_academic_structure.md) |
| **Instructor** | `/instructor/dashboard` | 34 | [Instructor Dashboard, Experiments & Content Studio](./03_instructor/01_instructor_dashboard_experiments_and_content.md) |
| **Student** | `/student/dashboard` | 29 | [Student Dashboard, Subjects & Pre-Lab Learning](./04_student/01_student_dashboard_subjects_and_prelab.md) |
| **Individual Learner** | `/practice/dashboard` | 17 | [Practice Dashboard, Courses & Library](./05_individual_learner/01_practice_dashboard_courses_and_library.md) |

---

## Complete Table of Contents (20 Chapters · 137 / 137 Pages)

### 00 — Getting Started (All Roles)
1. **[Chapter 01 — Onboarding, Authentication & Account Security](./00_getting_started/01_onboarding_auth_and_account_security.md)**  
   `/` landing page, `/login`, `/register` (Individual & Institution), TOTP 2FA, first-login PasswordGate, password reset, email verification, active session security, `/verify/[code]`, `/u/[slug]`, and `/u/playground/[slug]`.
2. **[Chapter 02 — AI Copilot & Interactive Tools Guide](./00_getting_started/02_ai_copilot_and_interactive_tools_guide.md)**  
   Role-aware AI Copilot / AI Coach, Socratic mode, tool-call approval cards, `CompilerPlayground`, step-through `CodeVisualizer`, HTML simulations, Monaco editor shortcuts, command palettes, and usage quotas.

### 01 — Platform Admin (`/admin/*` — 33 Pages)
3. **[Chapter 01 — Admin Dashboard & Tenant Management](./01_platform_admin/01_admin_dashboard_and_tenant_management.md)**  
   `/admin`, `/admin/dashboard`, `/admin/institutions`, `/admin/institutions/[id]`, `/admin/academic/*` (all 6 routes), `/admin/environments`, and `/admin/content` (courses, problems, study plans, daily challenges, quests).
4. **[Chapter 02 — Users, Access Approvals, Billing & Certificates](./01_platform_admin/02_admin_users_approvals_billing_and_certs.md)**  
   `/admin/users`, `/admin/users/[userId]` (including read-only 30-min impersonation), `/admin/users/{admins,instructors,students,import}`, `/admin/approvals`, `/admin/billing`, and `/admin/certificates`.
5. **[Chapter 03 — System Monitoring, AI Governance & Platform Security](./01_platform_admin/03_admin_monitoring_ai_governance_and_security.md)**  
   `/admin/monitoring`, `/admin/monitoring/ai-usage` (providers, models, quotas, kill-switches, logs), `/admin/monitoring/docker-resources`, `/admin/monitoring/server-health`, and `/admin/security`.
6. **[Chapter 04 — Platform Analytics, Reports, Announcements, Support Desk & Settings](./01_platform_admin/04_admin_analytics_reports_announcements_and_support.md)**  
   `/admin/analytics`, `/admin/reports`, `/admin/announcements`, `/admin/support`, `/admin/settings`, `/admin/profile`, and `/admin/assignments`.

### 02 — Institution Admin (`/institution/*` — 18 Pages)
7. **[Chapter 01 — Institution Dashboard & Academic Structure](./02_institution_admin/01_institution_dashboard_and_academic_structure.md)**  
   `/institution`, `/institution/dashboard`, and `/institution/academic` (Academic Years, Departments, Batches, Sections, Subjects, Faculty Assignments, Timetables, Rollover/Archive, and Bulk Imports).
8. **[Chapter 02 — Institution Users, Student 360° Profiles, Lab Sessions & Environments](./02_institution_admin/02_institution_users_students_and_sessions.md)**  
   `/institution/users`, `/institution/users/[id]`, `/institution/students/[id]`, `/institution/sessions` (all tabs, calendar/list/grid views, recurring session wizards, proctoring/admission controls, live oversight), and `/institution/environments`.
9. **[Chapter 03 — Institutional Analytics, AI Governance, Security & Audit Log](./02_institution_admin/03_institution_analytics_ai_usage_and_audit.md)**  
   `/institution/analytics`, `/institution/ai-usage` (quotas, overrides, Socratic/guardrail toggles, cost telemetry, exports), `/institution/security`, and `/institution/audit-log`.
10. **[Chapter 04 — Institution Billing, Announcements, Notifications, Help, Settings & Admin Profile](./02_institution_admin/04_institution_billing_announcements_and_settings.md)**  
    `/institution/billing` (`PlanChangeRequest` workflow), `/institution/announcements`, `/institution/notifications`, `/institution/help`, `/institution/settings`, and `/institution/profile`.

### 03 — Instructor (`/instructor/*` — 34 Pages)
11. **[Chapter 01 — Instructor Dashboard, Experiments & Content Studio](./03_instructor/01_instructor_dashboard_experiments_and_content.md)**  
    `/instructor`, `/instructor/dashboard`, `/instructor/experiments`, `/instructor/experiments/new`, `/instructor/experiments/[experimentId]/edit` (Content Studio 12 block types, Question Bank, coding tasks, AI Viva, SPARK checkpoints, rubrics), `/instructor/content/*` (all 5 routes), `/instructor/compiler`, and `/instructor/viva`.
12. **[Chapter 02 — Lab Sessions & Live Lab Conductor](./03_instructor/02_instructor_sessions_and_live_lab_conductor.md)**  
    `/instructor/sessions`, `/instructor/sessions/schedule`, `/instructor/sessions/[sessionId]/live` (5 modes, SPARK grid, Present/Video/Control tabs, `ConductorConference`, `StudentScreenViewer`, chat/DM/broadcast, moderation), `/instructor/sessions/[sessionId]/student/[studentId]`, `/instructor/live-lab`, and `/instructor/catch-up`.
13. **[Chapter 03 — Proctored Exams, Grading Hub & Student Feedback](./03_instructor/03_instructor_exams_and_grading_hub.md)**  
    `/instructor/exams`, `/instructor/exams/new`, `/instructor/exams/[examId]`, `/instructor/exams/[examId]/edit` (Questions, Settings, Live Monitor, Results), `/instructor/grading` (6 tabs, cascading filters, slide-over Inspector, `Draft AI Feedback`, locked-grade overrides, CSV import), `/instructor/grading/[submissionId]`, `/instructor/feedback`, and `/instructor/feedback/[sessionId]`.
14. **[Chapter 04 — Instructor Analytics, Class Management & Reports](./03_instructor/04_instructor_analytics_class_management_and_reports.md)**  
    `/instructor/analytics` (all 9 tabs), `/instructor/management` (all 8 tabs: attendance, interventions, deadline relief), `/instructor/classes`, `/instructor/students`, `/instructor/reports` (9 report types, batch `PDF`/`XLSX`/`CSV`, dossier, attendance override), `/instructor/announcements`, `/instructor/settings`, and `/instructor/profile`.

### 04 — Student (`/student/*` — 29 Pages)
15. **[Chapter 01 — Dashboard, Subjects & Pre-Lab Learning](./04_student/01_student_dashboard_subjects_and_prelab.md)**  
    `/student`, `/student/dashboard`, `/student/subjects`, `/student/subjects/[subjectId]`, `/student/courses/*` (all 3 routes), `/student/pre-lab`, and `/student/pre-lab/[experimentId]` (all 12 module types, Lab Guide, Notes, timed quizzes, AI Viva, feedback).
16. **[Chapter 02 — Live Lab Sessions, IDE, Code Visualizer & Submissions](./04_student/02_student_live_lab_ide_and_submissions.md)**  
    `/student/live-lab`, `/student/live-lab/[sessionId]` (5-step join flow, screen-share gate, Live Lab IDE, 12 module types, `CodeVisualizer`, Socratic hints, live quizzes/checkpoints/chat, audio/video, `SessionFeedbackModal`), `/student/compiler`, and `/student/submissions`.
17. **[Chapter 03 — Student Exams, Proctoring & Results](./04_student/03_student_exams_proctoring_and_results.md)**  
    `/student/exams`, `/student/exams/[examId]`, `/student/exams/[examId]/take` (fullscreen/proctoring rules, server timer & grace window, MCQ/coding workspace, `localStorage` offline queue & reconnect sync, auto-submit), and `/student/exams/[examId]/result`.
18. **[Chapter 04 — Performance Analytics, Rankings, Certificates, Announcements, More Menu & Profile](./04_student/04_student_analytics_rankings_certificates_and_profile.md)**  
    `/student/analytics` (all 4 tabs), `/student/rankings`, `/student/certificates`, `/student/announcements`, `/student/more`, `/student/profile`, and `/student/practice/*` (all 6 student-track practice routes).

### 05 — Individual Learner (`/practice/*` — 17 Pages)
19. **[Chapter 01 — Practice Dashboard, Courses & Library](./05_individual_learner/01_practice_dashboard_courses_and_library.md)**  
    `/practice`, `/practice/dashboard`, `/practice/[courseId]`, `/practice/[courseId]/[exerciseId]`, `/practice/library`, `/practice/library/[slug]`, `/practice/library/daily` (`/practice/daily`), `/practice/library/quest` (`/practice/quest`), and `/practice/library/study-plans/*`.
20. **[Chapter 02 — Code Playground, Personal Course Creator, Progress Ladder & Support](./05_individual_learner/02_practice_playground_creator_progress_and_support.md)**  
    `/practice/playground`, `/practice/create` (4 lesson types, live preview, versioned publishing), `/practice/progress` (all 5 Worldwide Coding Ladder tabs), `/practice/profile` (all 6 tabs + `/u/[slug]` showcase + plan tiers), and `/practice/support`.

---

## Verified Documentation Stats

- **Route Coverage**: **137 / 137** Next.js pages (`100%`, `0` missing)
- **Total Files**: `21` Markdown files (`20` role chapters + this master hub)
- **Total Volume**: `10,263` lines · `130,259` words across the 20 chapters
- **Structured Detail**: `624` UI/option reference tables · `1,363` click-by-click numbered steps
- **Git Status**: Trackable in version control (`user_manual/` is intentionally **not** in `.gitignore`).

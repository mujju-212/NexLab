#!/usr/bin/env python3
"""Additive, Idempotent Demo Seed for HKBK College of Engineering (HKBK).

Reuses the exact real schema & 6-month seeding phases from `seed_master_demo.py`
WITHOUT resetting or disturbing any existing institutions (NDU, BIT, SCA, or
platform learners). Also seeds rich platform-level practice/course/XP/badge/
certificate/playground data for all 36 HKBK students.

Usage (from backend/):
    python database/seed_hkbk_demo.py
"""
from __future__ import annotations

import json
import sys
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

_THIS_FILE = Path(__file__).resolve()
for _cand in (_THIS_FILE.parent, _THIS_FILE.parent.parent, Path.cwd()):
    if (_cand / "app").is_dir() and str(_cand) not in sys.path:
        sys.path.insert(0, str(_cand))
        break

from database import seed_master_demo as smd
from app import create_app
from app.extensions import db
from app.models.academic import (
    AcademicYear,
    Batch,
    Department,
    Section,
    SectionStudent,
    SectionSubject,
)
from app.models.ai_usage import AIPolicy
from app.models.billing import Invoice, PaymentMethod, PlanChangeRequest
from app.models.certificates import BadgeDefinition, CertificateTemplate, IssuedCertificate
from app.models.institution import Institution
from app.models.platform_content import PlatformCourse, PlatformExercise, PlatformProgress
from app.models.practice import (
    XP_TABLE,
    Problem,
    PracticeSubmission,
    StudentBadge,
    StudentXP,
    StudyPlan,
    StudyPlanProgress,
    StudyPlanSection,
)
from app.models.practice_extras import PlaygroundSession
from app.models.subject import EnvironmentProfile, Subject
from app.models.user import User


HKBK_CODE = "HKBK"
HKBK_NAME = "HKBK College of Engineering"
HKBK_ONBOARDED = datetime(2026, 6, 28, 9, 0, 0)

HKBK_FIRST_NAMES = [
    "Mohammed", "Ayesha", "Aarav", "Ananya", "Syed", "Priya", "Rohan", "Nisha",
    "Farhan", "Kavya", "Aditya", "Zainab", "Karthik", "Sneha", "Imran", "Divya",
    "Rahul", "Fatima", "Nikhil", "Riya", "Salman", "Meera", "Pranav", "Sana",
    "Arjun", "Hina", "Siddharth", "Pooja", "Tariq", "Neha", "Vikram", "Aditi",
    "Danish", "Shreya", "Varun", "Maryam",
]
HKBK_LAST_NAMES = [
    "Khan", "Ahmed", "Sharma", "Nair", "Siddiqui", "Reddy", "Kulkarni", "Hegde",
    "Ali", "Shetty", "Patel", "Begum", "Rao", "Iyer", "Sheikh", "Menon",
    "Bhat", "Joshi", "Mirza", "Desai", "Kamath", "Gowda", "Ansari", "Murthy",
    "Verma", "Qureshi", "Gupta", "Pai", "Syed", "Chauhan", "Kapoor", "Das",
    "Hasan", "Banerjee", "Singh", "Kaur",
]


def _hkbk_uuid(*parts: Any) -> str:
    return smd.det_uuid("hkbk-ext", *parts)


def _seed_hkbk_core() -> dict[str, Any]:
    """Seed HKBK institution, academics, users (admin, 8 faculty, 36 students), and billing."""
    rng = smd.det_rng("hkbk_core_v1")

    superadmin = User.query.filter(User.role.in_(["platform_admin", "admin"])).first()
    if not superadmin:
        raise RuntimeError("No platform_admin account found; run seed_master_demo.py first.")

    cert_tpl = (
        CertificateTemplate.query.filter_by(is_default=True).first()
        or CertificateTemplate.query.first()
    )

    env_profiles = {
        ep.name: ep for ep in EnvironmentProfile.query.all()
    }
    for required_env in ("nexlab-python-311", "nexlab-cpp-gcc13", "nexlab-java-21"):
        if required_env not in env_profiles:
            raise RuntimeError(f"Required EnvironmentProfile '{required_env}' not found in DB.")

    ctx: dict[str, Any] = {
        "superadmin": superadmin,
        "institutions": [],
        "inst_by_code": {},
        "inst_admins": {},
        "instructors": {},
        "students": {},
        "all_students": [],
        "departments": {},
        "academic_years": {},
        "batches": {},
        "sections": {},
        "section_students": {},
        "subjects": {},
        "section_subjects": {},
        "individuals": [],
        "env_profiles": env_profiles,
        "cert_template": cert_tpl,
    }

    inst, _ = smd.get_or_create(
        Institution,
        {"code": HKBK_CODE},
        {
            "id": _hkbk_uuid("inst", HKBK_CODE),
            "name": HKBK_NAME,
            "institution_type": "Engineering College",
            "email_domain": "hkbk.nexlab.demo",
            "address": "No. 22/1, Opposite Manyata Tech Park, Nagawara, Bengaluru, Karnataka 560045",
            "contact_email": "info@hkbk.edu.in",
            "phone": "+91-80-2544-1722",
            "website": "https://www.hkbk.edu.in",
            "plan": "enterprise",
            "billing_cycle": "yearly",
            "subscription_status": "active",
            "onboarding_status": "active",
            "is_active": True,
            "auto_renewal": True,
            "billing_email": "finance@hkbk.edu.in",
            "billing_contact_person": "Dr. Syed Mustafa",
            "has_users": True,
            "has_experiments": True,
            "has_environment": True,
            "onboarded_at": HKBK_ONBOARDED,
            "onboarding_completed_at": HKBK_ONBOARDED + timedelta(hours=2),
            "current_period_start": datetime(2026, 6, 28, 0, 0, 0),
            "current_period_end": datetime(2027, 6, 28, 0, 0, 0),
            "next_billing_date": "28 Jun 2027",
            "custom_limits_json": json.dumps({"max_students": 2500, "ai_tokens_monthly": 3000000}),
            "created_at": HKBK_ONBOARDED,
        },
    )
    smd.safe_flush()
    ctx["institutions"].append(inst)
    ctx["inst_by_code"][HKBK_CODE] = inst

    # Academic years (historical + active)
    smd.get_or_create(
        AcademicYear,
        {"institution_id": inst.id, "year_label": "2025-2026"},
        {"id": _hkbk_uuid("ay", "2025-2026"), "is_active": False},
    )
    ay_active, _ = smd.get_or_create(
        AcademicYear,
        {"institution_id": inst.id, "year_label": "2026-2027"},
        {"id": _hkbk_uuid("ay", "2026-2027"), "is_active": True},
    )
    ctx["academic_years"][inst.id] = ay_active

    # 4 Departments
    dept_specs = [
        ("CSE", "Computer Science & Engineering"),
        ("ISE", "Information Science & Engineering"),
        ("AIML", "Artificial Intelligence & ML"),
        ("ECE", "Electronics & Communication Engineering"),
    ]
    dept_map: dict[str, Department] = {}
    ctx["departments"][inst.id] = []
    for dcode, dname in dept_specs:
        dept, _ = smd.get_or_create(
            Department,
            {"institution_id": inst.id, "code": dcode},
            {"id": _hkbk_uuid("dept", dcode), "name": dname, "is_active": True},
        )
        dept_map[dcode] = dept
        ctx["departments"][inst.id].append(dept)
    smd.safe_flush()

    # Institution Admin
    inst_admin, _ = smd.get_or_create(
        User,
        {"email": "admin@hkbk.nexlab.demo"},
        {
            "id": _hkbk_uuid("user", "admin@hkbk.nexlab.demo"),
            "password_hash": smd.hash_password(smd.DEMO_PASSWORD),
            "full_name": "Dr. Syed Mustafa",
            "role": "institution_admin",
            "institution_id": inst.id,
            "is_active": True,
            "status": "active",
            "must_change_password": False,
            "two_factor_enabled": False,
            "location": "Bengaluru, IN",
            "bio": "Principal & Institution Administrator, HKBK College of Engineering",
            "created_at": HKBK_ONBOARDED,
        },
    )
    ctx["inst_admins"][inst.id] = inst_admin

    # 8 Instructors (2 per department)
    instr_specs = [
        ("prof.fatima@hkbk.nexlab.demo", "Dr. Fatima Khan", "CSE", "HKBK-FAC-001"),
        ("prof.arun@hkbk.nexlab.demo", "Prof. Arun Kumar", "CSE", "HKBK-FAC-002"),
        ("prof.zoya@hkbk.nexlab.demo", "Dr. Zoya Ahmed", "ISE", "HKBK-FAC-003"),
        ("prof.rakesh@hkbk.nexlab.demo", "Prof. Rakesh Murthy", "ISE", "HKBK-FAC-004"),
        ("prof.imran@hkbk.nexlab.demo", "Dr. Imran Siddiqui", "AIML", "HKBK-FAC-005"),
        ("prof.kavitha@hkbk.nexlab.demo", "Prof. Kavitha Rao", "AIML", "HKBK-FAC-006"),
        ("prof.farhan@hkbk.nexlab.demo", "Dr. Farhan Ali", "ECE", "HKBK-FAC-007"),
        ("prof.pallavi@hkbk.nexlab.demo", "Prof. Pallavi Joshi", "ECE", "HKBK-FAC-008"),
    ]
    inst_instructors: list[User] = []
    dept_instructors: dict[str, list[User]] = {dc: [] for dc in dept_map}
    for i_email, i_name, dcode, staff_id in instr_specs:
        instr, _ = smd.get_or_create(
            User,
            {"email": i_email},
            {
                "id": _hkbk_uuid("user", i_email),
                "password_hash": smd.hash_password(smd.DEMO_PASSWORD),
                "full_name": i_name,
                "role": "instructor",
                "institution_id": inst.id,
                "department_id": dept_map[dcode].id,
                "staff_id": staff_id,
                "is_active": True,
                "status": "active",
                "must_change_password": False,
                "two_factor_enabled": False,
                "location": "Bengaluru, IN",
                "created_at": HKBK_ONBOARDED + timedelta(days=1),
            },
        )
        inst_instructors.append(instr)
        dept_instructors[dcode].append(instr)
    ctx["instructors"][inst.id] = inst_instructors
    smd.safe_flush()

    # 4 Batches + 8 Sections (A & B per dept)
    inst_batches: list[Batch] = []
    inst_sections: list[Section] = []
    dept_sections: dict[str, list[Section]] = {}
    for dcode, dept in dept_map.items():
        bname = "HKBK ISE 2023 Batch" if dcode == "ISE" else f"HKBK {dcode} 2026 Cohort"
        batch, _ = smd.get_or_create(
            Batch,
            {"institution_id": inst.id, "name": bname},
            {
                "id": _hkbk_uuid("batch", dcode),
                "year_id": ay_active.id,
                "department_id": dept.id,
            },
        )
        inst_batches.append(batch)
        smd.safe_flush()
        dept_sections[dcode] = []
        for sec_idx, sec_name in enumerate(["A", "B"]):
            ct = dept_instructors[dcode][sec_idx % len(dept_instructors[dcode])]
            sec, _ = smd.get_or_create(
                Section,
                {"institution_id": inst.id, "batch_id": batch.id, "name": sec_name},
                {
                    "id": _hkbk_uuid("section", dcode, sec_name),
                    "class_teacher_id": ct.id,
                    "max_students": 60,
                    "is_active": True,
                },
            )
            inst_sections.append(sec)
            dept_sections[dcode].append(sec)
            ctx["section_students"][sec.id] = []
    ctx["batches"][inst.id] = inst_batches
    ctx["sections"][inst.id] = inst_sections
    smd.safe_flush()

    # 36 Students — all in ISE 2023 Batch (18 in Section A, 18 in Section B, USNs 1HK23IS001..036)
    ise_dept = dept_map["ISE"]
    inst_students: list[User] = []
    for s_idx in range(1, 37):
        sec = dept_sections["ISE"][0 if s_idx <= 18 else 1]
        s_email = f"student{s_idx:02d}@hkbk.nexlab.demo"
        s_name = f"{HKBK_FIRST_NAMES[(s_idx - 1) % len(HKBK_FIRST_NAMES)]} {HKBK_LAST_NAMES[(s_idx - 1) % len(HKBK_LAST_NAMES)]}"
        roll = f"1HK23IS{s_idx:03d}"
        student, _ = smd.get_or_create(
            User,
            {"email": s_email},
            {
                "id": _hkbk_uuid("user", s_email),
                "password_hash": smd.hash_password(smd.DEMO_PASSWORD),
                "full_name": s_name,
                "role": "student",
                "institution_id": inst.id,
                "department_id": ise_dept.id,
                "roll_number": roll,
                "year_of_study": 3,
                "semester": 6,
                "is_active": True,
                "status": "active",
                "must_change_password": False,
                "two_factor_enabled": False,
                "location": "Bengaluru, IN",
                "created_at": HKBK_ONBOARDED + timedelta(days=rng.randint(1, 5)),
            },
        )
        inst_students.append(student)
        ctx["all_students"].append(student)
        ctx["section_students"][sec.id].append(student)
        smd.get_or_create(SectionStudent, {"section_id": sec.id, "student_id": student.id})
    ctx["students"][inst.id] = inst_students
    smd.safe_flush()

    # 6 Subjects across all 4 departments + SectionSubject mappings
    subject_specs = [
        ("HKBK-CS301", "Data Structures & Algorithms Lab", "CSE", "Lab", "nexlab-python-311", "#6d28d9"),
        ("HKBK-CS304", "Operating Systems & Systems C Lab", "CSE", "Lab", "nexlab-cpp-gcc13", "#2563eb"),
        ("HKBK-IS302", "Database & Java Backend Lab", "ISE", "Lab", "nexlab-java-21", "#059669"),
        ("HKBK-AI301", "Machine Learning & Neural Labs", "AIML", "Lab", "nexlab-python-311", "#db2777"),
        ("HKBK-AI304", "Applied Python & Data Science Lab", "AIML", "Practical", "nexlab-python-311", "#7c3aed"),
        ("HKBK-EC302", "Embedded Systems & Signals Lab", "ECE", "Practical", "nexlab-cpp-gcc13", "#d97706"),
    ]
    inst_subjects: list[Subject] = []
    inst_section_subjects: list[SectionSubject] = []
    for sub_idx, (scode, sname, dcode, stype, env_key, color) in enumerate(subject_specs):
        subj, _ = smd.get_or_create(
            Subject,
            {"institution_id": inst.id, "code": scode},
            {
                "id": _hkbk_uuid("subject", scode),
                "name": sname,
                "department_id": dept_map[dcode].id,
                "env_profile_id": env_profiles[env_key].id,
                "subject_type": stype,
                "color": color,
                "total_marks": 100,
                "is_active": True,
            },
        )
        inst_subjects.append(subj)
        smd.safe_flush()
        for sec_idx, sec in enumerate(dept_sections[dcode]):
            instr = dept_instructors[dcode][(sub_idx + sec_idx) % len(dept_instructors[dcode])]
            ss, _ = smd.get_or_create(
                SectionSubject,
                {"section_id": sec.id, "subject_id": subj.id},
                {
                    "id": _hkbk_uuid("sec_subj", scode, sec.name),
                    "institution_id": inst.id,
                    "instructor_id": instr.id,
                },
            )
            inst_section_subjects.append(ss)
    existing_indivs = User.query.filter_by(role="platform_user").limit(10).all()
    if existing_indivs:
        ctx["individuals"] = [
            {
                "user": u,
                "cohort": "steady",
                "plan_key": "basic",
                "index": i,
                "created_at": u.created_at or HKBK_ONBOARDED,
            }
            for i, u in enumerate(existing_indivs)
        ]

    ctx["subjects"][inst.id] = inst_subjects
    ctx["section_subjects"][inst.id] = inst_section_subjects
    smd.safe_flush()

    # Billing: PaymentMethod, Enterprise Annual Invoice (INR), Approved PlanChangeRequest
    smd.get_or_create(
        PaymentMethod,
        {"id": _hkbk_uuid("pm", "default")},
        {
            "institution_id": inst.id,
            "card_brand": "VISA",
            "last4": "6412",
            "exp_month": 9,
            "exp_year": 2029,
            "is_default": True,
            "created_at": HKBK_ONBOARDED,
        },
    )
    inv_num = "INV-HKBK-202606-001"
    smd.get_or_create(
        Invoice,
        {"invoice_number": inv_num},
        {
            "id": _hkbk_uuid("inv", inv_num),
            "billing_scope": "institution",
            "institution_id": inst.id,
            "issued_by_user_id": superadmin.id,
            "amount": 120000.00,
            "currency": "INR",
            "billing_cycle": "yearly",
            "status": "paid",
            "payment_provider": "razorpay",
            "items_json": json.dumps([
                {"description": "HKBK College of Engineering — Enterprise Annual License (INR)", "amount": 120000.00}
            ]),
            "billing_date": HKBK_ONBOARDED,
            "paid_at": HKBK_ONBOARDED + timedelta(days=1),
            "due_date": HKBK_ONBOARDED + timedelta(days=15),
        },
    )
    smd.get_or_create(
        PlanChangeRequest,
        {"id": _hkbk_uuid("pcr", "upgrade")},
        {
            "institution_id": inst.id,
            "current_plan": "pro",
            "requested_plan": "enterprise",
            "billing_cycle": "yearly",
            "status": "approved",
            "requested_by": inst_admin.id,
            "reviewed_by": superadmin.id,
            "created_at": HKBK_ONBOARDED + timedelta(days=2),
        },
    )
    smd.safe_flush()
    return ctx


def _seed_hkbk_student_platform_data(ctx: dict[str, Any]) -> dict[str, int]:
    """Seed realistic platform-level practice, course, XP, badge, certificate & playground data for HKBK students."""
    rng = smd.det_rng("hkbk_platform_students_v1")
    inst = ctx["inst_by_code"][HKBK_CODE]
    students = ctx["students"][inst.id]
    cert_tpl = ctx["cert_template"]
    superadmin = ctx["superadmin"]

    problems = Problem.query.order_by(Problem.id.asc()).limit(160).all()
    easy_probs = [p for p in problems if p.difficulty == "Easy"] or problems
    med_probs = [p for p in problems if p.difficulty == "Medium"] or problems
    hard_probs = [p for p in problems if p.difficulty == "Hard"] or problems

    courses = PlatformCourse.query.filter_by(is_published=True).all()
    ex_by_course = {
        c.id: PlatformExercise.query.filter_by(course_id=c.id).order_by(PlatformExercise.order_index.asc()).all()
        for c in courses
    }

    study_plans = StudyPlan.query.all()
    plan_slugs_map = {}
    for pl in study_plans:
        secs = StudyPlanSection.query.filter_by(plan_id=pl.id).all()
        slugs: list[str] = []
        for s in secs:
            slugs.extend(s.problem_ids or [])
        plan_slugs_map[pl.id] = slugs

    badges = BadgeDefinition.query.all()
    fail_verdicts = ["WrongAnswer", "WrongAnswer", "TLE", "RE", "CE"]
    languages = ["python", "cpp", "java", "js"]

    counts = {
        "practice_subs": 0,
        "platform_progress": 0,
        "study_plan_prog": 0,
        "playgrounds": 0,
        "badges": 0,
        "certs": 0,
    }
    cert_seq = 5001

    if not problems:
        print("  [WARN] No Problem rows found; skipping practice submissions for HKBK students.")
        return counts

    for idx, student in enumerate(students):
        # Mix of strong, steady, and developing learners across the cohort
        if idx < 9:
            n_subs, acc_rate, streak_cur, streak_max = rng.randint(45, 70), 0.65, rng.randint(8, 24), rng.randint(15, 38)
            n_courses, n_pg = 3, 3
        elif idx < 24:
            n_subs, acc_rate, streak_cur, streak_max = rng.randint(20, 40), 0.52, rng.randint(2, 9), rng.randint(7, 18)
            n_courses, n_pg = 2, 2
        else:
            n_subs, acc_rate, streak_cur, streak_max = rng.randint(6, 16), 0.40, rng.randint(0, 3), rng.randint(3, 8)
            n_courses, n_pg = 1, 1

        start_dt = student.created_at or HKBK_ONBOARDED
        end_dt = smd.ANCHOR_NOW - timedelta(hours=rng.randint(2, 72))
        solved_slugs: set[str] = set()
        solved_easy = 0
        solved_med = 0
        solved_hard = 0
        total_xp = 0
        last_active_date: date | None = None

        for s_i in range(n_subs):
            r = rng.random()
            pool = easy_probs if r < 0.48 else (med_probs if r < 0.88 else hard_probs)
            prob = rng.choice(pool)
            is_acc = rng.random() < acc_rate
            status = "Accepted" if is_acc else rng.choice(fail_verdicts)
            sub_dt = smd.dt_between(rng, start_dt, end_dt)
            xp_gain = 0
            if is_acc and prob.slug not in solved_slugs:
                solved_slugs.add(prob.slug)
                xp_gain = XP_TABLE.get(prob.difficulty, 10)
                total_xp += xp_gain
                if prob.difficulty == "Easy":
                    solved_easy += 1
                elif prob.difficulty == "Medium":
                    solved_med += 1
                else:
                    solved_hard += 1
            if last_active_date is None or sub_dt.date() > last_active_date:
                last_active_date = sub_dt.date()

            _, created = smd.get_or_create(
                PracticeSubmission,
                {"id": _hkbk_uuid("psub", student.id, s_i)},
                {
                    "student_id": student.id,
                    "problem_id": prob.id,
                    "language": "python" if rng.random() < 0.65 else rng.choice(languages),
                    "code": f"# {student.full_name} ({student.roll_number}) — {prob.slug}\ndef solve(*args):\n    pass\n",
                    "status": status,
                    "passed": 10 if is_acc else rng.randint(1, 7),
                    "total": 10,
                    "time_ms": rng.randint(16, 210) if is_acc else rng.randint(110, 1850),
                    "memory_kb": rng.randint(14000, 46000),
                    "xp_earned": xp_gain,
                    "is_run": False,
                    "submitted_at": sub_dt,
                },
            )
            if created:
                counts["practice_subs"] += 1

        # Platform Course progress + certificates for top learners
        chosen_courses = rng.sample(courses, k=min(n_courses, len(courses))) if courses else []
        for c_pos, course in enumerate(chosen_courses):
            c_exs = ex_by_course.get(course.id, [])
            if not c_exs:
                continue
            full_complete = (idx < 9 and c_pos == 0)
            take = len(c_exs) if full_complete else max(1, int(len(c_exs) * rng.uniform(0.3, 0.8)))
            for e_pos, ex in enumerate(c_exs[:take]):
                is_solved = full_complete or e_pos < take - 1
                p_dt = smd.dt_between(rng, start_dt, end_dt)
                _, created = smd.get_or_create(
                    PlatformProgress,
                    {"user_id": student.id, "exercise_id": ex.id},
                    {
                        "id": _hkbk_uuid("pprog", student.id, ex.id),
                        "course_id": course.id,
                        "status": "solved" if is_solved else "attempted",
                        "solved_at": p_dt if is_solved else None,
                        "created_at": p_dt,
                        "updated_at": p_dt,
                    },
                )
                if created:
                    counts["platform_progress"] += 1
                if is_solved:
                    total_xp += ex.xp_reward or 20

            if full_complete and cert_tpl is not None:
                c_code = f"HKBK-2026-{cert_seq:04d}"
                cert_seq += 1
                _, created = smd.get_or_create(
                    IssuedCertificate,
                    {"certificate_code": c_code},
                    {
                        "id": _hkbk_uuid("cert", c_code),
                        "user_id": student.id,
                        "institution_id": inst.id,
                        "template_id": cert_tpl.id,
                        "issued_by_user_id": superadmin.id,
                        "course_title": course.title,
                        "track_type": "course",
                        "status": "active",
                        "recipient_name": student.full_name,
                        "issued_at": end_dt - timedelta(days=rng.randint(2, 20)),
                        "metadata_json": json.dumps({"course_slug": course.slug, "institution": HKBK_CODE}),
                    },
                )
                if created:
                    counts["certs"] += 1

        # Study Plan enrollments
        if study_plans:
            for pl in study_plans[: (2 if idx < 15 else 1)]:
                pl_slugs = plan_slugs_map.get(pl.id, [])
                overlap = [s for s in pl_slugs if s in solved_slugs] or pl_slugs[: max(1, min(3, len(pl_slugs)))]
                completed = bool(pl_slugs) and len(overlap) >= len(pl_slugs)
                _, created = smd.get_or_create(
                    StudyPlanProgress,
                    {"student_id": student.id, "plan_id": pl.id},
                    {
                        "id": _hkbk_uuid("sp_prog", student.id, pl.id),
                        "solved_slugs": overlap,
                        "completed_at": end_dt - timedelta(days=rng.randint(2, 14)) if completed else None,
                        "badge_awarded": completed,
                    },
                )
                if created:
                    counts["study_plan_prog"] += 1

        # Saved Playground Sessions
        for pg_i in range(n_pg):
            lang = ["python", "cpp", "java"][pg_i % 3]
            sample_code = (
                "print('HKBK NexLab Playground — DSA practice')\n"
                if lang == "python"
                else (
                    "#include <iostream>\nint main() { std::cout << \"HKBK Lab\"; return 0; }\n"
                    if lang == "cpp"
                    else "public class Main { public static void main(String[] a) { System.out.println(\"HKBK Lab\"); } }\n"
                )
            )
            _, created = smd.get_or_create(
                PlaygroundSession,
                {"id": _hkbk_uuid("pg", student.id, pg_i)},
                {
                    "user_id": student.id,
                    "title": f"{HKBK_CODE} Scratchpad #{pg_i + 1} ({lang.upper()})",
                    "language": lang,
                    "code": sample_code,
                    "stdin_data": "",
                    "created_at": smd.dt_between(rng, start_dt, end_dt),
                    "updated_at": end_dt,
                },
            )
            if created:
                counts["playgrounds"] += 1

        # StudentXP record
        lvl_num, lvl_name = smd._level_for_xp(total_xp)
        smd.get_or_create(
            StudentXP,
            {"student_id": student.id},
            {
                "id": _hkbk_uuid("sxp", student.id),
                "total_xp": total_xp,
                "level": lvl_num,
                "level_name": lvl_name,
                "streak_days": streak_cur,
                "streak_last_date": last_active_date or smd.ANCHOR_DATE,
                "problems_solved": len(solved_slugs),
                "easy_solved": solved_easy,
                "medium_solved": solved_med,
                "hard_solved": solved_hard,
            },
            update_existing=True,
        )

        # Student Badges based on actual solves/streak
        if badges:
            earned_candidates = []
            for b in badges:
                slug = (getattr(b, "slug", "") or "").lower()
                if "first" in slug and len(solved_slugs) >= 1:
                    earned_candidates.append(b)
                elif "streak_7" in slug and max(streak_cur, streak_max) >= 7:
                    earned_candidates.append(b)
                elif "easy_10" in slug and solved_easy >= 10:
                    earned_candidates.append(b)
                elif "medium_10" in slug and solved_med >= 10:
                    earned_candidates.append(b)
            for b in earned_candidates:
                b_key = (b.slug or b.name or "")[:30]
                if not b_key:
                    continue
                _, created = smd.get_or_create(
                    StudentBadge,
                    {"student_id": student.id, "badge_id": b_key},
                    {"id": _hkbk_uuid("sbadge", student.id, b_key), "earned_at": end_dt},
                )
                if created:
                    counts["badges"] += 1

    smd.safe_flush()
    return counts


def main() -> None:
    app = create_app()
    with app.app_context():
        print("=== Seeding HKBK College of Engineering (Additive, Idempotent) ===")
        ctx = _seed_hkbk_core()
        inst = ctx["inst_by_code"][HKBK_CODE]
        print(f"Core ready: {inst.name} ({inst.id})")
        print(f"  Departments: {len(ctx['departments'][inst.id])} | Sections: {len(ctx['sections'][inst.id])} | Subjects: {len(ctx['subjects'][inst.id])}")
        print(f"  Admin: 1 | Instructors: {len(ctx['instructors'][inst.id])} | Students: {len(ctx['students'][inst.id])}")

        print("Running Phase 3 (experiments, sessions, attendance, submissions, grades, exams, ML signals)...")
        smd.seed_phase3(ctx, fast=False)

        print("Running Phase 4 (analytics snapshots, AI policies/logs, announcements, support, audit logs)...")
        smd.seed_phase4(ctx, fast=False)

        # Ensure generous fresh daily AI quota for live demos on HKBK
        pol = AIPolicy.query.filter_by(institution_id=inst.id).first()
        if pol:
            pol.daily_token_quota = 200_000
            pol.monthly_token_quota = 3_000_000
            pol.per_student_daily_quota = 25_000
            pol.monthly_budget_usd = 200.0
            pol.ai_enabled_global = True
            pol.ai_enabled_students = True
            pol.ai_enabled_instructors = True

        print("Seeding platform-level student practice, courses, study plans, XP, badges, certificates & playgrounds...")
        p_counts = _seed_hkbk_student_platform_data(ctx)

        db.session.commit()
        print("\n=== HKBK SEED COMPLETE ===")
        print(f"  Institution ID : {inst.id}")
        print(f"  Admin Login    : admin@hkbk.nexlab.demo / {smd.DEMO_PASSWORD}")
        print(f"  Faculty Sample : prof.fatima@hkbk.nexlab.demo / {smd.DEMO_PASSWORD}")
        print(f"  Student Sample : student01@hkbk.nexlab.demo / {smd.DEMO_PASSWORD}")
        print(f"  Experiments    : {len(ctx.get('experiments', {}).get(inst.id, []))}")
        print(f"  Lab Sessions   : {len(ctx.get('lab_sessions', {}).get(inst.id, []))}")
        print(f"  Exams          : {len(ctx.get('exams', {}).get(inst.id, []))}")
        print(f"  Platform Data  : {p_counts}")


if __name__ == "__main__":
    main()

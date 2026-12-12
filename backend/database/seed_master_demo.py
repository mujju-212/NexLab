#!/usr/bin/env python3
"""NexLab Master 6-Month Demo Seed (Single Standalone File).

Drop this file into NexLab/backend/database/seed_master_demo.py (or run from NexLab/backend/):
    python3 database/seed_master_demo.py --reset --verify
    python3 database/seed_master_demo.py --verify
    python3 database/seed_master_demo.py --reset --fast --verify
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

# Ensure backend root is on sys.path whether run from backend/ or backend/database/
_THIS_FILE = Path(__file__).resolve()
for _cand in (_THIS_FILE.parent, _THIS_FILE.parent.parent, Path.cwd()):
    if (_cand / "app").is_dir() and str(_cand) not in sys.path:
        sys.path.insert(0, str(_cand))
        break


# ============================================================================
# CORE HELPERS & TIMELINE
# ============================================================================

"""
Shared deterministic utilities for the NexLab Master Demo Seed.

All IDs are generated via deterministic uuid5 keys and all randomness uses a
seeded random.Random instance so re-running the seed is repeatable and safe.
All timestamps are naive UTC anchored to 2026-06-27 .. 2026-12-27.
"""


import hashlib
import random
import uuid
from datetime import date, datetime, timedelta
from typing import Any, Optional, Type, TypeVar

import bcrypt

from app.extensions import db

T = TypeVar("T")

SEED_NAMESPACE = uuid.UUID("7c8b2c4e-9a4f-4d1e-8c6a-2b1e5f9a3d70")
SEED_TAG = "nexlab-master-v1"

# Anchored 6-month historical window: 2026-06-27 to 2026-12-27 (naive UTC)
ANCHOR_NOW = datetime(2026, 12, 27, 13, 35, 0)
ANCHOR_DATE = date(2026, 12, 27)
WINDOW_START = datetime(2026, 6, 27, 0, 0, 0)
WINDOW_START_DATE = date(2026, 6, 27)
WINDOW_DAYS = (ANCHOR_DATE - WINDOW_START_DATE).days  # 183 days

DEMO_PASSWORD = "Demo@1234"
ADMIN_PASSWORD = "Admin@1234"

_HASH_CACHE: dict[str, str] = {}


def det_uuid(*parts: Any) -> str:
    """Deterministic UUIDv5 string from arbitrary key parts."""
    key = ":".join([SEED_TAG] + [str(p) for p in parts])
    return str(uuid.uuid5(SEED_NAMESPACE, key))


def det_rng(salt: str) -> random.Random:
    """Return an isolated deterministic Random instance for a phase."""
    seed_int = int(hashlib.sha256(f"{SEED_TAG}:{salt}".encode()).hexdigest()[:16], 16)
    return random.Random(seed_int)


def hash_password(plain: str) -> str:
    """Cached bcrypt hash (keeps seeding 126+ users sub-second)."""
    if plain not in _HASH_CACHE:
        _HASH_CACHE[plain] = bcrypt.hashpw(
            plain.encode("utf-8"), bcrypt.gensalt(rounds=10)
        ).decode("utf-8")
    return _HASH_CACHE[plain]


def dt_days_ago(days: float, hour: int = 10, minute: int = 0) -> datetime:
    """Naive UTC datetime `days` before ANCHOR_DATE at given hour/minute."""
    d = ANCHOR_DATE - timedelta(days=int(days))
    return datetime(d.year, d.month, d.day, hour % 24, minute % 60, 0)


def dt_between(rng: random.Random, start: datetime, end: datetime) -> datetime:
    """Uniform naive UTC datetime in [start, end]."""
    delta_sec = max(1, int((end - start).total_seconds()))
    return start + timedelta(seconds=rng.randint(0, delta_sec))


def get_or_create(
    model: Type[T],
    lookup: dict[str, Any],
    defaults: Optional[dict[str, Any]] = None,
    update_existing: bool = False,
) -> tuple[T, bool]:
    """Idempotent ORM get_or_create safe on both PostgreSQL and SQLite."""
    q = db.session.query(model)
    for k, v in lookup.items():
        col = getattr(model, k)
        if v is None:
            q = q.filter(col.is_(None))
        else:
            q = q.filter(col == v)
    existing = q.first()
    if existing is not None:
        if update_existing and defaults:
            for k, v in defaults.items():
                setattr(existing, k, v)
        return existing, False

    payload = dict(lookup)
    if defaults:
        payload.update(defaults)
    obj = model(**payload)
    db.session.add(obj)
    return obj, True


def safe_flush() -> None:
    """Flush pending ORM objects to surface FK/constraint issues immediately."""
    db.session.flush()


# ============================================================================
# PHASE 1: CORE, INSTITUTIONS, USERS & BILLING
# ============================================================================

"""
Phase 1: Platform Defaults, 1 Super Admin, 3 Institutions (Departments, Years,
Batches, Sections, 3 Admins, 12 Instructors, 60 Students, 10 Subjects),
50 Individual Learners (4 cohorts), and 6-Month Billing/Subscriptions.
"""


import json
from datetime import datetime, timedelta
from typing import Any

from app.extensions import db
from app.models.academic import (
    AcademicYear,
    Batch,
    Department,
    Section,
    SectionStudent,
    SectionSubject,
)
from app.models.billing import Invoice, PaymentMethod, PlanChangeRequest, WebhookEvent
from app.models.certificates import (
    BadgeDefinition,
    CertificateTemplate,
    QuestDefinition,
    UserPlanRequest,
    UserSubscription,
)
from app.models.institution import Institution, PlatformConfig
from app.models.plan_catalog import (
    seed_default_gateways,
    seed_default_plan_tiers,
)
from app.models.platform_ops import seed_default_ai_pricing
from app.models.subject import EnvironmentProfile, Subject
from app.models.user import User


INDIAN_FIRST_NAMES = [
    "Aarav", "Ananya", "Rohan", "Diya", "Vihaan", "Isha", "Aditya", "Kavya",
    "Arjun", "Meera", "Siddharth", "Nisha", "Karthik", "Priya", "Nikhil", "Sneha",
    "Pranav", "Riya", "Varun", "Tanvi", "Rahul", "Pooja", "Harsh", "Shreya",
    "Dev", "Aishwarya", "Kunal", "Neha", "Yash", "Swati", "Akash", "Divya",
    "Manish", "Ritika", "Saurabh", "Aditi", "Gaurav", "Nandini", "Vivek", "Sakshi",
    "Abhishek", "Komal", "Deepak", "Bhavna", "Tarun", "Pallavi", "Mayank", "Simran",
    "Rishabh", "Anjali", "Chirag", "Shruti", "Mohit", "Kritika", "Tushar", "Sonal",
    "Lakshay", "Mansi", "Samarth", "Vanshika", "Dhruv", "Ishita", "Kabir", "Aanya",
    "Reyansh", "Myra", "Atharv", "Saanvi", "Vivaan", "Pari", "Krishna", "Navya",
]

INDIAN_LAST_NAMES = [
    "Sharma", "Verma", "Patel", "Nair", "Reddy", "Iyer", "Kulkarni", "Joshi",
    "Rao", "Gupta", "Mehta", "Desai", "Menon", "Bhat", "Shetty", "Chatterjee",
    "Banerjee", "Kapoor", "Malhotra", "Singh", "Chauhan", "Tiwari", "Pandey", "Mishra",
    "Das", "Bose", "Sen", "Ghosh", "Pillai", "Hegde", "Kamath", "Pai",
    "Agarwal", "Bansal", "Garg", "Singhal", "Mittal", "Arora", "Khanna", "Sood",
]

CITIES = [
    "Bengaluru, IN", "Hyderabad, IN", "Pune, IN", "Chennai, IN", "Mumbai, IN",
    "Delhi NCR, IN", "Kochi, IN", "Mysuru, IN", "Jaipur, IN", "Ahmedabad, IN",
]


def _make_name(idx: int) -> str:
    first = INDIAN_FIRST_NAMES[idx % len(INDIAN_FIRST_NAMES)]
    last = INDIAN_LAST_NAMES[(idx * 7 + idx // len(INDIAN_FIRST_NAMES)) % len(INDIAN_LAST_NAMES)]
    return f"{first} {last}"


def seed_phase1() -> dict[str, Any]:
    """Seed core identity, institutions, academics, 50 individual learners, and billing."""
    rng = det_rng("phase1_core")
    ctx: dict[str, Any] = {
        "superadmin": None,
        "institutions": [],
        "inst_by_code": {},
        "inst_admins": {},
        "instructors": {},        # inst_id -> list[User]
        "students": {},           # inst_id -> list[User]
        "all_students": [],
        "departments": {},        # inst_id -> list[Department]
        "academic_years": {},     # inst_id -> AcademicYear (active)
        "batches": {},            # inst_id -> list[Batch]
        "sections": {},           # inst_id -> list[Section]
        "section_students": {},   # section_id -> list[User]
        "subjects": {},           # inst_id -> list[Subject]
        "section_subjects": {},   # inst_id -> list[SectionSubject]
        "individuals": [],        # 50 platform_user dicts {user, cohort, plan_key}
        "env_profiles": {},
        "cert_template": None,
    }

    # 1. Platform Defaults (config, plan tiers, gateways, AI model pricing)
    PlatformConfig.seed_defaults()
    seed_default_plan_tiers()
    seed_default_gateways()
    seed_default_ai_pricing()

    # 2. Super Admin
    superadmin, _ = get_or_create(
        User,
        {"email": "superadmin@nexlab.io"},
        {
            "id": det_uuid("user", "superadmin@nexlab.io"),
            "password_hash": hash_password(ADMIN_PASSWORD),
            "full_name": "Arvind Narayanan",
            "role": "platform_admin",
            "institution_id": None,
            "is_active": True,
            "status": "active",
            "must_change_password": False,
            "two_factor_enabled": False,
            "location": "Bengaluru, IN",
            "bio": "NexLab Platform Operations & Trust Administrator",
            "created_at": WINDOW_START - timedelta(days=30),
        },
    )
    safe_flush()
    ctx["superadmin"] = superadmin

    # 3. Platform Default Certificate Template, Quests & Badges
    cert_tpl, _ = get_or_create(
        CertificateTemplate,
        {"slug": "nexlab-default"},
        {
            "id": det_uuid("cert_tpl", "nexlab-default"),
            "name": "NexLab Official Credential",
            "accent_color": "#4f46e5",
            "layout_style": "executive_parchment",
            "issuer_name": "NexLab",
            "is_default": True,
            "is_active": True,
            "created_at": WINDOW_START,
        },
    )
    ctx["cert_template"] = cert_tpl

    quest_defs = [
        ("daily-solve-1", "Daily Problem Solver", "daily", 1, 25),
        ("daily-streak-1", "Keep Your Streak Alive", "daily", 1, 15),
        ("weekly-solve-5", "Weekly Five-Pack", "weekly", 5, 100),
        ("weekly-streak-3", "Three-Day Consistency", "weekly", 3, 75),
        ("milestone-10-solves", "First Ten Solves", "milestone", 10, 200),
        ("milestone-50-solves", "Half-Century Coder", "milestone", 50, 500),
    ]
    for slug, title, qtype, target, xp in quest_defs:
        get_or_create(
            QuestDefinition,
            {"slug": slug},
            {
                "id": det_uuid("quest_def", slug),
                "title": title,
                "quest_type": qtype,
                "target_count": target,
                "xp_reward": xp,
                "is_active": True,
            },
        )

    badge_defs = [
        ("first_solve", "First Solve", {"min_solves": 1}),
        ("streak_7", "7-Day Streak", {"min_streak": 7}),
        ("streak_30", "30-Day Streak", {"min_streak": 30}),
        ("easy_10", "Easy 10", {"easy_solved": 10}),
        ("medium_10", "Medium 10", {"medium_solved": 10}),
        ("hard_5", "Hard 5", {"hard_solved": 5}),
        ("nexlab75", "NexLab 75", {"study_plan": "nexlab-75"}),
        ("beginner_path", "Beginner Path", {"study_plan": "beginner-path"}),
        ("dp_mastery", "DP Mastery", {"study_plan": "dp-mastery"}),
        ("trees_graphs", "Trees & Graphs", {"study_plan": "trees-graphs"}),
        ("centurion", "Centurion", {"min_solves": 100}),
        ("python_pro", "Python Pro", {"language": "python", "min_solves": 25}),
    ]
    for slug, name, criteria in badge_defs:
        get_or_create(
            BadgeDefinition,
            {"slug": slug},
            {
                "id": det_uuid("badge_def", slug),
                "name": name,
                "criteria_json": json.dumps(criteria),
                "is_active": True,
            },
        )

    # 4. Environment Profiles (Platform Defaults)
    env_specs = [
        ("nexlab-python-311", "Python 3.11 Scientific Lab", "nexlab/python:3.11-slim", 1.0, 256, ["numpy", "scipy", "pandas"]),
        ("nexlab-cpp-gcc13", "C/C++ GCC 13 Systems Lab", "nexlab/cpp:gcc13", 1.0, 256, []),
        ("nexlab-java-21", "Java 21 OOP Lab", "nexlab/java:21-jdk", 1.5, 512, []),
        ("nexlab-web-sim", "Interactive HTML5 & ML Sandbox", "nexlab/node:20-alpine", 1.0, 256, []),
    ]
    for name, display, image, cpu, mem, pips in env_specs:
        ep, _ = get_or_create(
            EnvironmentProfile,
            {"name": name},
            {
                "id": det_uuid("env_profile", name),
                "display_name": display,
                "docker_image": image,
                "cpu_limit": cpu,
                "memory_mb": mem,
                "disk_mb": 64,
                "timeout_sec": 5,
                "compile_timeout_sec": 10,
                "pids_limit": 64,
                "allow_network": False,
                "pip_packages": pips,
                "apt_packages": [],
                "is_platform_default": True,
                "build_status": "active",
                "created_by": superadmin.id,
                "approved_by": superadmin.id,
                "created_at": WINDOW_START - timedelta(days=15),
            },
        )
        ctx["env_profiles"][name] = ep
    safe_flush()

    # 5. Three Distinct Institutions
    inst_specs = [
        {
            "code": "NDU",
            "name": "NexLab Demo University",
            "institution_type": "University",
            "plan": "pro",
            "billing_cycle": "monthly",
            "subscription_status": "active",
            "onboarded_at": datetime(2026, 6, 27, 8, 0, 0),
            "billing_email": "billing@ndu.edu.in",
            "admin_email": "admin@ndu.nexlab.demo",
            "admin_name": "Dr. Rajeshwari Kulkarni",
            "departments": [
                ("CSE", "Computer Science & Engineering"),
                ("ECE", "Electronics & Communication"),
                ("ME", "Mechanical Engineering"),
            ],
            "instructors": [
                ("prof.sharma@ndu.nexlab.demo", "Dr. Vikram Sharma", "CSE", "NDU-FAC-001"),
                ("prof.menon@ndu.nexlab.demo", "Prof. Lakshmi Menon", "CSE", "NDU-FAC-002"),
                ("prof.reddy@ndu.nexlab.demo", "Dr. Srinivas Reddy", "ECE", "NDU-FAC-003"),
                ("prof.iyer@ndu.nexlab.demo", "Prof. Deepa Iyer", "ECE", "NDU-FAC-004"),
                ("prof.bhat@ndu.nexlab.demo", "Dr. Mohan Bhat", "ME", "NDU-FAC-005"),
            ],
            "subjects": [
                ("CS201", "Data Structures & Algorithms Lab", "CSE", "Lab", "nexlab-python-311", "#4f46e5"),
                ("CS204", "Operating Systems & C Lab", "CSE", "Lab", "nexlab-cpp-gcc13", "#0ea5e9"),
                ("EC202", "Embedded Systems & Signals Lab", "ECE", "Practical", "nexlab-cpp-gcc13", "#10b981"),
                ("ME205", "Computational Mechanics Lab", "ME", "Practical", "nexlab-python-311", "#f59e0b"),
            ],
            "student_count": 24,
            "monthly_amount": 4999.00,
        },
        {
            "code": "BIT",
            "name": "Bengaluru Institute of Technology",
            "institution_type": "College",
            "plan": "enterprise",
            "billing_cycle": "yearly",
            "subscription_status": "active",
            "onboarded_at": datetime(2026, 6, 29, 9, 30, 0),
            "billing_email": "finance@bit-blr.edu.in",
            "admin_email": "admin@bit.nexlab.demo",
            "admin_name": "Dr. Suresh Gowda",
            "departments": [
                ("CSE", "Computer Science & Engineering"),
                ("ISE", "Information Science & Engineering"),
                ("AIML", "Artificial Intelligence & ML"),
            ],
            "instructors": [
                ("prof.rao@bit.nexlab.demo", "Dr. Ashwini Rao", "CSE", "BIT-FAC-001"),
                ("prof.hegde@bit.nexlab.demo", "Prof. Pranav Hegde", "ISE", "BIT-FAC-002"),
                ("prof.nair@bit.nexlab.demo", "Dr. Meenakshi Nair", "AIML", "BIT-FAC-003"),
                ("prof.shetty@bit.nexlab.demo", "Prof. Karthik Shetty", "AIML", "BIT-FAC-004"),
            ],
            "subjects": [
                ("BIT-CS301", "Algorithms & Complexity Lab", "CSE", "Lab", "nexlab-python-311", "#7c3aed"),
                ("BIT-IS302", "Database & Backend Engineering Lab", "ISE", "Lab", "nexlab-java-21", "#2563eb"),
                ("BIT-AI305", "Machine Learning & Neural Labs", "AIML", "Lab", "nexlab-python-311", "#ec4899"),
            ],
            "student_count": 20,
            "monthly_amount": 120000.00,  # yearly enterprise
        },
        {
            "code": "SCA",
            "name": "Sahyadri Coding Academy",
            "institution_type": "Coaching",
            "plan": "starter",
            "billing_cycle": "monthly",
            "subscription_status": "past_due",
            "onboarded_at": datetime(2026, 7, 5, 10, 0, 0),
            "billing_email": "accounts@sahyadricode.in",
            "admin_email": "admin@sca.nexlab.demo",
            "admin_name": "Raghavendra Pai",
            "departments": [
                ("CS", "Full-Stack & DSA Track"),
                ("DS", "Applied Data Science Track"),
            ],
            "instructors": [
                ("mentor.desai@sca.nexlab.demo", "Kiran Desai", "CS", "SCA-FAC-001"),
                ("mentor.joshi@sca.nexlab.demo", "Ankita Joshi", "CS", "SCA-FAC-002"),
                ("mentor.kapoor@sca.nexlab.demo", "Siddhesh Kapoor", "DS", "SCA-FAC-003"),
            ],
            "subjects": [
                ("SCA-101", "Python & Interview DSA Intensive", "CS", "Lab", "nexlab-python-311", "#059669"),
                ("SCA-102", "Object-Oriented Systems in Java", "CS", "Practical", "nexlab-java-21", "#d97706"),
                ("SCA-201", "Data Science & Analytics Lab", "DS", "Lab", "nexlab-python-311", "#6366f1"),
            ],
            "student_count": 16,
            "monthly_amount": 1999.00,
        },
    ]

    global_name_idx = 0
    for spec in inst_specs:
        code = spec["code"]
        inst, _ = get_or_create(
            Institution,
            {"code": code},
            {
                "id": det_uuid("inst", code),
                "name": spec["name"],
                "institution_type": spec["institution_type"],
                "plan": spec["plan"],
                "billing_cycle": spec["billing_cycle"],
                "subscription_status": spec["subscription_status"],
                "onboarding_status": "active",
                "is_active": True,
                "auto_renewal": True,
                "billing_email": spec["billing_email"],
                "billing_contact_person": spec["admin_name"],
                "has_users": True,
                "has_experiments": True,
                "has_environment": True,
                "onboarded_at": spec["onboarded_at"],
                "onboarding_completed_at": spec["onboarded_at"] + timedelta(hours=3),
                "current_period_start": datetime(2026, 12, 1, 0, 0, 0),
                "current_period_end": datetime(2027, 1, 1, 0, 0, 0)
                if spec["billing_cycle"] == "monthly"
                else datetime(2027, 6, 29, 0, 0, 0),
                "next_billing_date": "01 Jan 2027"
                if spec["billing_cycle"] == "monthly"
                else "29 Jun 2027",
                "custom_limits_json": json.dumps({"max_students": 2000, "ai_tokens_monthly": 5000000})
                if spec["plan"] == "enterprise"
                else None,
                "created_at": spec["onboarded_at"],
            },
        )
        safe_flush()
        ctx["institutions"].append(inst)
        ctx["inst_by_code"][code] = inst

        # Academic years
        if code == "NDU":
            get_or_create(
                AcademicYear,
                {"institution_id": inst.id, "year_label": "2025-2026"},
                {"id": det_uuid("ay", code, "2025-2026"), "is_active": False},
            )
        ay_active, _ = get_or_create(
            AcademicYear,
            {"institution_id": inst.id, "year_label": "2026-2027"},
            {"id": det_uuid("ay", code, "2026-2027"), "is_active": True},
        )
        ctx["academic_years"][inst.id] = ay_active

        # Departments
        dept_map: dict[str, Department] = {}
        ctx["departments"][inst.id] = []
        for dcode, dname in spec["departments"]:
            dept, _ = get_or_create(
                Department,
                {"institution_id": inst.id, "code": dcode},
                {
                    "id": det_uuid("dept", code, dcode),
                    "name": dname,
                    "is_active": True,
                },
            )
            dept_map[dcode] = dept
            ctx["departments"][inst.id].append(dept)
        safe_flush()

        # Institution Admin
        inst_admin, _ = get_or_create(
            User,
            {"email": spec["admin_email"]},
            {
                "id": det_uuid("user", spec["admin_email"]),
                "password_hash": hash_password(DEMO_PASSWORD),
                "full_name": spec["admin_name"],
                "role": "institution_admin",
                "institution_id": inst.id,
                "is_active": True,
                "status": "active",
                "must_change_password": False,
                "two_factor_enabled": False,
                "location": "Bengaluru, IN",
                "created_at": spec["onboarded_at"],
            },
        )
        ctx["inst_admins"][inst.id] = inst_admin

        # Instructors
        inst_instructors: list[User] = []
        dept_instructors: dict[str, list[User]] = {dc: [] for dc in dept_map}
        for i_email, i_name, dcode, staff_id in spec["instructors"]:
            instr, _ = get_or_create(
                User,
                {"email": i_email},
                {
                    "id": det_uuid("user", i_email),
                    "password_hash": hash_password(DEMO_PASSWORD),
                    "full_name": i_name,
                    "role": "instructor",
                    "institution_id": inst.id,
                    "department_id": dept_map[dcode].id,
                    "staff_id": staff_id,
                    "is_active": True,
                    "status": "active",
                    "must_change_password": False,
                    "two_factor_enabled": False,
                    "location": rng.choice(CITIES),
                    "created_at": spec["onboarded_at"] + timedelta(days=1),
                },
            )
            inst_instructors.append(instr)
            dept_instructors[dcode].append(instr)
        ctx["instructors"][inst.id] = inst_instructors
        safe_flush()

        # Batches & Sections (1 batch per dept, 2 sections A & B per batch)
        inst_batches: list[Batch] = []
        inst_sections: list[Section] = []
        dept_sections: dict[str, list[Section]] = {}
        for dcode, dept in dept_map.items():
            bname = f"{dcode} 2026 Cohort"
            batch, _ = get_or_create(
                Batch,
                {"institution_id": inst.id, "name": bname},
                {
                    "id": det_uuid("batch", code, dcode),
                    "year_id": ay_active.id,
                    "department_id": dept.id,
                },
            )
            inst_batches.append(batch)
            safe_flush()
            dept_sections[dcode] = []
            for sec_idx, sec_name in enumerate(["A", "B"]):
                ct = dept_instructors[dcode][sec_idx % len(dept_instructors[dcode])]
                sec, _ = get_or_create(
                    Section,
                    {"institution_id": inst.id, "batch_id": batch.id, "name": sec_name},
                    {
                        "id": det_uuid("section", code, dcode, sec_name),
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
        safe_flush()

        # Students + SectionStudent enrollments
        inst_students: list[User] = []
        dept_codes = list(dept_map.keys())
        for s_idx in range(1, spec["student_count"] + 1):
            dcode = dept_codes[(s_idx - 1) % len(dept_codes)]
            sec = dept_sections[dcode][(s_idx - 1) % len(dept_sections[dcode])]
            s_email = f"student{s_idx:02d}@{code.lower()}.nexlab.demo"
            s_name = _make_name(global_name_idx)
            global_name_idx += 1
            roll = f"{code}2026{s_idx:03d}"
            student, _ = get_or_create(
                User,
                {"email": s_email},
                {
                    "id": det_uuid("user", s_email),
                    "password_hash": hash_password(DEMO_PASSWORD),
                    "full_name": s_name,
                    "role": "student",
                    "institution_id": inst.id,
                    "department_id": dept_map[dcode].id,
                    "roll_number": roll,
                    "is_active": True,
                    "status": "active",
                    "must_change_password": False,
                    "two_factor_enabled": False,
                    "location": rng.choice(CITIES),
                    "created_at": spec["onboarded_at"] + timedelta(days=rng.randint(1, 5)),
                },
            )
            inst_students.append(student)
            ctx["all_students"].append(student)
            ctx["section_students"][sec.id].append(student)
            get_or_create(
                SectionStudent,
                {"section_id": sec.id, "student_id": student.id},
            )
        ctx["students"][inst.id] = inst_students
        safe_flush()

        # Subjects + SectionSubject assignments
        inst_subjects: list[Subject] = []
        inst_section_subjects: list[SectionSubject] = []
        for sub_idx, (scode, sname, dcode, stype, env_key, color) in enumerate(spec["subjects"]):
            subj, _ = get_or_create(
                Subject,
                {"institution_id": inst.id, "code": scode},
                {
                    "id": det_uuid("subject", code, scode),
                    "name": sname,
                    "department_id": dept_map[dcode].id,
                    "env_profile_id": ctx["env_profiles"][env_key].id,
                    "subject_type": stype,
                    "color": color,
                    "total_marks": 100,
                    "is_active": True,
                },
            )
            inst_subjects.append(subj)
            safe_flush()
            for sec_idx, sec in enumerate(dept_sections[dcode]):
                instr = dept_instructors[dcode][(sub_idx + sec_idx) % len(dept_instructors[dcode])]
                ss, _ = get_or_create(
                    SectionSubject,
                    {"section_id": sec.id, "subject_id": subj.id},
                    {
                        "id": det_uuid("sec_subj", code, scode, sec.name),
                        "institution_id": inst.id,
                        "instructor_id": instr.id,
                    },
                )
                inst_section_subjects.append(ss)
        ctx["subjects"][inst.id] = inst_subjects
        ctx["section_subjects"][inst.id] = inst_section_subjects
        safe_flush()

        # Institution Billing: PaymentMethod, Invoices (6 months), PlanChangeRequest, WebhookEvents
        get_or_create(
            PaymentMethod,
            {"id": det_uuid("pm", code, "default")},
            {
                "institution_id": inst.id,
                "card_brand": "VISA" if code != "SCA" else "RuPay",
                "last4": "4242" if code == "NDU" else ("8819" if code == "BIT" else "3104"),
                "exp_month": 11,
                "exp_year": 2028,
                "is_default": True,
                "created_at": spec["onboarded_at"],
            },
        )

        if spec["billing_cycle"] == "yearly":
            inv_num = f"INV-{code}-202606-001"
            get_or_create(
                Invoice,
                {"invoice_number": inv_num},
                {
                    "id": det_uuid("inv", inv_num),
                    "billing_scope": "institution",
                    "institution_id": inst.id,
                    "issued_by_user_id": superadmin.id,
                    "amount": spec["monthly_amount"],
                    "currency": "₹",
                    "billing_cycle": "yearly",
                    "status": "paid",
                    "payment_provider": "manual",
                    "items_json": json.dumps([{"description": f"{spec['name']} Enterprise Annual License", "amount": spec["monthly_amount"]}]),
                    "billing_date": spec["onboarded_at"],
                    "paid_at": spec["onboarded_at"] + timedelta(days=2),
                    "due_date": spec["onboarded_at"] + timedelta(days=15),
                },
            )
        else:
            for m_idx, month in enumerate([7, 8, 9, 10, 11, 12]):
                inv_num = f"INV-{code}-2026{month:02d}-001"
                issued_dt = datetime(2026, month, 1, 6, 0, 0)
                is_overdue = (code == "SCA" and month == 12)
                inv_status = "overdue" if is_overdue else "paid"
                get_or_create(
                    Invoice,
                    {"invoice_number": inv_num},
                    {
                        "id": det_uuid("inv", inv_num),
                        "billing_scope": "institution",
                        "institution_id": inst.id,
                        "issued_by_user_id": superadmin.id,
                        "amount": spec["monthly_amount"],
                        "currency": "₹",
                        "billing_cycle": "monthly",
                        "status": inv_status,
                        "payment_provider": "razorpay" if code == "NDU" else "stripe",
                        "items_json": json.dumps([{"description": f"NexLab {spec['plan'].title()} Plan ({month:02d}/2026)", "amount": spec["monthly_amount"]}]),
                        "billing_date": issued_dt,
                        "paid_at": None if is_overdue else issued_dt + timedelta(hours=6),
                        "due_date": issued_dt + timedelta(days=7),
                    },
                )
                if not is_overdue:
                    ev_id = f"evt_{code.lower()}_2026{month:02d}_{m_idx}"
                    get_or_create(
                        WebhookEvent,
                        {"provider": "razorpay" if code == "NDU" else "stripe", "event_id": ev_id},
                        {"id": det_uuid("wh", ev_id), "processed_at": issued_dt + timedelta(hours=6)},
                    )

        if code in ("NDU", "SCA"):
            get_or_create(
                PlanChangeRequest,
                {"id": det_uuid("pcr", code, "upgrade")},
                {
                    "institution_id": inst.id,
                    "current_plan": "starter" if code == "NDU" else "free",
                    "requested_plan": "pro" if code == "NDU" else "starter",
                    "billing_cycle": "monthly",
                    "status": "approved",
                    "requested_by": inst_admin.id,
                    "reviewed_by": superadmin.id,
                    "created_at": spec["onboarded_at"] + timedelta(days=2),
                },
            )
        else:
            get_or_create(
                PlanChangeRequest,
                {"id": det_uuid("pcr", code, "pending")},
                {
                    "institution_id": inst.id,
                    "current_plan": "enterprise",
                    "requested_plan": "enterprise",
                    "billing_cycle": "yearly",
                    "status": "pending",
                    "requested_by": inst_admin.id,
                    "created_at": ANCHOR_NOW - timedelta(days=3),
                },
            )

    safe_flush()

    # 6. 50 Individual Learners (role='platform_user', institution_id=None)
    # Cohorts: 8 power, 18 steady, 14 casual, 10 newcomers = 50 total
    cohort_schedule = (
        [("power", "ultimate" if i < 3 else "pro") for i in range(8)]
        + [("steady", "ultimate" if i < 2 else ("pro" if i < 12 else "basic")) for i in range(18)]
        + [("casual", "pro" if i < 2 else "basic") for i in range(14)]
        + [("newcomer", "basic") for i in range(10)]
    )
    assert len(cohort_schedule) == 50

    for idx, (cohort, plan_key) in enumerate(cohort_schedule, start=1):
        email = f"learner{idx:02d}@nexlab.demo"
        full_name = _make_name(global_name_idx + idx)
        if cohort == "power":
            signup_offset = rng.randint(0, 20)
        elif cohort == "steady":
            signup_offset = rng.randint(10, 65)
        elif cohort == "casual":
            signup_offset = rng.randint(25, 110)
        else:
            signup_offset = rng.randint(157, 181)  # joined Dec 1–25, 2026

        created_dt = WINDOW_START + timedelta(days=signup_offset, hours=rng.randint(3, 18))
        learner, _ = get_or_create(
            User,
            {"email": email},
            {
                "id": det_uuid("user", email),
                "password_hash": hash_password(DEMO_PASSWORD),
                "full_name": full_name,
                "role": "platform_user",
                "institution_id": None,
                "is_active": True,
                "status": "active",
                "must_change_password": False,
                "two_factor_enabled": False,
                "location": rng.choice(CITIES),
                "bio": f"Independent NexLab learner ({cohort.title()} track)",
                "created_at": created_dt,
            },
        )
        safe_flush()

        # Subscription
        sub_status = "active"
        billing_cycle = "yearly" if (plan_key in ("pro", "ultimate") and idx % 7 == 0) else "monthly"
        trial_ends = None
        if cohort == "power" and idx == 1:
            sub_status = "active"
        elif plan_key == "ultimate" and idx == 10:
            sub_status = "trialing"
            trial_ends = ANCHOR_NOW + timedelta(days=10)
        elif plan_key == "pro" and idx == 27:
            sub_status = "past_due"

        get_or_create(
            UserSubscription,
            {"user_id": learner.id},
            {
                "id": det_uuid("usub", email),
                "plan_key": plan_key,
                "status": sub_status,
                "billing_cycle": billing_cycle,
                "auto_renew": plan_key != "basic",
                "current_period_start": datetime(2026, 12, 1, 0, 0, 0),
                "current_period_end": datetime(2027, 1, 1, 0, 0, 0),
                "trial_ends_at": trial_ends,
                "updated_at": created_dt,
            },
        )

        # Individual Invoices for paid plans across their active months
        if plan_key in ("pro", "ultimate") and sub_status != "trialing":
            unit_amt = 499.00 if plan_key == "pro" else 999.00
            if billing_cycle == "yearly":
                amt = 4990.00 if plan_key == "pro" else 9990.00
                inv_num = f"INV-IND-{idx:02d}-2026YR"
                get_or_create(
                    Invoice,
                    {"invoice_number": inv_num},
                    {
                        "id": det_uuid("inv", inv_num),
                        "billing_scope": "individual",
                        "institution_id": None,
                        "user_id": learner.id,
                        "issued_by_user_id": superadmin.id,
                        "amount": amt,
                        "currency": "₹",
                        "billing_cycle": "yearly",
                        "status": "paid",
                        "payment_provider": "razorpay",
                        "items_json": json.dumps([{"description": f"NexLab Individual {plan_key.title()} (Yearly)", "amount": amt}]),
                        "billing_date": created_dt,
                        "paid_at": created_dt + timedelta(minutes=15),
                        "due_date": created_dt + timedelta(days=1),
                    },
                )
            else:
                start_month = max(7, created_dt.month)
                for m in range(start_month, 13):
                    inv_num = f"INV-IND-{idx:02d}-2026{m:02d}"
                    iss_dt = datetime(2026, m, min(25, max(1, created_dt.day)), 7, 0, 0)
                    is_pd = (sub_status == "past_due" and m == 12)
                    get_or_create(
                        Invoice,
                        {"invoice_number": inv_num},
                        {
                            "id": det_uuid("inv", inv_num),
                            "billing_scope": "individual",
                            "institution_id": None,
                            "user_id": learner.id,
                            "issued_by_user_id": superadmin.id,
                            "amount": unit_amt,
                            "currency": "₹",
                            "billing_cycle": "monthly",
                            "status": "overdue" if is_pd else "paid",
                            "payment_provider": "razorpay" if idx % 2 == 0 else "stripe",
                            "items_json": json.dumps([{"description": f"NexLab Individual {plan_key.title()} ({m:02d}/2026)", "amount": unit_amt}]),
                            "billing_date": iss_dt,
                            "paid_at": None if is_pd else iss_dt + timedelta(minutes=8),
                            "due_date": iss_dt + timedelta(days=3),
                        },
                    )

        ctx["individuals"].append({
            "user": learner,
            "cohort": cohort,
            "plan_key": plan_key,
            "created_at": created_dt,
            "index": idx,
        })

    # Sample Individual Plan Upgrade Requests (6 rows: pending, approved, rejected)
    req_specs = [
        (12, "basic", "pro", "monthly", "approved", 499.00, 75),
        (15, "basic", "pro", "yearly", "approved", 4990.00, 48),
        (22, "basic", "pro", "monthly", "rejected", 499.00, 30),
        (31, "basic", "pro", "monthly", "pending", 499.00, 4),
        (35, "basic", "ultimate", "monthly", "pending", 999.00, 2),
        (42, "basic", "pro", "monthly", "pending", 499.00, 1),
    ]
    for l_idx, cur_p, req_p, cyc, st, amt, days_ago in req_specs:
        u = ctx["individuals"][l_idx - 1]["user"]
        get_or_create(
            UserPlanRequest,
            {"id": det_uuid("uplan_req", l_idx, req_p, st)},
            {
                "user_id": u.id,
                "current_plan": cur_p,
                "requested_plan": req_p,
                "billing_cycle": cyc,
                "status": st,
                "amount_inr": amt,
                "reviewed_by": superadmin.id if st != "pending" else None,
                "created_at": ANCHOR_NOW - timedelta(days=days_ago),
            },
        )

    safe_flush()
    return ctx


# ============================================================================
# PHASE 2: PRACTICE, COURSES, 48 SIMULATIONS & INDIVIDUAL ACTIVITY
# ============================================================================

"""
Phase 2: Practice Problem Bank (from problems_nexlab.json), Study Plans,
Platform Courses & Interactive Simulations (from simulations_inventory.json),
and 6-Month Individual Learner Activity across 50 platform_user accounts.
"""


import json
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

from app.extensions import db
from app.models.certificates import IssuedCertificate
from app.models.creator import (
    PersonalCourse,
    PersonalCourseLesson,
    PersonalCourseRevision,
)
from app.models.platform_content import (
    PlatformCourse,
    PlatformExercise,
    PlatformProgress,
)
from app.models.practice import (
    LEVELS,
    XP_TABLE,
    PlatformRating,
    PlatformRatingPeriod,
    Problem,
    PracticeSubmission,
    PracticeTestCase,
    StudentBadge,
    StudentQuestClaim,
    StudentXP,
    StudyPlan,
    StudyPlanProgress,
    StudyPlanSection,
)
from app.models.practice_extras import (
    CodingContest,
    CollectionItem,
    ContestParticipant,
    CourseDiscussion,
    CourseDiscussionUpvote,
    CourseNote,
    PlaygroundSession,
    ProblemBookmark,
    ProblemCollection,
)


DATABASE_DIR = next((p for p in [Path(__file__).resolve().parent, Path(__file__).resolve().parent / "database", Path.cwd() / "database"] if (p / "problems_nexlab.json").exists()), Path(__file__).resolve().parent)


def _level_for_xp(xp: int) -> tuple[int, str]:
    lvl, name = 1, "Newcomer"
    for entry in LEVELS:
        # LEVELS is list of tuples (level_num, min_xp, title) or dicts
        if isinstance(entry, dict):
            l_num = entry.get("level", 1)
            min_xp = entry.get("min_xp", 0)
            l_name = entry.get("name", "Newcomer")
        else:
            l_num, l_name, min_xp = (entry[0], entry[1], entry[2]) if isinstance(entry[1], str) else (entry[0], entry[2], entry[1])
        if xp >= min_xp:
            lvl, name = l_num, l_name
    return lvl, name


def _load_problems_catalog(max_problems: int) -> list[Problem]:
    """Load problems, preserving and reusing existing DB catalog when already populated."""
    existing_total = db.session.query(Problem).count()
    if existing_total > 0:
        # Prioritize problems referenced by existing study plans so progress aligns cleanly.
        plan_slugs: list[str] = []
        seen_slugs: set[str] = set()
        for sec in db.session.query(StudyPlanSection).all():
            for s in (sec.problem_ids or []):
                if s not in seen_slugs:
                    seen_slugs.add(s)
                    plan_slugs.append(s)

        selected: list[Problem] = []
        selected_ids: set[str] = set()
        if plan_slugs:
            for p in db.session.query(Problem).filter(Problem.slug.in_(plan_slugs)).all():
                if p.id not in selected_ids:
                    selected.append(p)
                    selected_ids.add(p.id)

        remaining = max(0, max_problems - len(selected))
        if remaining > 0:
            for diff, share in (("Easy", 0.40), ("Medium", 0.40), ("Hard", 0.20)):
                cap = max(1, int(remaining * share))
                q = db.session.query(Problem).filter(Problem.difficulty == diff)
                if selected_ids:
                    q = q.filter(~Problem.id.in_(selected_ids))
                for p in q.order_by(Problem.slug.asc()).limit(cap).all():
                    selected.append(p)
                    selected_ids.add(p.id)
        if not selected:
            selected = db.session.query(Problem).order_by(Problem.slug.asc()).limit(max_problems).all()
        print(f"  [preserve] Reusing existing practice_problems catalog ({existing_total} in DB, {len(selected)} active for demo activity).")
        return selected

    json_path = DATABASE_DIR / "problems_nexlab.json"
    raw_items: list[dict[str, Any]] = []
    if json_path.exists():
        data = json.loads(json_path.read_text(encoding="utf-8"))
        if isinstance(data, list):
            raw_items = data
        elif isinstance(data, dict) and "problems" in data:
            raw_items = data["problems"]

    by_diff: dict[str, list[dict[str, Any]]] = {"Easy": [], "Medium": [], "Hard": []}
    for item in raw_items:
        diff = str(item.get("difficulty") or "Easy").capitalize()
        if diff in by_diff and item.get("slug") and item.get("title"):
            by_diff[diff].append(item)

    e_cap = int(max_problems * 0.40)
    m_cap = int(max_problems * 0.40)
    h_cap = max_problems - e_cap - m_cap
    selected_raw = by_diff["Easy"][:e_cap] + by_diff["Medium"][:m_cap] + by_diff["Hard"][:h_cap]

    problems: list[Problem] = []
    for idx, item in enumerate(selected_raw):
        slug = str(item["slug"])[:120]
        topics = item.get("topics") or ["Arrays"]
        nexlab_topic = str(item.get("nexlab_topic") or (topics[0] if topics else "Arrays"))[:60]
        diff = str(item.get("difficulty") or "Easy").capitalize()
        if diff not in ("Easy", "Medium", "Hard"):
            diff = "Easy"
        acc = float(item.get("acceptance") or 0.0)
        if acc <= 0.0:
            acc = round(0.68 if diff == "Easy" else (0.46 if diff == "Medium" else 0.29), 3)
        elif acc > 1.0:
            acc = round(acc / 100.0, 3)

        starter = item.get("starter_code") or {
            "python": f"def solve(data):\n    # {item['title']}\n    pass\n",
            "cpp": "#include <bits/stdc++.h>\nusing namespace std;\nint main() {\n    return 0;\n}\n",
            "java": "class Solution {\n    public static void main(String[] args) {}\n}\n",
            "js": "function solve(input) {\n  return input;\n}\n",
        }
        prob, created = get_or_create(
            Problem,
            {"slug": slug},
            {
                "id": det_uuid("problem", slug),
                "title": str(item["title"])[:300],
                "difficulty": diff,
                "nexlab_topic": nexlab_topic,
                "topics": topics if isinstance(topics, list) else [nexlab_topic],
                "description": str(item.get("description") or f"Solve {item['title']}."),
                "examples": item.get("examples") or [],
                "constraints": item.get("constraints") or ["1 <= n <= 10^5"],
                "hints": item.get("hints") or ["Consider using a hash map or two pointers."],
                "starter_code": starter,
                "acceptance": acc,
                "source": "community",
                "is_active": True,
                "is_daily": (idx == 0),
                "daily_date": ANCHOR_DATE if idx == 0 else None,
            },
        )
        problems.append(prob)
        if created:
            item_tcs = item.get("test_cases") or []
            for tc_i, tc in enumerate(item_tcs):
                inp = tc.get("input") or tc.get("input_data")
                exp = tc.get("expected") or tc.get("expected_output")
                if inp is None or exp is None:
                    continue
                get_or_create(
                    PracticeTestCase,
                    {"id": det_uuid("ptc", slug, tc_i)},
                    {
                        "problem_id": prob.id,
                        "input_data": str(inp),
                        "expected": str(exp),
                        "is_sample": bool(tc.get("is_sample", tc_i == 0)),
                        "order_index": tc_i,
                    },
                )
    safe_flush()
    return problems


def _seed_study_plans(problems: list[Problem]) -> list[StudyPlan]:
    existing_plans = db.session.query(StudyPlan).order_by(StudyPlan.order_index.asc()).all()
    if existing_plans:
        print(f"  [preserve] Reusing {len(existing_plans)} existing practice_study_plans.")
        return existing_plans

    easy_slugs = [p.slug for p in problems if p.difficulty == "Easy"]
    med_slugs = [p.slug for p in problems if p.difficulty == "Medium"]
    hard_slugs = [p.slug for p in problems if p.difficulty == "Hard"]

    plan_specs = [
        ("beginner-path", "Beginner Path", "🌱", "Easy", "beginner_path", False, 1, [
            ("Foundations & Arrays", easy_slugs[:8]),
            ("Strings & Hash Maps", easy_slugs[8:16]),
        ]),
        ("nexlab-75", "NexLab 75 Essentials", "🎯", "Mixed", "nexlab75", False, 2, [
            ("Core Patterns", easy_slugs[:6] + med_slugs[:6]),
            ("Graphs, Trees & DP", med_slugs[6:14] + hard_slugs[:4]),
        ]),
        ("dp-mastery", "Dynamic Programming Mastery", "⚡", "Medium-Hard", "dp_mastery", True, 3, [
            ("1D & 2D DP", med_slugs[14:22]),
            ("Advanced Optimization", hard_slugs[4:10]),
        ]),
        ("trees-graphs", "Trees & Graphs Deep Dive", "🌳", "Medium", "trees_graphs", False, 4, [
            ("Tree Traversals", easy_slugs[16:22] + med_slugs[22:26]),
            ("Shortest Paths & Flows", med_slugs[26:30] + hard_slugs[10:14]),
        ]),
        ("interview-ready", "Interview Ready Sprint", "🚀", "Mixed", "interview_ready", True, 5, [
            ("Warmup & Speed", easy_slugs[22:28]),
            ("Mock Interview Set", med_slugs[30:38] + hard_slugs[14:18]),
        ]),
    ]

    plans: list[StudyPlan] = []
    for slug, title, icon, dmix, badge_id, prem, order_i, sections in plan_specs:
        total_probs = sum(len(s_slugs) for _, s_slugs in sections)
        plan, _ = get_or_create(
            StudyPlan,
            {"slug": slug},
            {
                "id": det_uuid("study_plan", slug),
                "title": title,
                "icon": icon,
                "total_problems": total_probs,
                "difficulty_mix": dmix,
                "badge_id": badge_id,
                "is_premium": prem,
                "order_index": order_i,
            },
        )
        safe_flush()
        for s_idx, (stitle, s_slugs) in enumerate(sections):
            get_or_create(
                StudyPlanSection,
                {"id": det_uuid("plan_sec", slug, s_idx)},
                {
                    "plan_id": plan.id,
                    "title": stitle,
                    "order_index": s_idx,
                    "problem_ids": s_slugs,
                },
            )
        plans.append(plan)
    safe_flush()
    return plans


def _seed_platform_courses_and_simulations() -> tuple[list[PlatformCourse], dict[str, list[PlatformExercise]]]:
    existing_courses = db.session.query(PlatformCourse).order_by(PlatformCourse.order_index.asc(), PlatformCourse.slug.asc()).all()
    if existing_courses:
        ex_by_course: dict[str, list[PlatformExercise]] = {}
        for c in existing_courses:
            ex_by_course[c.id] = (
                db.session.query(PlatformExercise)
                .filter_by(course_id=c.id)
                .order_by(PlatformExercise.order_index.asc())
                .all()
            )
        total_ex = sum(len(v) for v in ex_by_course.values())
        print(f"  [preserve] Reusing {len(existing_courses)} existing platform_courses ({total_ex} exercises).")
        return existing_courses, ex_by_course

    courses: list[PlatformCourse] = []
    ex_by_course = {}

    # 1. Core Coding/MCQ Platform Courses
    coding_courses = [
        ("python-foundations", "Python Foundations & Problem Solving", "beginner", "python", ["python", "basics", "arrays"], 5),
        ("dsa-interview-track", "Data Structures & Algorithms Track", "intermediate", "python", ["dsa", "trees", "graphs", "dp"], 6),
        ("systems-cpp-bootcamp", "Systems & Memory in C++", "advanced", "cpp", ["cpp", "pointers", "concurrency"], 4),
    ]
    for c_slug, c_title, diff, lang, tags, num_ex in coding_courses:
        course, _ = get_or_create(
            PlatformCourse,
            {"slug": c_slug},
            {
                "id": det_uuid("pcourse", c_slug),
                "title": c_title,
                "description": f"Hands-on guided track for {c_title} with runnable exercises and auto-graded checks.",
                "difficulty": diff,
                "language": lang,
                "tags": tags,
                "free_preview_count": 3,
                "is_published": True,
            },
        )
        safe_flush()
        courses.append(course)
        ex_list: list[PlatformExercise] = []
        for i in range(1, num_ex + 1):
            ex_type = "mcq" if i % 3 == 0 else "coding"
            ex_diff = "easy" if i <= 2 else ("medium" if i <= 4 else "hard")
            ex, _ = get_or_create(
                PlatformExercise,
                {"id": det_uuid("pex", c_slug, i)},
                {
                    "course_id": course.id,
                    "title": f"Module {i}: {c_title.split()[0]} Exercise {i}",
                    "difficulty": ex_diff,
                    "exercise_type": ex_type,
                    "order_index": i,
                    "starter_code": {lang: "# Starter code\nprint('Hello NexLab')\n"} if ex_type == "coding" else {},
                    "allowed_languages": [lang] if ex_type == "coding" else [],
                    "test_cases": [{"input": "5", "expected": "25", "hidden": False}] if ex_type == "coding" else [],
                    "mcq_options": ["O(1)", "O(log n)", "O(n)", "O(n log n)"] if ex_type == "mcq" else [],
                    "mcq_answer": "B" if ex_type == "mcq" else None,
                    "content_blocks": [{"type": "markdown", "content": f"Complete exercise {i} of {c_title}."}],
                    "tags": tags[:2],
                    "xp_reward": 25 if ex_diff == "easy" else (40 if ex_diff == "medium" else 60),
                },
            )
            ex_list.append(ex)
        ex_by_course[course.id] = ex_list

    # 2. All 48 Interactive Simulation Experiments from simulations_inventory.json
    #    Supports both the canonical flat list format ([{course_slug, exp_slug, title, order_index, path}])
    #    and nested dict format ({courses: [{slug, experiments: [...]}]}).
    sim_path = DATABASE_DIR / "simulations_inventory.json"
    if sim_path.exists():
        sim_data = json.loads(sim_path.read_text(encoding="utf-8"))
        if isinstance(sim_data, list):
            grouped: dict[str, list[dict[str, Any]]] = {}
            for entry in sim_data:
                slug = str(entry.get("course_slug") or "sim-course")[:80]
                grouped.setdefault(slug, []).append(entry)
            sim_courses = [
                {
                    "slug": slug,
                    "title": str(entries[0].get("course_folder") or slug.replace("-", " ").title()),
                    "difficulty": "intermediate",
                    "experiments": sorted(entries, key=lambda e: int(e.get("order_index") or 0)),
                }
                for slug, entries in grouped.items()
            ]
        else:
            sim_courses = sim_data.get("courses", []) if isinstance(sim_data, dict) else []

        for c_order, sc in enumerate(sim_courses, start=len(coding_courses) + 1):
            c_slug = str(sc.get("slug") or sc.get("id") or "sim-course")[:80]
            c_title = str(sc.get("title") or c_slug.replace("-", " ").title())
            diff = str(sc.get("difficulty") or "intermediate").lower()
            if diff not in ("beginner", "intermediate", "advanced"):
                diff = "intermediate"
            course, _ = get_or_create(
                PlatformCourse,
                {"slug": c_slug},
                {
                    "id": det_uuid("pcourse_sim", c_slug),
                    "title": c_title,
                    "description": str(sc.get("description") or f"Interactive visual simulations for {c_title}."),
                    "difficulty": diff,
                    "language": "java" if "oop" in c_slug else "python",
                    "tags": ["simulation", c_slug],
                    "order_index": c_order,
                    "free_preview_count": 3,
                    "is_published": True,
                },
            )
            safe_flush()
            courses.append(course)
            ex_list = []
            for e_idx, exp in enumerate(sc.get("experiments", []), start=1):
                sim_file = str(exp.get("path") or f"/simulations/{c_slug}/exp_{e_idx}.html")
                if not sim_file.startswith("/"):
                    sim_file = f"/simulations/{c_slug}/{sim_file}"
                raw_title = str(exp.get("title") or f"Simulation {e_idx}")
                clean_t = raw_title.split(" \u2014 ")[0].split(" - Virtual Lab")[0].strip()
                ex, _ = get_or_create(
                    PlatformExercise,
                    {"id": det_uuid("pex_sim", c_slug, e_idx)},
                    {
                        "course_id": course.id,
                        "title": clean_t,
                        "difficulty": "easy" if e_idx <= 3 else "medium",
                        "exercise_type": "simulation",
                        "order_index": int(exp.get("order_index") or e_idx),
                        "simulation_path": sim_file,
                        "starter_code": {},
                        "allowed_languages": [],
                        "test_cases": [],
                        "content_blocks": [],
                        "tags": ["simulation", c_slug],
                        "xp_reward": 20,
                    },
                )
                ex_list.append(ex)
            ex_by_course[course.id] = ex_list

    safe_flush()
    return courses, ex_by_course


def seed_phase2(ctx: dict[str, Any], fast: bool = False) -> dict[str, Any]:
    """Seed practice catalog, courses/simulations, and 6-month activity for 50 individual learners."""
    rng = det_rng("phase2_practice")
    max_probs = 60 if fast else 150
    problems = _load_problems_catalog(max_probs)
    plans = _seed_study_plans(problems)
    courses, ex_by_course = _seed_platform_courses_and_simulations()

    prob_by_slug = {p.slug: p for p in problems}
    easy_probs = [p for p in problems if p.difficulty == "Easy"]
    med_probs = [p for p in problems if p.difficulty == "Medium"]
    hard_probs = [p for p in problems if p.difficulty == "Hard"]

    # Map plan_id -> ordered list of slugs
    plan_slugs_map: dict[str, list[str]] = {}
    for pl in plans:
        secs = db.session.query(StudyPlanSection).filter_by(plan_id=pl.id).all()
        all_s: list[str] = []
        for s in secs:
            all_s.extend(s.problem_ids or [])
        plan_slugs_map[pl.id] = all_s

    cohort_cfg = {
        "power":    {"subs": (55, 85) if fast else (105, 145), "acc_rate": 0.62, "streak": (14, 42), "courses": (4, 6), "plans": (2, 3), "pg": (5, 8)},
        "steady":   {"subs": (22, 40) if fast else (42, 72),   "acc_rate": 0.52, "streak": (3, 12),  "courses": (2, 4), "plans": (1, 2), "pg": (2, 4)},
        "casual":   {"subs": (8, 16)  if fast else (12, 26),   "acc_rate": 0.38, "streak": (0, 0),   "courses": (1, 2), "plans": (0, 1), "pg": (0, 2)},
        "newcomer": {"subs": (2, 8)   if fast else (3, 10),    "acc_rate": 0.45, "streak": (1, 5),   "courses": (1, 1), "plans": (0, 1), "pg": (0, 1)},
    }
    languages = ["python", "cpp", "java", "js"]
    fail_verdicts = ["WrongAnswer", "WrongAnswer", "WrongAnswer", "TLE", "RE", "CE"]

    rating_entries: list[tuple[str, float, int, int, int, int, int]] = []
    cert_counter = 1001
    cert_tpl = ctx["cert_template"]
    superadmin = ctx["superadmin"]

    for entry in ctx["individuals"]:
        user = entry["user"]
        cohort = entry["cohort"]
        created_at = entry["created_at"]
        l_idx = entry["index"]
        cfg = cohort_cfg[cohort]

        # Active end date: casual learners tapered off in Oct-Nov 2026
        if cohort == "casual":
            active_end = datetime(2026, rng.choice([10, 11]), rng.randint(5, 25), 14, 0, 0)
            if active_end <= created_at:
                active_end = min(ANCHOR_NOW - timedelta(days=18), created_at + timedelta(days=20))
        else:
            active_end = ANCHOR_NOW - timedelta(hours=rng.randint(1, 36))

        n_subs = rng.randint(*cfg["subs"])
        solved_slugs: set[str] = set()
        solved_easy = 0
        solved_med = 0
        solved_hard = 0
        solve_dates: set[date] = set()
        total_xp = 0

        # Difficulty pool per cohort
        for s_i in range(n_subs):
            r = rng.random()
            if cohort == "power":
                pool = easy_probs if r < 0.35 else (med_probs if r < 0.80 else hard_probs)
            elif cohort == "steady":
                pool = easy_probs if r < 0.50 else (med_probs if r < 0.90 else hard_probs)
            elif cohort == "casual":
                pool = easy_probs if r < 0.75 else med_probs
            else:
                pool = easy_probs if r < 0.90 else med_probs
            if not pool:
                pool = problems
            prob = rng.choice(pool)
            is_acc = rng.random() < cfg["acc_rate"]
            status = "Accepted" if is_acc else rng.choice(fail_verdicts)
            lang = "python" if rng.random() < 0.62 else rng.choice(languages)
            sub_dt = dt_between(rng, created_at, active_end)
            xp_gain = 0
            if is_acc and prob.slug not in solved_slugs:
                solved_slugs.add(prob.slug)
                solve_dates.add(sub_dt.date())
                xp_gain = XP_TABLE.get(prob.difficulty, 10)
                total_xp += xp_gain
                if prob.difficulty == "Easy":
                    solved_easy += 1
                elif prob.difficulty == "Medium":
                    solved_med += 1
                else:
                    solved_hard += 1
            elif is_acc:
                solve_dates.add(sub_dt.date())

            get_or_create(
                PracticeSubmission,
                {"id": det_uuid("psub", user.id, s_i)},
                {
                    "student_id": user.id,
                    "problem_id": prob.id,
                    "language": lang,
                    "code": f"# Solution by {user.full_name} for {prob.slug}\ndef solve(x):\n    return x\n",
                    "status": status,
                    "passed": 10 if is_acc else rng.randint(1, 7),
                    "total": 10,
                    "time_ms": rng.randint(18, 240) if is_acc else rng.randint(120, 1950),
                    "memory_kb": rng.randint(14000, 48000),
                    "xp_earned": xp_gain,
                    "is_run": False,
                    "submitted_at": sub_dt,
                },
            )

        # Add a few run-only submissions (is_run=True) to validate filtering
        for r_i in range(rng.randint(2, 6)):
            prob = rng.choice(problems)
            get_or_create(
                PracticeSubmission,
                {"id": det_uuid("prun", user.id, r_i)},
                {
                    "student_id": user.id,
                    "problem_id": prob.id,
                    "language": "python",
                    "code": "# Quick scratch run\nprint('debug')\n",
                    "status": "Accepted",
                    "passed": 2,
                    "total": 2,
                    "time_ms": rng.randint(15, 90),
                    "memory_kb": 15200,
                    "xp_earned": 0,
                    "is_run": True,
                    "submitted_at": dt_between(rng, created_at, active_end),
                },
            )

        # Platform Courses & Simulations Progress
        n_courses = min(len(courses), rng.randint(*cfg["courses"]))
        chosen_courses = rng.sample(courses, k=n_courses) if n_courses > 0 else []
        for c_pos, course in enumerate(chosen_courses):
            c_exs = ex_by_course.get(course.id, [])
            if not c_exs:
                continue
            if cohort == "power" and c_pos < 3:
                solve_n = len(c_exs)
            elif cohort == "steady" and c_pos < 1:
                solve_n = len(c_exs)
            else:
                solve_n = max(1, int(len(c_exs) * rng.uniform(0.25, 0.75)))

            for e_pos, ex in enumerate(c_exs[:solve_n]):
                is_solved = (e_pos < solve_n - 1) or (solve_n == len(c_exs))
                p_dt = dt_between(rng, created_at, active_end)
                get_or_create(
                    PlatformProgress,
                    {"user_id": user.id, "exercise_id": ex.id},
                    {
                        "id": det_uuid("pprog", user.id, ex.id),
                        "course_id": course.id,
                        "status": "solved" if is_solved else "attempted",
                        "solved_at": p_dt if is_solved else None,
                        "created_at": p_dt,
                        "updated_at": p_dt,
                    },
                )
                if is_solved:
                    total_xp += ex.xp_reward or 20

            # Issue course certificate if 100% solved
            if solve_n == len(c_exs) and len(c_exs) > 0:
                code_str = f"NEX-2026-{cert_counter:04d}-{l_idx:04d}"
                cert_counter += 1
                get_or_create(
                    IssuedCertificate,
                    {"certificate_code": code_str},
                    {
                        "id": det_uuid("cert", code_str),
                        "user_id": user.id,
                        "institution_id": None,
                        "template_id": cert_tpl.id,
                        "issued_by_user_id": superadmin.id,
                        "course_title": course.title,
                        "track_type": "course",
                        "status": "active",
                        "recipient_name": user.full_name,
                        "issued_at": dt_between(rng, created_at + timedelta(days=7), active_end)
                        if (active_end - created_at).days > 8
                        else active_end,
                        "metadata_json": json.dumps({"course_slug": course.slug, "exercises_completed": len(c_exs)}),
                    },
                )

        # Study Plan Progress
        n_plans = rng.randint(*cfg["plans"])
        for p_pos, pl in enumerate(plans[:n_plans]):
            pl_slugs = plan_slugs_map.get(pl.id, [])
            overlap = [s for s in pl_slugs if s in solved_slugs]
            if cohort == "power" and p_pos == 0 and pl_slugs:
                overlap = list(pl_slugs)
            elif not overlap and pl_slugs:
                overlap = pl_slugs[: max(1, min(3, len(pl_slugs)))]
            completed = len(pl_slugs) > 0 and len(overlap) >= len(pl_slugs)
            get_or_create(
                StudyPlanProgress,
                {"student_id": user.id, "plan_id": pl.id},
                {
                    "id": det_uuid("sp_prog", user.id, pl.id),
                    "solved_slugs": overlap,
                    "completed_at": active_end - timedelta(days=rng.randint(2, 20)) if completed else None,
                    "badge_awarded": completed,
                },
            )
            if completed and pl.badge_id:
                get_or_create(
                    StudentBadge,
                    {"student_id": user.id, "badge_id": pl.badge_id},
                    {"id": det_uuid("sbadge", user.id, pl.badge_id), "earned_at": active_end},
                )
                code_str = f"NEX-PLAN-{cert_counter:04d}-{l_idx:04d}"
                cert_counter += 1
                get_or_create(
                    IssuedCertificate,
                    {"certificate_code": code_str},
                    {
                        "id": det_uuid("cert", code_str),
                        "user_id": user.id,
                        "institution_id": None,
                        "template_id": cert_tpl.id,
                        "issued_by_user_id": superadmin.id,
                        "course_title": pl.title,
                        "track_type": "study_plan",
                        "status": "active",
                        "recipient_name": user.full_name,
                        "issued_at": active_end - timedelta(days=rng.randint(1, 15)),
                        "metadata_json": json.dumps({"plan_slug": pl.slug, "problems_solved": len(overlap)}),
                    },
                )

        # StudentXP & Badges
        streak_days = rng.randint(*cfg["streak"])
        streak_last = (
            ANCHOR_DATE if streak_days > 0 else active_end.date()
        )
        lvl_num, lvl_name = _level_for_xp(total_xp)
        get_or_create(
            StudentXP,
            {"student_id": user.id},
            {
                "id": det_uuid("sxp", user.id),
                "total_xp": total_xp,
                "level": lvl_num,
                "level_name": lvl_name,
                "streak_days": streak_days,
                "streak_last_date": streak_last,
                "problems_solved": len(solved_slugs),
                "easy_solved": solved_easy,
                "medium_solved": solved_med,
                "hard_solved": solved_hard,
                "profile_public": cohort in ("power", "steady"),
                "profile_slug": f"learner-{l_idx:02d}",
            },
        )

        # Earned milestone badges
        earned_badges = []
        if len(solved_slugs) >= 1:
            earned_badges.append("first_solve")
        if streak_days >= 7:
            earned_badges.append("streak_7")
        if streak_days >= 30:
            earned_badges.append("streak_30")
        if solved_easy >= 10:
            earned_badges.append("easy_10")
        if solved_med >= 10:
            earned_badges.append("medium_10")
        if solved_hard >= 5:
            earned_badges.append("hard_5")
        if len(solved_slugs) >= 100:
            earned_badges.append("centurion")
        for b_id in earned_badges:
            get_or_create(
                StudentBadge,
                {"student_id": user.id, "badge_id": b_id},
                {"id": det_uuid("sbadge", user.id, b_id), "earned_at": active_end},
            )

        # Quest claims on actual solve dates (up to 6 recent claims)
        for q_date in sorted(solve_dates)[-6:]:
            q_key = f"daily_solve_1_{q_date.isoformat()}"
            get_or_create(
                StudentQuestClaim,
                {"student_id": user.id, "quest_key": q_key},
                {
                    "id": det_uuid("qclaim", user.id, q_key),
                    "quest_type": "daily",
                    "xp_awarded": 25,
                    "claimed_at": datetime(q_date.year, q_date.month, q_date.day, 18, 0, 0),
                },
            )

        # Rating computation (skip 0 solves)
        if len(solved_slugs) > 0:
            rating_val = round(
                800.0
                + solved_easy * 8.0
                + solved_med * 18.0
                + solved_hard * 35.0
                + streak_days * 3.5,
                2,
            )
            rating_entries.append(
                (user.id, rating_val, len(solved_slugs), solved_easy, solved_med, solved_hard, streak_days)
            )

        # Bookmarks & Collections
        if cohort in ("power", "steady"):
            for bm_i, prob in enumerate(rng.sample(problems, k=min(4, len(problems)))):
                get_or_create(
                    ProblemBookmark,
                    {"user_id": user.id, "problem_id": prob.id},
                    {
                        "id": det_uuid("pbm", user.id, prob.id),
                        "note": "Revisit optimal O(n) sliding window approach" if bm_i % 2 == 0 else None,
                    },
                )
            if l_idx <= 18:
                col, _ = get_or_create(
                    ProblemCollection,
                    {"id": det_uuid("pcol", user.id, "interview-set")},
                    {
                        "user_id": user.id,
                        "title": f"{user.full_name.split()[0]}'s Interview Revision List",
                        "description": "High-frequency DSA patterns curated over the past 6 months.",
                    },
                )
                safe_flush()
                for c_ord, prob in enumerate(rng.sample(problems, k=min(5, len(problems)))):
                    get_or_create(
                        CollectionItem,
                        {"collection_id": col.id, "problem_id": prob.id},
                        {"id": det_uuid("pcoli", col.id, prob.id), "order_index": c_ord},
                    )

        # Playground Sessions
        for pg_i in range(rng.randint(*cfg["pg"])):
            is_shared = (cohort == "power" and pg_i < 2) or (cohort == "steady" and pg_i == 0)
            share_slug = f"pg{l_idx:02d}s{pg_i}" if is_shared else None
            get_or_create(
                PlaygroundSession,
                {"id": det_uuid("pgsess", user.id, pg_i)},
                {
                    "user_id": user.id,
                    "title": f"Algorithm Sandbox #{pg_i + 1}",
                    "language": "python" if pg_i % 2 == 0 else "cpp",
                    "code": "def fib(n):\n    a, b = 0, 1\n    for _ in range(n):\n        a, b = b, a + b\n    return a\nprint(fib(10))\n",
                    "is_shared": is_shared,
                    "share_slug": share_slug,
                    "created_at": dt_between(rng, created_at, active_end),
                },
            )

        # Creator Studio (Personal Courses + Lessons + Revisions)
        if cohort == "power" or (cohort == "steady" and l_idx <= 16):
            pc_slug = f"personal-dsa-notes-{l_idx:02d}"
            is_pub = (cohort == "power") or (l_idx % 2 == 0)
            pc, _ = get_or_create(
                PersonalCourse,
                {"creator_user_id": user.id, "slug": pc_slug},
                {
                    "id": det_uuid("pcourse_priv", user.id, pc_slug),
                    "title": f"{user.full_name.split()[0]}'s Algorithm Playbook",
                    "description": "Private study notes, starter templates, and interactive checks.",
                    "objectives": ["Master two-pointer patterns", "Practice binary search invariants"],
                    "language": "python",
                    "visibility": "private",
                    "status": "published" if is_pub else "draft",
                    "published_version": 1 if is_pub else 0,
                    "created_at": created_at + timedelta(days=10),
                },
            )
            safe_flush()
            lesson_dicts = []
            l_specs = [
                (0, "Pattern Overview", "text", "## Sliding Window\nMaintain an invariant across `[l, r]`.", None, None, None, None),
                (1, "Subarray Sum Exercise", "code", None, "def max_subarray(nums):\n    pass\n", [{"input": "1 2 3", "expected": "6"}], None, None),
                (2, "Complexity Check", "quiz", None, None, None, [{"question": "Time complexity of binary search?", "options": ["O(1)", "O(log n)", "O(n)"], "answer": 1}], None),
            ]
            for ord_i, ltitle, ltype, md, scode, tcs, qqs, sim_p in l_specs:
                les, _ = get_or_create(
                    PersonalCourseLesson,
                    {"id": det_uuid("pcl", pc.id, ord_i)},
                    {
                        "course_id": pc.id,
                        "order_index": ord_i,
                        "title": ltitle,
                        "lesson_type": ltype,
                        "content_markdown": md,
                        "starter_code": scode,
                        "test_cases": tcs,
                        "quiz_questions": qqs,
                        "simulation_path": sim_p,
                    },
                )
                lesson_dicts.append({"title": ltitle, "lesson_type": ltype, "order_index": ord_i})
            if is_pub:
                get_or_create(
                    PersonalCourseRevision,
                    {"course_id": pc.id, "version_number": 1},
                    {
                        "id": det_uuid("pcrev", pc.id, 1),
                        "snapshot_json": {
                            "course_id": pc.id,
                            "title": pc.title,
                            "slug": pc.slug,
                            "visibility": "private",
                            "version_number": 1,
                            "published_at": active_end.isoformat() + "Z",
                            "lessons": lesson_dicts,
                        },
                        "published_at": active_end - timedelta(days=5),
                    },
                )

    safe_flush()

    # Global Platform Ratings + Monthly/Weekly Rating Periods
    rating_entries.sort(key=lambda x: x[1], reverse=True)
    total_rated = len(rating_entries)
    for rank_pos, (uid, r_val, p_sol, e_sol, m_sol, h_sol, s_days) in enumerate(rating_entries, start=1):
        pct = round(100.0 * (total_rated - rank_pos + 1) / max(1, total_rated), 1)
        get_or_create(
            PlatformRating,
            {"student_id": uid},
            {
                "rating": r_val,
                "global_rank": rank_pos,
                "global_percentile": pct,
                "problems_solved": p_sol,
                "easy_solved": e_sol,
                "medium_solved": m_sol,
                "hard_solved": h_sol,
                "streak_days": s_days,
            },
            update_existing=True,
        )
        # 6 monthly rating periods (2026-07 .. 2026-12)
        for m_i, m_key in enumerate(["2026-07", "2026-08", "2026-09", "2026-10", "2026-11", "2026-12"]):
            scale = 0.55 + 0.09 * m_i
            get_or_create(
                PlatformRatingPeriod,
                {"student_id": uid, "period_type": "monthly", "period_key": m_key},
                {
                    "id": det_uuid("prp", uid, "monthly", m_key),
                    "rating": round(r_val * scale, 2),
                    "rank_pos": rank_pos,
                },
            )
        # Recent 4 weekly periods (2026-W49 .. 2026-W52)
        for w_i, w_key in enumerate(["2026-W49", "2026-W50", "2026-W51", "2026-W52"]):
            scale = 0.91 + 0.03 * w_i
            get_or_create(
                PlatformRatingPeriod,
                {"student_id": uid, "period_type": "weekly", "period_key": w_key},
                {
                    "id": det_uuid("prp", uid, "weekly", w_key),
                    "rating": round(r_val * scale, 2),
                    "rank_pos": rank_pos,
                },
            )

    # Coding Contests (2 past + 1 live/upcoming) — problem_ids store Problem UUIDs!
    contest_specs = [
        ("NexLab Monsoon Open #1", datetime(2026, 8, 16, 10, 0, 0), datetime(2026, 8, 16, 12, 0, 0), problems[:4]),
        ("NexLab Autumn Algorithm Cup", datetime(2026, 10, 25, 10, 0, 0), datetime(2026, 10, 25, 12, 0, 0), problems[4:8]),
        ("NexLab Year-End Grand Prix", ANCHOR_NOW - timedelta(hours=1), ANCHOR_NOW + timedelta(hours=3), problems[8:12]),
    ]
    for c_idx, (ctitle, c_start, c_end, c_probs) in enumerate(contest_specs):
        contest, _ = get_or_create(
            CodingContest,
            {"id": det_uuid("contest", c_idx)},
            {
                "title": ctitle,
                "description": f"Timed 4-problem algorithmic challenge: {ctitle}.",
                "starts_at": c_start,
                "ends_at": c_end,
                "created_by": superadmin.id,
                "problem_ids": [p.id for p in c_probs],
            },
        )
        safe_flush()
        for entry in ctx["individuals"][:20]:
            u = entry["user"]
            solved_c = [p.slug for p in c_probs[: rng.randint(1, 4)]]
            get_or_create(
                ContestParticipant,
                {"contest_id": contest.id, "user_id": u.id},
                {
                    "id": det_uuid("cpart", contest.id, u.id),
                    "score": len(solved_c) * 100 + rng.randint(0, 45),
                    "solved_slugs": solved_c,
                },
            )

    # Course Notes & Discussions + Upvotes
    if courses:
        for i, entry in enumerate(ctx["individuals"][:15]):
            u = entry["user"]
            course = courses[i % len(courses)]
            get_or_create(
                CourseNote,
                {"id": det_uuid("cnote", u.id, course.id)},
                {
                    "user_id": u.id,
                    "course_id": course.id,
                    "title": f"Key Takeaways — {course.title[:40]}",
                    "content": "Focus on edge cases: empty input, single element, and large constraints.",
                    "created_at": dt_between(rng, entry["created_at"], ANCHOR_NOW),
                },
            )
        for d_i in range(12):
            author = ctx["individuals"][d_i]["user"]
            course = courses[d_i % len(courses)]
            disc, _ = get_or_create(
                CourseDiscussion,
                {"id": det_uuid("cdisc", d_i)},
                {
                    "course_id": course.id,
                    "user_id": author.id,
                    "title": f"Question on time complexity in {course.title[:35]}",
                    "body": "Can we optimize the inner loop from O(n^2) to O(n log n) using a heap?",
                    "tag": "Question" if d_i % 2 == 0 else "Tip",
                    "upvotes": 3,
                    "created_at": ANCHOR_NOW - timedelta(days=d_i * 10 + 2),
                },
            )
            safe_flush()
            replier = ctx["individuals"][(d_i + 1) % 20]["user"]
            get_or_create(
                CourseDiscussion,
                {"id": det_uuid("cdisc_reply", d_i)},
                {
                    "course_id": course.id,
                    "user_id": replier.id,
                    "parent_id": disc.id,
                    "body": "Yes! Maintaining a min-heap of size k brings it down to O(n log k).",
                    "tag": "Answer",
                    "upvotes": 2,
                    "created_at": ANCHOR_NOW - timedelta(days=d_i * 10 + 1),
                },
            )
            for uv_i in range(3):
                voter = ctx["individuals"][(d_i + uv_i + 2) % 30]["user"]
                get_or_create(
                    CourseDiscussionUpvote,
                    {"discussion_id": disc.id, "user_id": voter.id},
                    {
                        "id": det_uuid("cdisc_uv", disc.id, voter.id),
                        "created_at": ANCHOR_NOW - timedelta(days=d_i * 10),
                    },
                )

    safe_flush()
    ctx["problems"] = problems
    ctx["study_plans"] = plans
    ctx["platform_courses"] = courses
    return ctx


# ============================================================================
# PHASE 3: LABS, 6-MONTH SESSIONS, SUBMISSIONS, GRADES & EXAMS
# ============================================================================

"""
Phase 3: Institutional Labs, Experiments, Pre-Lab Content, Checkpoints,
6-Month Lab Sessions (Ended, Live Active, Scheduled), Attendance, Submissions,
Grading, Vivas, Proctored Exams, Proctor Events, Feedback, Plagiarism & Mastery.
"""


import json
from datetime import date, datetime, timedelta
from typing import Any

from app.extensions import db
from app.models.conductor import (
    ChatMessage,
    Checkpoint,
    CheckpointProgress,
    InstructorSettings,
    LivePageState,
    ProctorPolicy,
    Report,
    SessionModeTransition,
    TestCaseResult,
)
from app.models.enhancements import SessionPoll
from app.models.exam import Exam, ExamAttempt, ExamQuestion
from app.models.experiment import (
    ContentModule,
    ContentPage,
    ContentProgress,
    Experiment,
    QuizQuestion,
    TestCase,
)
from app.models.feedback import (
    PlagiarismFlag,
    SessionFeedback,
    SessionFeedbackReceipt,
    SessionFeedbackUpvote,
)
from app.models.grading import (
    Grade,
    HintLog,
    InlineComment,
    VivaAnswer,
    VivaSession,
)
from app.models.knowledge import (
    ConceptMastery,
    ConceptPrereq,
    ExperimentConcept,
    FocusScore,
    StudentRanking,
)
from app.models.planner import RecurringPlan
from app.models.proctor_event import ProctorEvent
from app.models.session import LabSession, SessionAttendance
from app.models.submission import CodeAttempt, CodeVersion


EXPERIMENT_TEMPLATES = [
    ("Array & Pointer Manipulation", ["arrays", "pointers"], 1),
    ("Stack & Queue Implementation", ["stacks", "queues"], 2),
    ("Binary Search Trees & Traversals", ["trees", "recursion"], 2),
    ("Graph Shortest Paths (Dijkstra)", ["graphs", "greedy"], 3),
    ("Dynamic Programming & Memoization", ["dp", "recursion"], 4),
]

CONCEPT_PREREQS = [
    ("stacks", "arrays"),
    ("queues", "arrays"),
    ("trees", "recursion"),
    ("graphs", "queues"),
    ("dp", "recursion"),
]


def seed_phase3(ctx: dict[str, Any], fast: bool = False) -> dict[str, Any]:
    """Seed institutional experiments, 6-month sessions, submissions, grades, exams, and ML signals."""
    rng = det_rng("phase3_labs_exams")
    ctx["experiments"] = {}     # inst_id -> list[Experiment]
    ctx["lab_sessions"] = {}    # inst_id -> list[LabSession]
    ctx["exams"] = {}           # inst_id -> list[Exam]

    num_exps_per_subj = 3 if fast else 4
    past_sessions_per_ss = 4 if fast else 6  # >= 4 guarantees MIN_ATT_SESSIONS=3 is always satisfied!

    for inst in ctx["institutions"]:
        inst_id = inst.id
        inst_code = inst.code
        inst_exps: list[Experiment] = []
        inst_sessions: list[LabSession] = []
        inst_exams: list[Exam] = []
        inst_instructors = ctx["instructors"][inst_id]
        inst_subjects = ctx["subjects"][inst_id]
        inst_ss_list = ctx["section_subjects"][inst_id]

        # 1. Instructor Settings (1 per instructor)
        for instr in inst_instructors:
            get_or_create(
                InstructorSettings,
                {"instructor_id": instr.id},
                {
                    "institution_id": inst_id,
                    "default_proctor_policy": {
                        "lockdown_fullscreen": True,
                        "block_copy_paste": True,
                        "block_tab_switch": True,
                        "plagiarism_scan": True,
                        "focus_ml": True,
                        "webcam_required": False,
                    },
                    "default_rubric": {
                        "test_cases": 50,
                        "lab_report": 20,
                        "code_quality": 10,
                        "viva": 10,
                        "quiz": 10,
                    },
                    "notification_prefs": ["at_risk", "integrity", "submissions"],
                    "notification_delivery": {
                        "notify_at_risk_new": True,
                        "notify_at_risk_recovered": True,
                        "notify_integrity_violations": True,
                        "show_at_risk_in_roster": True,
                        "include_suggested_actions": True,
                        "persist_notifications": True,
                    },
                },
            )

        # 2. Recurring Plans (2 per institution: 1 active, 1 paused/draft)
        for rp_idx, (rp_name, rp_status, days_list) in enumerate([
            (f"{inst_code} Fall-Winter Lab Schedule", "active", ["Mon", "Wed", "Fri"]),
            (f"{inst_code} Remedial & Catch-Up Track", "paused", ["Sat"]),
        ]):
            get_or_create(
                RecurringPlan,
                {"id": det_uuid("rplan", inst_code, rp_idx)},
                {
                    "institution_id": inst_id,
                    "department_id": ctx["departments"][inst_id][0].id,
                    "batch_id": ctx["batches"][inst_id][0].id,
                    "academic_year_id": ctx["academic_years"][inst_id].id,
                    "instructor_id": inst_instructors[rp_idx % len(inst_instructors)].id,
                    "name": rp_name,
                    "start_date": date(2026, 7, 1),
                    "end_date": date(2026, 12, 30),
                    "status": rp_status,
                    "sections_json": json.dumps(["A", "B"]),
                    "subjects_json": json.dumps([
                        {"id": s.id, "name": s.name, "code": s.code} for s in inst_subjects[:2]
                    ]),
                    "schedule_days_json": json.dumps(days_list),
                    "start_time": "09:30" if rp_idx == 0 else "14:00",
                    "duration_minutes": 90,
                },
            )

        # 3. Experiments, Content Pages/Modules, Quiz Questions, Test Cases, Checkpoints, Concepts
        exps_by_subj: dict[str, list[Experiment]] = {}
        tcs_by_exp: dict[str, list[TestCase]] = {}
        pages_by_exp: dict[str, list[ContentPage]] = {}
        mods_by_exp: dict[str, list[ContentModule]] = {}
        cps_by_exp: dict[str, list[Checkpoint]] = {}

        for s_idx, subj in enumerate(inst_subjects):
            exps_by_subj[subj.id] = []
            # Concept prereqs for subject
            for conc, req in CONCEPT_PREREQS:
                get_or_create(
                    ConceptPrereq,
                    {"concept": conc, "requires_concept": req, "subject_id": subj.id},
                    {"id": det_uuid("cprereq", subj.id, conc, req)},
                )

            owner_instr = inst_instructors[s_idx % len(inst_instructors)]
            for e_num in range(1, num_exps_per_subj + 1):
                tpl_title, c_tags, diff_lvl = EXPERIMENT_TEMPLATES[(e_num - 1) % len(EXPERIMENT_TEMPLATES)]
                exp, _ = get_or_create(
                    Experiment,
                    {"id": det_uuid("exp", inst_code, subj.code, e_num)},
                    {
                        "institution_id": inst_id,
                        "subject_id": subj.id,
                        "instructor_id": owner_instr.id,
                        "exp_number": e_num,
                        "title": f"Lab {e_num}: {tpl_title}",
                        "aim": f"Implement and analyze {tpl_title.lower()} for {subj.name}.",
                        "problem_statement": f"Write, test, and benchmark a clean solution for {tpl_title} in {subj.name}.",
                        "experiment_type": "coding",
                        "delivery_mode": "lab",
                        "difficulty_level": diff_lvl,
                        "concept_tags": c_tags,
                        "allowed_languages": ["python", "cpp", "java"],
                        "rubric_test_cases": 50,
                        "rubric_lab_report": 20,
                        "rubric_code_quality": 10,
                        "rubric_viva": 10,
                        "rubric_quiz": 10,
                        "is_published": True,
                        "allow_ai_hints": True,
                        "enable_viva": (e_num <= 2),
                        "created_at": WINDOW_START + timedelta(days=e_num * 5),
                    },
                )
                safe_flush()
                inst_exps.append(exp)
                exps_by_subj[subj.id].append(exp)

                # Experiment concepts
                for conc in c_tags:
                    get_or_create(
                        ExperimentConcept,
                        {"experiment_id": exp.id, "concept": conc},
                        {"id": det_uuid("exp_conc", exp.id, conc)},
                    )

                # Proctor Policy
                get_or_create(
                    ProctorPolicy,
                    {"id": det_uuid("ppol", exp.id)},
                    {
                        "experiment_id": exp.id,
                        "lockdown_fullscreen": True,
                        "block_copy_paste": True,
                        "block_tab_switch": True,
                        "plagiarism_scan": True,
                        "focus_ml": True,
                        "webcam_required": False,
                    },
                )

                # 2 Content Pages + 3 Content Modules (markdown, quiz, assign)
                exp_pages: list[ContentPage] = []
                for p_i, p_title in enumerate(["Pre-Lab Briefing & Theory", "Implementation & Verification"]):
                    cp, _ = get_or_create(
                        ContentPage,
                        {"id": det_uuid("cpage", exp.id, p_i)},
                        {
                            "experiment_id": exp.id,
                            "title": p_title,
                            "display_order": p_i,
                            "is_live": True,
                        },
                    )
                    exp_pages.append(cp)
                pages_by_exp[exp.id] = exp_pages
                safe_flush()

                mod_md, _ = get_or_create(
                    ContentModule,
                    {"id": det_uuid("cmod", exp.id, "md")},
                    {
                        "experiment_id": exp.id,
                        "page_id": exp_pages[0].id,
                        "module_type": "markdown",
                        "title": "Conceptual Overview",
                        "display_order": 0,
                        "content_data": {"html": f"<h3>{exp.title}</h3><p>Review invariants before coding.</p>"},
                    },
                )
                mod_quiz, _ = get_or_create(
                    ContentModule,
                    {"id": det_uuid("cmod", exp.id, "quiz")},
                    {
                        "experiment_id": exp.id,
                        "page_id": exp_pages[0].id,
                        "module_type": "quiz",
                        "title": "Pre-Lab Readiness Quiz",
                        "display_order": 1,
                        "content_data": {"pass_threshold": 60, "max_attempts": 3, "cooldown_minutes": 0, "shuffle": True},
                    },
                )
                mod_assign, _ = get_or_create(
                    ContentModule,
                    {"id": det_uuid("cmod", exp.id, "assign")},
                    {
                        "experiment_id": exp.id,
                        "page_id": exp_pages[1].id,
                        "module_type": "assign",
                        "title": "Coding Assignment",
                        "display_order": 2,
                        "content_data": {"instructions": "Pass all visible and hidden test cases."},
                    },
                )
                mods_by_exp[exp.id] = [mod_md, mod_quiz, mod_assign]
                safe_flush()

                # Quiz Questions (2 per quiz module)
                for q_i in range(2):
                    get_or_create(
                        QuizQuestion,
                        {"id": det_uuid("qq", mod_quiz.id, q_i)},
                        {
                            "module_id": mod_quiz.id,
                            "question_text": f"What is the worst-case time complexity for {c_tags[0]} operation #{q_i + 1}?",
                            "options": ["O(1)", "O(log n)", "O(n)", "O(n^2)"],
                            "correct_answer": "B" if q_i == 0 else "C",
                        },
                    )

                # Test Cases (4 per experiment: 2 visible, 2 hidden)
                exp_tcs: list[TestCase] = []
                for tc_i in range(4):
                    tc, _ = get_or_create(
                        TestCase,
                        {"id": det_uuid("tc", exp.id, tc_i)},
                        {
                            "experiment_id": exp.id,
                            "input_data": f"{tc_i + 1} 2 3 4",
                            "expected_output": f"{(tc_i + 1) * 10}",
                            "is_hidden": (tc_i >= 2),
                            "points_weight": 25,
                            "description": f"Case {tc_i + 1} ({'hidden' if tc_i >= 2 else 'sample'})",
                        },
                    )
                    exp_tcs.append(tc)
                tcs_by_exp[exp.id] = exp_tcs
                safe_flush()

                # 2 Checkpoints per experiment
                exp_cps: list[Checkpoint] = []
                for cp_i, cp_title in enumerate(["Core Structure Compiles", "All Edge Cases Pass"]):
                    chk, _ = get_or_create(
                        Checkpoint,
                        {"id": det_uuid("chk", exp.id, cp_i)},
                        {
                            "experiment_id": exp.id,
                            "page_id": exp_pages[min(cp_i, len(exp_pages) - 1)].id,
                            "order": cp_i,
                            "title": cp_title,
                            "test_case_ids": [exp_tcs[cp_i * 2].id, exp_tcs[cp_i * 2 + 1].id],
                            "weight": 50,
                            "is_gated": (cp_i == 0),
                        },
                    )
                    exp_cps.append(chk)
                cps_by_exp[exp.id] = exp_cps
        safe_flush()

        # 4. Lab Sessions across 6 Months + Attendance, Submissions, Grades, Feedback, Focus
        live_session_created = False
        for ss_idx, ss in enumerate(inst_ss_list):
            sec_students = ctx["section_students"].get(ss.section_id, [])
            subj_exps = exps_by_subj.get(ss.subject_id, [])
            if not subj_exps:
                continue

            # Past ended sessions spread across Jul-Dec 2026
            for sess_i in range(past_sessions_per_ss):
                exp = subj_exps[sess_i % len(subj_exps)]
                # Spread from 168 days ago up to 4 days ago (ensures recent 7d attempts for nudges!)
                days_ago = max(3, int(165 - sess_i * (160 / max(1, past_sessions_per_ss - 1))))
                sched_dt = ANCHOR_NOW - timedelta(days=days_ago, hours=4)
                sess, _ = get_or_create(
                    LabSession,
                    {"id": det_uuid("lsess", ss.id, "ended", sess_i)},
                    {
                        "institution_id": inst_id,
                        "section_subject_id": ss.id,
                        "experiment_id": exp.id,
                        "title": exp.title,
                        "scheduled_at": sched_dt,
                        "started_at": sched_dt + timedelta(minutes=2),
                        "ended_at": sched_dt + timedelta(minutes=88),
                        "duration_minutes": 90,
                        "status": "ended",
                        "current_mode": "ended",
                        "focus_ml_enabled": True,
                        "lockdown_enabled": True,
                    },
                )
                safe_flush()
                inst_sessions.append(sess)

                # Mode transitions (legal chain: briefing -> working -> debrief -> ended)
                for m_i, (f_mode, t_mode, mins) in enumerate([
                    (None, "briefing", 0),
                    ("briefing", "working", 10),
                    ("working", "debrief", 75),
                    ("debrief", "ended", 88),
                ]):
                    get_or_create(
                        SessionModeTransition,
                        {"id": det_uuid("smt", sess.id, m_i)},
                        {
                            "session_id": sess.id,
                            "from_mode": f_mode,
                            "to_mode": t_mode,
                            "actor_id": ss.instructor_id,
                            "at": sched_dt + timedelta(minutes=mins),
                        },
                    )

                # Session Poll
                poll_responses = {st.id: rng.randint(0, 3) for st in sec_students}
                get_or_create(
                    SessionPoll,
                    {"id": det_uuid("spoll", sess.id)},
                    {
                        "session_id": sess.id,
                        "created_by": ss.instructor_id,
                        "question": f"How confident are you with {exp.concept_tags[0]} after today's lab?",
                        "options": ["Very confident", "Mostly clear", "Need practice", "Stuck"],
                        "responses": poll_responses,
                        "is_open": False,
                        "created_at": sched_dt + timedelta(minutes=70),
                    },
                )

                # Per-student attendance, submissions, grades, focus, feedback
                exp_tcs = tcs_by_exp[exp.id]
                exp_cps = cps_by_exp[exp.id]
                exp_mods = mods_by_exp[exp.id]

                for st_pos, st in enumerate(sec_students):
                    # Ensure strong attendance coverage (>= 85% non-absent) so MIN_ATT_SESSIONS=3 passes
                    att_roll = rng.random()
                    att_status = (
                        "present" if att_roll < 0.72
                        else ("late" if att_roll < 0.84
                        else ("partial" if att_roll < 0.90
                        else ("inactive_present" if att_roll < 0.94 else "absent")))
                    )
                    if sess_i < 3 and att_status == "absent":
                        att_status = "present"

                    get_or_create(
                        SessionAttendance,
                        {"session_id": sess.id, "student_id": st.id},
                        {
                            "status": att_status,
                            "joined_at": None if att_status == "absent" else sched_dt + timedelta(minutes=2 if att_status == "present" else 12),
                            "left_at": None if att_status == "absent" else sched_dt + timedelta(minutes=86),
                            "total_time_seconds": 0 if att_status == "absent" else rng.randint(3600, 5100),
                            "reconnect_count": rng.randint(0, 2),
                            "is_active_participant": att_status in ("present", "late"),
                            "feedback_submitted": (att_status != "absent" and st_pos % 2 == 0),
                        },
                    )
                    if att_status == "absent":
                        continue

                    # Content progress on pre-lab modules
                    for mod in exp_mods:
                        get_or_create(
                            ContentProgress,
                            {"student_id": st.id, "module_id": mod.id},
                            {
                                "completed": True,
                                "score": float(rng.randint(65, 100)) if mod.module_type == "quiz" else None,
                                "attempts": 1,
                                "completed_at": sched_dt - timedelta(hours=2),
                            },
                        )

                    # FocusScore
                    focus_val = float(round(rng.uniform(58.0, 96.0), 1))
                    get_or_create(
                        FocusScore,
                        {"id": det_uuid("focus", sess.id, st.id)},
                        {
                            "student_id": st.id,
                            "session_id": sess.id,
                            "focus_score": focus_val,
                            "signals": {
                                "tab_switches_per_min": round(rng.uniform(0.0, 0.8), 2),
                                "idle_seconds": rng.randint(15, 240),
                                "typing_speed_wpm": rng.randint(25, 65),
                                "backspace_ratio": round(rng.uniform(0.05, 0.22), 2),
                                "copy_paste_count": rng.randint(0, 3),
                                "window_focus_ratio": round(focus_val / 100.0, 2),
                            },
                            "recorded_at": sched_dt + timedelta(minutes=85),
                        },
                    )

                    # CodeVersion + CodeAttempt (make most recent session have ~35% failures for instructor nudge!)
                    is_recent = days_ago <= 6
                    # Student skill tier based on st_pos
                    base_skill = 90.0 if st_pos % 4 == 0 else (76.0 if st_pos % 4 in (1, 2) else 52.0)
                    compile_ok = not (is_recent and st_pos % 3 == 0)
                    passed_n = 4 if (compile_ok and base_skill >= 80) else (3 if compile_ok and base_skill >= 65 else (2 if compile_ok else 0))
                    w_score = float(round(passed_n * 25.0, 1))
                    sub_dt = sched_dt + timedelta(minutes=rng.randint(35, 80))

                    get_or_create(
                        CodeVersion,
                        {"id": det_uuid("cver", sess.id, st.id, 1)},
                        {
                            "student_id": st.id,
                            "experiment_id": exp.id,
                            "session_id": sess.id,
                            "version_number": 1,
                            "save_type": "on_submit",
                            "is_full_snapshot": True,
                            "files": {"main.py": f"# {exp.title}\ndef solve(arr):\n    return sum(arr)\n"},
                            "saved_at": sub_dt,
                        },
                    )

                    attempt, _ = get_or_create(
                        CodeAttempt,
                        {"id": det_uuid("catt", sess.id, st.id, 1)},
                        {
                            "student_id": st.id,
                            "experiment_id": exp.id,
                            "session_id": sess.id,
                            "attempt_number": 1,
                            "language": "python",
                            "files": {"main.py": f"# {exp.title}\ndef solve(arr):\n    return sum(arr)\n"},
                            "compile_status": "success" if compile_ok else "runtime_error",
                            "test_cases_passed": passed_n,
                            "test_cases_total": 4,
                            "weighted_score": w_score,
                            "is_final_submission": True,
                            "loc": rng.randint(24, 95),
                            "cyclomatic_complexity": rng.randint(2, 9),
                            "quality_grade": "A" if base_skill >= 85 else ("B" if base_skill >= 70 else "C"),
                            "submitted_at": sub_dt,
                        },
                    )
                    safe_flush()

                    # TestCaseResults
                    for tc_pos, tc in enumerate(exp_tcs):
                        get_or_create(
                            TestCaseResult,
                            {"id": det_uuid("tcr", attempt.id, tc.id)},
                            {
                                "attempt_id": attempt.id,
                                "test_case_id": tc.id,
                                "passed": tc_pos < passed_n,
                                "execution_time_ms": rng.randint(12, 180),
                                "output": tc.expected_output if tc_pos < passed_n else "Mismatch",
                            },
                        )

                    # CheckpointProgress
                    for cp_pos, chk in enumerate(exp_cps):
                        get_or_create(
                            CheckpointProgress,
                            {"session_id": sess.id, "student_id": st.id, "checkpoint_id": chk.id},
                            {
                                "id": det_uuid("cpprog", sess.id, st.id, chk.id),
                                "status": "verified" if (cp_pos == 0 or passed_n >= 3) else "failed",
                                "attempts": rng.randint(1, 3),
                            },
                        )

                    # HintLogs for struggling students
                    hint_ded = 0.0
                    if base_skill < 70:
                        get_or_create(
                            HintLog,
                            {"id": det_uuid("hlog", sess.id, st.id)},
                            {
                                "student_id": st.id,
                                "experiment_id": exp.id,
                                "session_id": sess.id,
                                "hint_level": 1,
                                "prompt_sent": "Why is my solution failing on boundary test cases?",
                                "response_received": "Check your base case and boundary indices before recursing.",
                                "is_fallback": False,
                                "created_at": sub_dt - timedelta(minutes=12),
                            },
                        )
                        hint_ded = 2.0

                    # Grade (leave 2 recent ones ungraded/final_grade=None for Grading Hub & nudges)
                    leave_ungraded = (is_recent and st_pos == 0 and ss_idx == 0)
                    manual_g = None if leave_ungraded else float(round(min(100.0, max(35.0, base_skill + rng.uniform(-8, 8))), 1))
                    cq_g = float(round(min(100.0, max(50.0, base_skill + rng.uniform(-5, 10))), 1))
                    viva_g = None if leave_ungraded else float(round(min(100.0, max(40.0, base_skill + rng.uniform(-10, 10))), 1))
                    quiz_g = float(rng.randint(60, 100))
                    final_g = (
                        None
                        if leave_ungraded
                        else float(round(max(0.0, min(100.0, 0.5 * w_score + 0.2 * manual_g + 0.1 * cq_g + 0.1 * viva_g + 0.1 * quiz_g - hint_ded)), 1))
                    )
                    grade, _ = get_or_create(
                        Grade,
                        {"id": det_uuid("grade", sess.id, st.id)},
                        {
                            "student_id": st.id,
                            "experiment_id": exp.id,
                            "session_id": sess.id,
                            "graded_by": None if leave_ungraded else ss.instructor_id,
                            "auto_grade": w_score,
                            "manual_grade": manual_g,
                            "code_quality_grade": cq_g,
                            "viva_grade": viva_g,
                            "quiz_grade": quiz_g,
                            "hint_deduction": hint_ded,
                            "final_grade": final_g,
                            "assessed_components": {
                                "test_cases": True,
                                "lab_report": not leave_ungraded,
                                "code_quality": True,
                                "viva": not leave_ungraded,
                                "quiz": True,
                            },
                            "overridden_components": [],
                            "source_attempt_id": attempt.id,
                            "manual_feedback": None if leave_ungraded else "Solid structure; keep edge-case validation concise.",
                            "is_locked": (not leave_ungraded and days_ago > 20),
                            "created_at": sub_dt + timedelta(hours=3),
                        },
                    )
                    safe_flush()

                    # Inline comment on ~35% of graded finals
                    if not leave_ungraded and st_pos % 3 == 0:
                        get_or_create(
                            InlineComment,
                            {"id": det_uuid("icom", grade.id)},
                            {
                                "grade_id": grade.id,
                                "file_name": "main.py",
                                "line_number": 3,
                                "comment": "Good clean helper function; consider guarding against empty arrays.",
                            },
                        )

                    # Viva Session + Answer on exp_number == 1
                    if exp.exp_number == 1 and st_pos < 4 and not leave_ungraded:
                        vs, _ = get_or_create(
                            VivaSession,
                            {"id": det_uuid("viva", sess.id, st.id)},
                            {
                                "student_id": st.id,
                                "experiment_id": exp.id,
                                "grade_id": grade.id,
                                "status": "completed",
                                "questions": [{"q": "Explain the space complexity of your approach.", "score": 8, "manual_feedback": "Clear explanation."}],
                                "created_at": sub_dt + timedelta(hours=1),
                            },
                        )
                        safe_flush()
                        get_or_create(
                            VivaAnswer,
                            {"id": det_uuid("vans", vs.id, 0)},
                            {
                                "viva_session_id": vs.id,
                                "question_index": 0,
                                "answer_text": "Auxiliary space is O(n) for the auxiliary buffer.",
                                "score": 8.0,
                            },
                        )

                    # Anonymous SessionFeedback + Receipt + Upvote (for half of attendees)
                    if st_pos % 2 == 0:
                        fb, _ = get_or_create(
                            SessionFeedback,
                            {"id": det_uuid("sfb", sess.id, st_pos)},
                            {
                                "session_id": sess.id,
                                "institution_id": inst_id,
                                "experiment_clarity": rng.randint(4, 5),
                                "session_pacing": rng.randint(3, 5),
                                "ai_hint_helpfulness": rng.randint(4, 5),
                                "overall_rating": rng.randint(4, 5),
                                "comment": "Great live walkthrough and helpful test cases." if st_pos % 4 == 0 else None,
                                "helpful_count": 1 if st_pos == 0 else 0,
                                "submitted_at": sched_dt + timedelta(minutes=90),
                            },
                        )
                        get_or_create(
                            SessionFeedbackReceipt,
                            {"session_id": sess.id, "student_id": st.id},
                            {"submitted_at": sched_dt + timedelta(minutes=90)},
                        )
                        if st_pos == 0:
                            safe_flush()
                            get_or_create(
                                SessionFeedbackUpvote,
                                {"feedback_id": fb.id, "user_id": ss.instructor_id},
                                {
                                    "id": det_uuid("sfbuv", fb.id, ss.instructor_id),
                                    "created_at": sched_dt + timedelta(hours=2),
                                },
                            )

                # Plagiarism flag on 1 pair per institution per early session
                if sess_i == 1 and len(sec_students) >= 2 and ss_idx < 2:
                    get_or_create(
                        PlagiarismFlag,
                        {"id": det_uuid("plag", sess.id)},
                        {
                            "institution_id": inst_id,
                            "experiment_id": exp.id,
                            "session_id": sess.id,
                            "student_a_id": sec_students[0].id,
                            "student_b_id": sec_students[1].id,
                            "similarity_pct": float(round(rng.uniform(86.5, 96.2), 1)),
                            "status": "pending" if ss_idx == 0 else "cleared",
                            "reviewed_by": None if ss_idx == 0 else ss.instructor_id,
                        },
                    )

            # 1 Live Active Session per Institution on ANCHOR_NOW (2026-12-27)
            if not live_session_created:
                live_session_created = True
                exp = subj_exps[-1]
                live_sess, _ = get_or_create(
                    LabSession,
                    {"id": det_uuid("lsess", inst_code, "live")},
                    {
                        "institution_id": inst_id,
                        "section_subject_id": ss.id,
                        "experiment_id": exp.id,
                        "title": exp.title,
                        "scheduled_at": ANCHOR_NOW - timedelta(minutes=25),
                        "started_at": ANCHOR_NOW - timedelta(minutes=22),
                        "duration_minutes": 90,
                        "status": "active",
                        "current_mode": "working",
                        "jitsi_room_name": f"nexlab-{inst_code.lower()}-live-01",
                        "focus_ml_enabled": True,
                        "lockdown_enabled": True,
                    },
                )
                safe_flush()
                exp_pages = pages_by_exp[exp.id]
                lps, _ = get_or_create(
                    LivePageState,
                    {"session_id": live_sess.id},
                    {
                        "id": det_uuid("lps", live_sess.id),
                        "current_page_id": exp_pages[1].id,
                        "launched_page_ids": [p.id for p in exp_pages],
                        "updated_by": ss.instructor_id,
                    },
                )
                safe_flush()
                live_sess.live_page_state_id = lps.id
                inst_sessions.append(live_sess)

                # Live Chat Messages (broadcast + 1:1)
                get_or_create(
                    ChatMessage,
                    {"id": det_uuid("chat", live_sess.id, 0)},
                    {
                        "session_id": live_sess.id,
                        "from_id": ss.instructor_id,
                        "to_id": None,
                        "text": "Welcome everyone! Focus on Checkpoint 1 first, then run the sample tests.",
                        "at": ANCHOR_NOW - timedelta(minutes=20),
                    },
                )
                if sec_students:
                    get_or_create(
                        ChatMessage,
                        {"id": det_uuid("chat", live_sess.id, 1)},
                        {
                            "session_id": live_sess.id,
                            "from_id": sec_students[0].id,
                            "to_id": ss.instructor_id,
                            "text": "Professor, should we handle negative weights in test case 3?",
                            "at": ANCHOR_NOW - timedelta(minutes=10),
                        },
                    )
                for st_i, st in enumerate(sec_students):
                    get_or_create(
                        SessionAttendance,
                        {"session_id": live_sess.id, "student_id": st.id},
                        {
                            "status": "present" if st_i < len(sec_students) - 1 else "late",
                            "joined_at": ANCHOR_NOW - timedelta(minutes=20),
                            "total_time_seconds": 1200,
                            "is_active_participant": True,
                        },
                    )
                    for cp_pos, chk in enumerate(cps_by_exp[exp.id]):
                        get_or_create(
                            CheckpointProgress,
                            {"session_id": live_sess.id, "student_id": st.id, "checkpoint_id": chk.id},
                            {
                                "id": det_uuid("cpprog", live_sess.id, st.id, chk.id),
                                "status": "verified" if cp_pos == 0 else ("claimed" if st_i % 2 == 0 else "pending"),
                                "attempts": 1,
                            },
                        )

            # 1 Upcoming Scheduled Session per SectionSubject (Dec 29 - Jan 8)
            if ss_idx < 3:
                up_dt = ANCHOR_NOW + timedelta(days=2 + ss_idx * 2)
                up_sess, _ = get_or_create(
                    LabSession,
                    {"id": det_uuid("lsess", ss.id, "upcoming")},
                    {
                        "institution_id": inst_id,
                        "section_subject_id": ss.id,
                        "experiment_id": subj_exps[0].id if ss_idx < 2 else None,
                        "title": subj_exps[0].title if ss_idx < 2 else f"{next((s.name for s in inst_subjects if s.id == ss.subject_id), 'Lab')} — Lab Session",
                        "scheduled_at": up_dt,
                        "duration_minutes": 90,
                        "status": "scheduled",
                        "current_mode": "briefing",
                    },
                )
                inst_sessions.append(up_sess)

        # 5. Proctored Exams, Questions, Attempts & ProctorEvents (per Institution)
        for s_idx, subj in enumerate(inst_subjects[:2]):
            owner_instr = inst_instructors[s_idx % len(inst_instructors)]
            exam_specs = [
                ("Mid-Term Practical Exam", "mixed", ANCHOR_NOW - timedelta(days=75), ANCHOR_NOW - timedelta(days=74), True, True),
                ("Pre-Finals Lab Assessment", "mcq", ANCHOR_NOW - timedelta(days=12), ANCHOR_NOW - timedelta(days=11), True, False),
                ("Winter Finals Live Exam", "mixed", ANCHOR_NOW - timedelta(hours=12), ANCHOR_NOW + timedelta(days=2), True, False),
                ("Makeup Practical Window", "mcq", ANCHOR_NOW + timedelta(days=3), ANCHOR_NOW + timedelta(days=5), True, False),
            ]
            for ex_i, (etitle, etype, av_from, due_dt, is_pub, released) in enumerate(exam_specs):
                exam, _ = get_or_create(
                    Exam,
                    {"id": det_uuid("exam", inst_code, subj.code, ex_i)},
                    {
                        "institution_id": inst_id,
                        "subject_id": subj.id,
                        "created_by": owner_instr.id,
                        "title": f"{subj.code} {etitle}",
                        "exam_type": etype,
                        "duration_minutes": 45,
                        "grace_seconds": 15,
                        "max_attempts": 1,
                        "pass_threshold": 40,
                        "grade_weight": 0.25,
                        "available_from": av_from,
                        "due_at": due_dt,
                        "is_published": is_pub,
                        "results_released": released,
                        "proctor_focus_enabled": True,
                        "proctor_lockdown_enabled": True,
                        "max_violations": 5,
                    },
                )
                safe_flush()
                inst_exams.append(exam)

                # 4 MCQ Questions per exam (canonical zero-based "0".."3")
                q_objs: list[ExamQuestion] = []
                for q_i in range(4):
                    eq, _ = get_or_create(
                        ExamQuestion,
                        {"id": det_uuid("eq", exam.id, q_i)},
                        {
                            "exam_id": exam.id,
                            "question_type": "mcq",
                            "prompt": f"({subj.code} Q{q_i + 1}) Which data structure gives O(1) amortized lookup?",
                            "options": ["Hash Table", "Linked List", "Binary Tree", "Heap"],
                            "correct_answer": "0",
                            "points": 25,
                            "display_order": q_i,
                        },
                    )
                    q_objs.append(eq)
                safe_flush()

                # Attempts for past/open exams (skip future makeup exam)
                if ex_i < 3:
                    for st_i, st in enumerate(ctx["students"][inst_id][:12]):
                        is_open_in_prog = (ex_i == 2 and st_i < 3)
                        is_pending_grade = (ex_i == 1 and st_i == 0)
                        score_val = None if (is_open_in_prog or is_pending_grade) else float(rng.choice([50.0, 75.0, 75.0, 100.0]))
                        answers_map = {
                            q.id: {"answer": "0" if q_idx < 3 else "1", "earned": 25.0 if q_idx < 3 else 0.0, "points": 25.0, "correct": q_idx < 3}
                            for q_idx, q in enumerate(q_objs)
                        }
                        ea, _ = get_or_create(
                            ExamAttempt,
                            {"id": det_uuid("eatt", exam.id, st.id)},
                            {
                                "exam_id": exam.id,
                                "student_id": st.id,
                                "status": "in_progress" if is_open_in_prog else ("grading_pending" if is_pending_grade else "submitted"),
                                "grading_status": "pending" if (is_open_in_prog or is_pending_grade) else "graded",
                                "score": score_val,
                                "max_points": 100.0,
                                "total_points": score_val,
                                "answers": answers_map,
                                "started_at": av_from + timedelta(minutes=10),
                                "submitted_at": None if is_open_in_prog else av_from + timedelta(minutes=42),
                                "expires_at": av_from + timedelta(minutes=55),
                            },
                        )
                        safe_flush()
                        # Proctor events on ~25% of exam attempts
                        if st_i % 4 == 0:
                            ev_type = rng.choice(["tab_switch", "fullscreen_exit", "lockdown_violation"])
                            payload = (
                                {"count": rng.randint(2, 5)} if ev_type == "tab_switch"
                                else ({"action": "paste"} if ev_type == "lockdown_violation" else {})
                            )
                            get_or_create(
                                ProctorEvent,
                                {"id": det_uuid("pevt", exam.id, st.id)},
                                {
                                    "institution_id": inst_id,
                                    "exam_id": exam.id,
                                    "attempt_id": ea.id,
                                    "student_id": st.id,
                                    "event_type": ev_type,
                                    "severity": "high" if ev_type != "lockdown_violation" else "medium",
                                    "payload": payload,
                                    "recorded_at": av_from + timedelta(minutes=22),
                                },
                            )

        # 6. ConceptMastery & StudentRanking & Reports per Institution
        concepts = ["arrays", "pointers", "stacks", "queues", "trees", "recursion", "graphs", "dp"]
        for st in ctx["students"][inst_id]:
            for conc in concepts[:6]:
                get_or_create(
                    ConceptMastery,
                    {"student_id": st.id, "concept": conc},
                    {
                        "institution_id": inst_id,
                        "mastery_score": float(round(rng.uniform(42.0, 95.0), 1)),
                        "experiment_count": rng.randint(2, 6),
                        "last_updated": ANCHOR_NOW - timedelta(days=rng.randint(1, 14)),
                    },
                )
        for ss in inst_ss_list:
            sec_students = ctx["section_students"].get(ss.section_id, [])
            for r_i, st in enumerate(sec_students, start=1):
                get_or_create(
                    StudentRanking,
                    {"student_id": st.id, "section_subject_id": ss.id},
                    {
                        "id": det_uuid("srank", ss.id, st.id),
                        "institution_id": inst_id,
                        "rank_score": float(round(92.0 - r_i * 3.5, 2)),
                        "rank_position": r_i,
                    },
                )

        # Instructor Reports
        for r_i, r_kind in enumerate(["gradebook", "session_summary", "at_risk"]):
            get_or_create(
                Report,
                {"id": det_uuid("rep", inst_code, r_kind)},
                {
                    "institution_id": inst_id,
                    "created_by": inst_instructors[r_i % len(inst_instructors)].id,
                    "kind": r_kind,
                    "status": "ready",
                    "params": {"section_subject_id": inst_ss_list[0].id, "from": "2026-07-01", "to": "2026-12-27"},
                    "created_at": ANCHOR_NOW - timedelta(days=r_i * 7 + 2),
                },
            )

        ctx["experiments"][inst_id] = inst_exps
        ctx["lab_sessions"][inst_id] = inst_sessions
        ctx["exams"][inst_id] = inst_exams

    safe_flush()
    return ctx


# ============================================================================
# PHASE 4: 6-MONTH ANALYTICS, RANKINGS, AI GOVERNANCE & OPS
# ============================================================================

"""
Phase 4: 6-Month Analytics Snapshots, Rankings, Interventions, AI Harness /
Copilot / Governance / Usage / Memory, and Platform Ops / Announcements /
Support Tickets / Incidents / Audit & Security Logs.
"""


import hashlib
import json
from datetime import date, datetime, timedelta
from typing import Any

from app.extensions import db
from app.models.academic import AuditLog
from app.models.admin_copilot import (
    AIAsyncJob,
    AIGeneratedDocument,
    AIUserMemory,
    AdminChatMessage,
    AdminChatSession,
    InstitutionDocument,
)
from app.models.ai_documents import DocumentChunk
from app.models.ai_governance import (
    AIFeatureConfig,
    AIUserQuota,
    ComplianceSetting,
    SecurityEvent,
)
from app.models.ai_memory import AILearnerMemory
from app.models.ai_provider import AIProviderConfig, HarnessRun
from app.models.ai_usage import AIAgentRun, AIPolicy, AIUsageLog
from app.models.ai_worldclass import (
    AIApprovalRequest,
    AIBudgetAlert,
    AIEvalRun,
    AIPolicyVersion,
)
from app.models.analytics_config import AnalyticsConfig
from app.models.analytics_rank import RankSnapshot
from app.models.analytics_snapshot import InstitutionDailyKPI, StudentMetricSnapshot
from app.models.announcement import Announcement, AnnouncementInteraction
from app.models.enhancements import BankQuestion, TeacherNote
from app.models.feedback import Notification
from app.models.governance import DataExportJob, ImpersonationSession
from app.models.help import (
    FAQArticle,
    SupportCannedReply,
    SupportTicket,
    SupportTicketReply,
    compute_sla_deadlines,
)
from app.models.intervention import Extension, Intervention
from app.models.otp import EmailOTP
from app.models.platform_admin import PlatformUserChangeRequest
from app.models.platform_ops import PlatformAnnouncement, PlatformIncident
from app.models.scheduled_announcement import ScheduledAnnouncement


def _snapshot_dates(fast: bool = False) -> list[date]:
    """27 weekly dates (2026-06-27..2026-12-27) + last 14 daily dates (7 in fast mode)."""
    dates: set[date] = set()
    cur = WINDOW_START_DATE
    while cur <= ANCHOR_DATE:
        dates.add(cur)
        cur += timedelta(days=7)
    daily_tail = 7 if fast else 14
    for d_back in range(daily_tail):
        dates.add(ANCHOR_DATE - timedelta(days=d_back))
    return sorted(dates)


def seed_phase4(ctx: dict[str, Any], fast: bool = False) -> dict[str, Any]:
    """Seed analytics, interventions, AI telemetry/governance, and platform ops/support."""
    rng = det_rng("phase4_analytics_ai_ops")
    superadmin = ctx["superadmin"]
    snap_dates = _snapshot_dates(fast=fast)

    # =========================================================================
    # A. ANALYTICS, RANKINGS, SNAPSHOTS, INTERVENTIONS & ENHANCEMENTS
    # =========================================================================
    for idx_inst, inst in enumerate(ctx["institutions"]):
        inst_id = inst.id
        inst_code = inst.code
        inst_students = ctx["students"][inst_id]
        inst_instructors = ctx["instructors"][inst_id]
        inst_exps = ctx["experiments"].get(inst_id, [])

        # 1. AnalyticsConfig (1 per institution)
        get_or_create(
            AnalyticsConfig,
            {"institution_id": inst_id},
            {
                "risk_weights": {"grade": 0.30, "attendance": 0.25, "mastery": 0.20, "focus": 0.15, "recency": 0.10},
                "risk_bands": {"critical": 70, "high": 50, "watch": 35},
                "mastery_halflife_days": [30, 21, 45][idx_inst % 3],
                "min_sample_size": 3,
                "pass_threshold": [50.0, 55.0, 50.0][idx_inst % 3],
                "updated_at": ANCHOR_NOW - timedelta(days=30),
            },
        )

        # 2. InstitutionDailyKPI + StudentMetricSnapshot across 6 months
        for d_idx, sdate in enumerate(snap_dates):
            progress = d_idx / max(1, len(snap_dates) - 1)
            avg_grade = float(round(68.5 + progress * 10.5 + idx_inst * 1.8, 1))
            avg_att = float(round(81.0 + progress * 8.0, 1))
            avg_focus = float(round(72.5 + progress * 9.5, 1))
            avg_risk = float(round(36.0 - progress * 8.5, 1))
            n_stu = len(inst_students)
            crit = max(1, int(n_stu * (0.12 - progress * 0.04)))
            high = max(1, int(n_stu * (0.18 - progress * 0.04)))
            watch = max(2, int(n_stu * 0.22))
            ok_cnt = max(0, n_stu - crit - high - watch)
            at_risk_cnt = crit + high

            get_or_create(
                InstitutionDailyKPI,
                {"institution_id": inst_id, "snapshot_date": sdate},
                {
                    "id": det_uuid("ikpi", inst_code, sdate.isoformat()),
                    "kpis": {
                        "total_students": n_stu,
                        "at_risk_count": at_risk_cnt,
                        "at_risk_pct": float(round(100.0 * at_risk_cnt / max(1, n_stu), 1)),
                        "avg_risk_score": avg_risk,
                        "bands": {"critical": crit, "high": high, "watch": watch, "ok": ok_cnt},
                        "top_risk_drivers": {
                            "Low assessment grades": max(1, high),
                            "Low session attendance": max(1, crit),
                        },
                        "avg_grade": avg_grade,
                        "avg_attendance": avg_att,
                        "avg_focus": avg_focus,
                    },
                    "created_at": datetime(sdate.year, sdate.month, sdate.day, 23, 30, 0),
                },
            )

            # StudentMetricSnapshot on weekly dates + final date (keeps row count crisp & fast)
            if d_idx % 2 == 0 or sdate == ANCHOR_DATE:
                for st_i, st in enumerate(inst_students):
                    # Assign consistent risk tier per student
                    if st_i < crit:
                        band, r_score = "critical", float(round(76.0 - progress * 4.0, 1))
                    elif st_i < crit + high:
                        band, r_score = "high", float(round(58.0 - progress * 5.0, 1))
                    elif st_i < crit + high + watch:
                        band, r_score = "watch", float(round(41.0 - progress * 3.0, 1))
                    else:
                        band, r_score = "ok", float(round(22.0 - progress * 4.0, 1))
                    st_grade = float(round(max(32.0, min(98.0, 100.0 - r_score * 0.85)), 1))
                    st_att = float(round(max(55.0, min(100.0, 100.0 - r_score * 0.45)), 1))
                    st_mast = float(round(max(35.0, min(96.0, st_grade - 3.5)), 1))
                    st_foc = float(round(max(50.0, min(96.0, st_grade + 2.0)), 1))

                    get_or_create(
                        StudentMetricSnapshot,
                        {"student_id": st.id, "snapshot_date": sdate, "section_subject_id": None},
                        {
                            "id": det_uuid("sms", st.id, sdate.isoformat()),
                            "institution_id": inst_id,
                            "metrics": {
                                "mastery_avg": st_mast,
                                "mastery_breadth": 6.0,
                                "grade_avg": st_grade,
                                "grade_trend": float(round(2.4 if band == "ok" else -1.8, 1)),
                                "attendance_rate": st_att,
                                "focus_avg": st_foc,
                                "consistency": float(round(st_att * 0.92, 1)),
                                "efficiency": float(round(st_mast * 0.95, 1)),
                                "submission_recency_days": 2.0 if band in ("ok", "watch") else 9.0,
                                "integrity_score": 96.5 if band == "ok" else 84.0,
                                "risk": {
                                    "risk_score": r_score,
                                    "risk_band": band,
                                    "is_at_risk": band in ("critical", "high"),
                                    "primary_reason": "On track" if band == "ok" else "Low assessment grades",
                                    "primary_component": None if band == "ok" else "grade",
                                    "trend_arrow": "falling" if progress > 0.5 else "stable",
                                    "risk_delta": -3.1 if progress > 0.5 else 0.4,
                                    "components": {
                                        "grade": st_grade, "attendance": st_att, "mastery": st_mast,
                                        "focus": st_foc, "recency": 20.0, "days_idle": 2.0,
                                    },
                                    "coverage": 1.0,
                                    "factors_used": ["grade", "attendance", "mastery", "focus", "recency"],
                                    "factors_missing": [],
                                    "attendance_sessions": 6,
                                    "attendance_thin": False,
                                },
                            },
                            "created_at": datetime(sdate.year, sdate.month, sdate.day, 23, 30, 0),
                        },
                    )

        # 3. RankSnapshots (institution scope: live, semester, year, plus recent ISO weeks)
        periods = ["live", "semester", "year", "2026-W49", "2026-W50", "2026-W51", "2026-W52"]
        n_stu = len(inst_students)
        for p_idx, period in enumerate(periods):
            for r_pos, st in enumerate(inst_students, start=1):
                r_score = float(round(94.0 - (r_pos - 1) * (45.0 / max(1, n_stu)) + p_idx * 0.4, 2))
                pct = float(round(100.0 * (n_stu - r_pos + 1) / max(1, n_stu), 1))
                get_or_create(
                    RankSnapshot,
                    {"student_id": st.id, "scope_level": "institution", "scope_id": None, "period": period},
                    {
                        "id": det_uuid("rsnap", inst_code, st.id, period),
                        "institution_id": inst_id,
                        "rank_score": r_score,
                        "rank_position": r_pos,
                        "cohort_size": n_stu,
                        "percentile": pct,
                        "mastery_score": float(round(r_score * 0.96, 1)),
                        "engagement_score": float(round(r_score * 0.92, 1)),
                        "effort_score": float(round(r_score * 0.94, 1)),
                        "efficiency_score": float(round(r_score * 0.90, 1)),
                        "consistency_score": float(round(r_score * 0.93, 1)),
                        "computed_at": ANCHOR_NOW - timedelta(days=(len(periods) - p_idx) * 2),
                    },
                )

        # 4. Interventions (24 per institution: open due, improved, no_change, worsened)
        valid_actions = [
            "talked_to_student", "tutoring", "extended_deadline", "contacted_guardian",
            "resources_shared", "1_on_1_review", "practice_assignment", "peer_tutoring",
        ]
        n_interv = 12 if fast else 24
        for iv_i in range(n_interv):
            st = inst_students[iv_i % min(10, len(inst_students))]
            instr = inst_instructors[iv_i % len(inst_instructors)]
            act = valid_actions[iv_i % len(valid_actions)]
            if iv_i < n_interv * 0.35:
                outcome = "open"
                r_before, r_after = float(round(rng.uniform(55.0, 82.0), 1)), None
                resolved_at = None
                follow_up = ANCHOR_NOW - timedelta(days=1) if iv_i % 2 == 0 else ANCHOR_NOW + timedelta(days=3)
            elif iv_i < n_interv * 0.80:
                outcome = "improved"
                r_before = float(round(rng.uniform(58.0, 82.0), 1))
                r_after = float(round(r_before - rng.uniform(10.0, 24.0), 1))
                resolved_at = ANCHOR_NOW - timedelta(days=rng.randint(5, 90))
                follow_up = resolved_at - timedelta(days=3)
            elif iv_i < n_interv * 0.92:
                outcome = "no_change"
                r_before = float(round(rng.uniform(52.0, 72.0), 1))
                r_after = r_before
                resolved_at = ANCHOR_NOW - timedelta(days=rng.randint(10, 60))
                follow_up = resolved_at - timedelta(days=2)
            else:
                outcome = "worsened"
                r_before = float(round(rng.uniform(48.0, 65.0), 1))
                r_after = float(round(r_before + rng.uniform(5.0, 12.0), 1))
                resolved_at = ANCHOR_NOW - timedelta(days=rng.randint(5, 45))
                follow_up = resolved_at - timedelta(days=2)

            get_or_create(
                Intervention,
                {"id": det_uuid("interv", inst_code, iv_i)},
                {
                    "institution_id": inst_id,
                    "student_id": st.id,
                    "created_by": instr.id,
                    "action_type": act,
                    "note": f"Proactive support logged ({act.replace('_', ' ')}) for {st.full_name}.",
                    "follow_up_at": follow_up,
                    "outcome": outcome,
                    "outcome_note": None if outcome == "open" else f"Follow-up completed — status: {outcome}.",
                    "risk_score_before": r_before,
                    "risk_score_after": r_after,
                    "resolved_at": resolved_at,
                    "created_at": (resolved_at or ANCHOR_NOW) - timedelta(days=rng.randint(7, 25)),
                },
            )

        # 5. Extensions, BankQuestions & TeacherNotes
        if inst_exps:
            for ex_i in range(min(8, len(inst_students))):
                st = inst_students[ex_i]
                exp = inst_exps[ex_i % len(inst_exps)]
                get_or_create(
                    Extension,
                    {"id": det_uuid("ext", inst_code, ex_i)},
                    {
                        "institution_id": inst_id,
                        "student_id": st.id,
                        "experiment_id": exp.id,
                        "granted_by": inst_instructors[ex_i % len(inst_instructors)].id,
                        "extension_until": ANCHOR_NOW + timedelta(days=3 - (ex_i % 5)),
                        "reason": "Medical leave / university hackathon overlap.",
                        "excused": (ex_i % 2 == 0),
                        "created_at": ANCHOR_NOW - timedelta(days=ex_i * 8 + 2),
                    },
                )

        for bq_i in range(12):
            get_or_create(
                BankQuestion,
                {"id": det_uuid("bq", inst_code, bq_i)},
                {
                    "institution_id": inst_id,
                    "created_by": inst_instructors[bq_i % len(inst_instructors)].id,
                    "question_text": f"[{inst_code} Bank #{bq_i + 1}] Which traversal visits a BST in sorted order?",
                    "options": ["Pre-order", "In-order", "Post-order", "Level-order"],
                    "correct_answer": "B",
                    "explanation": "In-order traversal visits Left -> Root -> Right, yielding sorted keys.",
                    "tags": ["trees", "bst", "python"],
                    "created_at": WINDOW_START + timedelta(days=bq_i * 10),
                },
            )

        for tn_i in range(min(15, len(inst_students))):
            st = inst_students[tn_i]
            get_or_create(
                TeacherNote,
                {"id": det_uuid("tnote", inst_code, tn_i)},
                {
                    "institution_id": inst_id,
                    "student_id": st.id,
                    "created_by": inst_instructors[tn_i % len(inst_instructors)].id,
                    "note": "Strong debugging instincts during live lab; encourage mentoring peers."
                    if tn_i % 2 == 0
                    else "Needs reinforcement on recursion base cases and edge-case testing.",
                    "created_at": ANCHOR_NOW - timedelta(days=tn_i * 6 + 3),
                },
            )

    # Platform-scope RankSnapshots for top 20 individual learners
    for rank_pos, entry in enumerate(ctx["individuals"][:20], start=1):
        u = entry["user"]
        get_or_create(
            RankSnapshot,
            {"student_id": u.id, "scope_level": "platform", "scope_id": None, "period": "live"},
            {
                "id": det_uuid("rsnap_plat", u.id),
                "institution_id": None,
                "rank_score": float(round(98.0 - rank_pos * 1.8, 2)),
                "rank_position": rank_pos,
                "cohort_size": 50,
                "percentile": float(round(100.0 * (50 - rank_pos + 1) / 50.0, 1)),
                "mastery_score": float(round(95.0 - rank_pos * 1.5, 1)),
                "computed_at": ANCHOR_NOW,
            },
        )
    safe_flush()

    # =========================================================================
    # B. AI HARNESS, COPILOT, GOVERNANCE, USAGE, MEMORY & DOCUMENTS
    # =========================================================================
    # 1. AIProviderConfigs (safe disabled/placeholder keys — NEVER real API keys!)
    prov_specs = [
        ("NexLab Primary Groq", "groq", "llama-3.1-8b-instant", "llama-3.3-70b-versatile", 10, "ok", 210),
        ("NexLab Gemini Flash", "gemini", "gemini-flash-latest", "gemini-3-flash-preview", 20, "ok", 340),
        ("NexLab DeepSeek Fallback", "deepseek", "deepseek-chat", "deepseek-reasoner", 30, "untested", None),
    ]
    for pname, ptype, fmod, qmod, prio, tstat, lat in prov_specs:
        get_or_create(
            AIProviderConfig,
            {"id": det_uuid("aiprov", ptype)},
            {
                "name": pname,
                "provider_type": ptype,
                "scope": "platform",
                "api_key_encrypted": None,
                "api_key_hint": "demo-unconfigured",
                "fast_model": fmod,
                "quality_model": qmod,
                "priority": prio,
                "is_active": False,  # Safe demo mode without live keys
                "last_test_status": tstat,
                "last_test_latency_ms": lat,
                "last_tested_at": ANCHOR_NOW - timedelta(hours=6) if lat else None,
                "created_by": superadmin.id,
                "created_at": WINDOW_START,
            },
        )

    # 2. Per-Institution AI Policy, Feature Configs, Policy Versions, Quotas, Compliance, Budget Alerts
    features_meta = [
        ("hint", "Socratic Lab Hints", "Pedagogy", 60, 0.0005),
        ("chat", "Role-Scoped Copilot Chat", "Assistant", 100, 0.0012),
        ("code_assist", "Code Explain & Debug", "Coding", 80, 0.0015),
        ("viva_generate", "Viva Question Generator", "Assessment", 40, 0.0020),
        ("viva_evaluate", "Viva Response Evaluator", "Assessment", 40, 0.0020),
        ("agent", "Multi-Step Agent Workflows", "Automation", 30, 0.0035),
    ]

    for idx_inst, inst in enumerate(ctx["institutions"]):
        inst_id = inst.id
        inst_code = inst.code
        inst_admin = ctx["inst_admins"][inst_id]
        inst_instructors = ctx["instructors"][inst_id]
        inst_students = ctx["students"][inst_id]

        # NDU budget set so Dec spend crosses 84% (triggers live inst_budget_alert nudge!)
        budget_usd = 42.0 if inst_code == "NDU" else (150.0 if inst_code == "BIT" else 25.0)
        monthly_tok = 350_000 if inst_code == "NDU" else (1_500_000 if inst_code == "BIT" else 200_000)

        get_or_create(
            AIPolicy,
            {"institution_id": inst_id},
            {
                "ai_enabled_global": True,
                "ai_enabled_students": True,
                "ai_enabled_instructors": True,
                "hard_stop": True,
                "auto_downgrade_at_pct": 80,
                "features_enabled": json.dumps({f[0]: True for f in features_meta}),
                "daily_token_quota": monthly_tok // 20,
                "monthly_token_quota": monthly_tok,
                "per_student_daily_quota": 15000,
                "disabled_tools_json": json.dumps({"student": ["bulk_grade_override"]}),
                "monthly_budget_usd": budget_usd,
                "updated_by": inst_admin.id,
                "updated_at": ANCHOR_NOW - timedelta(days=15),
            },
        )

        for fid, fname, fcat, rlim, c1k in features_meta:
            get_or_create(
                AIFeatureConfig,
                {"institution_id": inst_id, "feature_id": fid},
                {
                    "id": det_uuid("aifeat", inst_code, fid),
                    "name": fname,
                    "category": fcat,
                    "description": f"Managed governance control for {fname}.",
                    "enabled": True,
                    "available_roles": json.dumps(["Student", "Instructor", "Institution Admin"]),
                    "default_model": "llama-3.3-70b-versatile",
                    "rate_limit_per_hour": rlim,
                    "cost_per_1k": c1k,
                },
            )

        # 4 Policy Versions (v1..v4, with v3 rollback example)
        for v_num, summary, rb_from, days_ago in [
            (1, "Initial onboarding AI policy with default quotas", None, 175),
            (2, "Tightened per-student daily token cap and disabled admin tools for students", None, 120),
            (3, "Temporary midterm budget ceiling rollback", 2, 65),
            (4, "Production semester policy with 80% auto-downgrade guardrail", None, 25),
        ]:
            get_or_create(
                AIPolicyVersion,
                {"id": det_uuid("aipver", inst_code, v_num)},
                {
                    "institution_id": inst_id,
                    "version_number": v_num,
                    "author_user_id": inst_admin.id,
                    "change_summary": summary,
                    "policy_snapshot": {"monthly_budget_usd": budget_usd, "auto_downgrade_at_pct": 80, "hard_stop": True},
                    "diff_json": {"version": v_num, "summary": summary},
                    "rolled_back_from_version": rb_from,
                    "created_at": ANCHOR_NOW - timedelta(days=days_ago),
                },
            )

        # User Quotas (mix of active, warning >=90%, blocked >=100%)
        for st_i, st in enumerate(inst_students[:12]):
            alloc = 50000
            used = 51200 if st_i == 0 else (46500 if st_i == 1 else rng.randint(8000, 34000))
            st_q = "blocked" if used >= alloc else ("warning" if used >= alloc * 0.9 else "active")
            get_or_create(
                AIUserQuota,
                {"institution_id": inst_id, "user_id": st.id},
                {
                    "id": det_uuid("aiq", inst_code, st.id),
                    "monthly_token_quota": alloc,
                    "current_month_tokens": used,
                    "reset_date": "01 Jan 2027",
                    "status": st_q,
                },
            )

        # ComplianceSetting
        get_or_create(
            ComplianceSetting,
            {"id": det_uuid("comp", inst_code)},
            {
                "institution_id": inst_id,
                "security_score": 92 if inst_code != "SCA" else 84,
                "compliance_status": "Compliant",
                "last_assessed": "15 Dec 2026",
                "frameworks_json": json.dumps([
                    {"id": "ferpa", "name": "FERPA", "title": "Student Privacy", "status": "Verified"},
                    {"id": "gdpr", "name": "GDPR", "title": "Data Protection", "status": "Verified"},
                    {"id": "iso27001", "name": "ISO 27001", "title": "InfoSec Controls", "status": "In Review"},
                    {"id": "soc2", "name": "SOC 2", "title": "Trust Services", "status": "Verified"},
                ]),
                "retention_json": json.dumps({
                    "chat_conversations": "12 months",
                    "generated_content": "12 months",
                    "user_activity_logs": "24 months",
                    "deleted_accounts": "90 days",
                }),
            },
        )

        # Budget Alerts (historical acked + Dec active unacked)
        for al_i, (atype, bper, sev, pct_u, acked) in enumerate([
            ("threshold_50", "2026-10", "warning", 54.0, True),
            ("threshold_80", "2026-11", "high", 83.5, True),
            ("threshold_80", "2026-12", "high", 86.2 if inst_code == "NDU" else 58.0, False),
        ]):
            get_or_create(
                AIBudgetAlert,
                {"id": det_uuid("aibud", inst_code, al_i)},
                {
                    "institution_id": inst_id,
                    "alert_type": atype,
                    "billing_period": bper,
                    "severity": sev,
                    "message": f"{inst.name} reached {pct_u}% of monthly AI budget in {bper}.",
                    "current_spend_usd": float(round(budget_usd * pct_u / 100.0, 4)),
                    "budget_usd": budget_usd,
                    "pct_used": pct_u,
                    "acknowledged_by": inst_admin.id if acked else None,
                    "acknowledged_at": ANCHOR_NOW - timedelta(days=20) if acked else None,
                    "created_at": ANCHOR_NOW - timedelta(days=(2 - al_i) * 28 + 2),
                },
            )

        # 3. 6-Month AIUsageLog across institution roles
        # For NDU in Dec 2026, ensure total tokens ~308,000 (~88% of 350k) & spend ~$36.50 (~87% of $42)
        usage_months = [7, 8, 9, 10, 11, 12]
        rows_per_mo = 25 if fast else 55
        for m in usage_months:
            for r_i in range(rows_per_mo):
                role_roll = rng.random()
                if role_roll < 0.65:
                    u = inst_students[r_i % len(inst_students)]
                    r_str = "student"
                    feat = rng.choice(["hint", "chat", "code_assist", "viva_evaluate"])
                    mod = rng.choice(["llama-3.1-8b-instant", "gemini-flash-latest", "gpt-4o-mini"])
                    prov = "groq" if "llama" in mod else ("gemini" if "gemini" in mod else "openai_compatible")
                elif role_roll < 0.88:
                    u = inst_instructors[r_i % len(inst_instructors)]
                    r_str = "instructor"
                    feat = rng.choice(["viva_generate", "agent", "chat"])
                    mod = rng.choice(["llama-3.3-70b-versatile", "gpt-4o"])
                    prov = "groq" if "llama" in mod else "openai_compatible"
                else:
                    u = inst_admin
                    r_str = "institution_admin"
                    feat = "agent"
                    mod = "gpt-4o"
                    prov = "openai_compatible"

                p_tok = rng.randint(300, 1800)
                c_tok = rng.randint(150, 900)
                t_tok = p_tok + c_tok
                cost = float(round(t_tok * (0.000012 if inst_code == "NDU" and m == 12 else 0.0000025), 6))
                if inst_code == "NDU" and m == 12:
                    t_tok = max(t_tok, 5600 if not fast else 12300)
                    cost = float(round(36.5 / rows_per_mo, 6))
                day_cap = 26 if m == 12 else 28
                u_dt = datetime(2026, m, rng.randint(1, day_cap), rng.randint(4, 17), rng.randint(0, 59), 0)

                get_or_create(
                    AIUsageLog,
                    {"id": det_uuid("aiuse", inst_code, m, r_i)},
                    {
                        "institution_id": inst_id,
                        "user_id": u.id,
                        "role": r_str,
                        "feature": feat,
                        "model": mod,
                        "provider": prov,
                        "prompt_tokens": p_tok,
                        "completion_tokens": c_tok,
                        "total_tokens": t_tok,
                        "estimated_cost_usd": cost,
                        "latency_ms": rng.randint(280, 1850),
                        "success": (r_i % 25 != 0),
                        "created_at": u_dt,
                    },
                )

        # 4. HITL Approval Requests (pending, escalated, approved, executed, rejected)
        app_specs = [
            ("bulk_grade_publish", "Publish Mid-Term Lab Grades (Section A)", "executed", "high", 45),
            ("quota_override", "Raise Student Monthly Token Cap to 100k", "approved", "medium", 22),
            ("delete_experiment", "Archive Deprecated Lab Experiment", "rejected", "high", 14),
            ("bulk_student_invite", "Send Batch Catch-Up Invitations (18 students)", "pending", "high", 0),
            ("policy_relax_exam", "Enable AI Hints During Practice Makeup", "escalated", "critical", 0),
        ]
        for a_i, (aname, atitle, astat, risk, days_ago) in enumerate(app_specs):
            payload = {"institution_code": inst_code, "action": aname, "affected_count": 18}
            digest = hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()
            created = ANCHOR_NOW - timedelta(days=days_ago, hours=2)
            get_or_create(
                AIApprovalRequest,
                {"id": det_uuid("aiapp", inst_code, a_i)},
                {
                    "institution_id": inst_id,
                    "requester_user_id": inst_instructors[a_i % len(inst_instructors)].id,
                    "requester_role": "instructor",
                    "reviewer_user_id": inst_admin.id if astat in ("approved", "executed", "rejected") else None,
                    "escalated_to_role": "platform_admin" if astat == "escalated" else None,
                    "action_name": aname,
                    "action_title": atitle,
                    "action_summary": f"Requested via Instructor Copilot for {inst.name}.",
                    "action_payload": payload,
                    "preview_digest": digest,
                    "risk_level": risk,
                    "status": astat,
                    "decision_note": "Verified by Institution Admin." if astat in ("approved", "executed") else ("Policy violation." if astat == "rejected" else None),
                    "execution_result": {"ok": True, "updated": 18} if astat == "executed" else None,
                    "expires_at": ANCHOR_NOW + timedelta(hours=36) if astat in ("pending", "escalated") else created + timedelta(hours=24),
                    "decided_at": created + timedelta(hours=3) if astat in ("approved", "executed", "rejected") else None,
                    "executed_at": created + timedelta(hours=3, minutes=5) if astat == "executed" else None,
                    "created_at": created,
                },
            )

        # 5. Copilot Sessions, Messages, HarnessRuns, AgentRuns, AsyncJobs, Docs & RAG Chunks
        chat_roles = [
            (inst_admin, "institution_admin", "Semester AI Budget & At-Risk Overview", "agent"),
            (inst_instructors[0], "instructor", "Draft Rubrics & Viva Questions for Lab 3", "agent"),
            (inst_students[0], "student", "Debugging Stack Overflow in Recursion Lab", "chat"),
        ]
        for c_i, (u, rscope, ctitle, cmode) in enumerate(chat_roles):
            csess, _ = get_or_create(
                AdminChatSession,
                {"id": det_uuid("csess", inst_code, c_i)},
                {
                    "institution_id": inst_id,
                    "user_id": u.id,
                    "role_scope": rscope,
                    "title": ctitle,
                    "mode": cmode,
                    "is_pinned": (c_i == 0),
                    "compact_memory": f"Ongoing {rscope} workflow for {inst.name}.",
                    "page_context": {"route": f"/{rscope}/dashboard"},
                    "created_at": ANCHOR_NOW - timedelta(days=c_i * 3 + 1),
                    "updated_at": ANCHOR_NOW - timedelta(hours=c_i * 4 + 1),
                },
            )
            safe_flush()
            get_or_create(
                AdminChatMessage,
                {"id": det_uuid("cmsg", csess.id, 0)},
                {
                    "session_id": csess.id,
                    "role": "user",
                    "content": f"Help me with: {ctitle}",
                    "mode": cmode,
                    "created_at": ANCHOR_NOW - timedelta(hours=c_i * 4 + 2),
                },
            )
            get_or_create(
                AdminChatMessage,
                {"id": det_uuid("cmsg", csess.id, 1)},
                {
                    "session_id": csess.id,
                    "role": "assistant",
                    "content": "Let's check your base case first — what happens when the input array is empty?"
                    if rscope == "student"
                    else f"Prepared a structured summary for {inst.name} with verified database metrics.",
                    "mode": cmode,
                    "tool_calls": [{"tool": "get_institution_kpis", "args": {"period": "30d"}, "result": {"ok": True}}] if cmode == "agent" else [],
                    "sources": [{"title": f"{inst_code} Academic Handbook", "page": 4}],
                    "socratic_filtered": (rscope == "student"),
                    "total_tokens": 640,
                    "feedback_rating": "up",
                    "feedback_at": ANCHOR_NOW - timedelta(hours=c_i * 4),
                    "created_at": ANCHOR_NOW - timedelta(hours=c_i * 4 + 1),
                },
            )

            get_or_create(
                HarnessRun,
                {"id": det_uuid("hrun", inst_code, c_i)},
                {
                    "session_id": csess.id,
                    "institution_id": inst_id,
                    "user_id": u.id,
                    "role": rscope,
                    "mode": cmode,
                    "status": "completed",
                    "prompt": f"Run {ctitle}",
                    "plan_steps": [{"step": "Query scoped metrics", "done": True}, {"step": "Synthesize response", "done": True}],
                    "tool_calls": [{"tool": "query_metrics", "status": "ok"}],
                    "provider_used": "groq",
                    "model_used": "llama-3.3-70b-versatile",
                    "total_tokens": 640,
                    "latency_ms": 840,
                    "created_at": ANCHOR_NOW - timedelta(hours=c_i * 4 + 2),
                    "completed_at": ANCHOR_NOW - timedelta(hours=c_i * 4 + 1),
                },
            )

            get_or_create(
                AIAgentRun,
                {"id": det_uuid("agrun", inst_code, c_i)},
                {
                    "institution_id": inst_id,
                    "user_id": u.id,
                    "prompt": ctitle,
                    "tool_calls": json.dumps([{"tool": "fetch_summary", "args": {}, "result": "ok"}]),
                    "result": "Completed successfully.",
                    "total_tokens": 520,
                    "status": "completed",
                    "created_at": ANCHOR_NOW - timedelta(days=c_i + 1),
                },
            )

            if c_i == 0:
                get_or_create(
                    AIGeneratedDocument,
                    {"id": det_uuid("aigdoc", inst_code)},
                    {
                        "user_id": u.id,
                        "institution_id": inst_id,
                        "conversation_id": csess.id,
                        "title": f"{inst_code} Monthly Governance Digest (Dec 2026)",
                        "format": "md",
                        "content_text": f"# {inst.name} Governance Digest\n\nAll compliance checks passed.",
                        "file_size_bytes": 1024,
                        "created_at": ANCHOR_NOW - timedelta(days=2),
                        "expires_at": ANCHOR_NOW + timedelta(days=5),
                    },
                )

        # Async AI Jobs (1 completed, 1 running)
        get_or_create(
            AIAsyncJob,
            {"id": det_uuid("ajob", inst_code, "done")},
            {
                "institution_id": inst_id,
                "user_id": inst_instructors[0].id,
                "role": "instructor",
                "job_type": "bulk_autograde",
                "title": f"{inst_code} Lab 3 Batch Autograde",
                "status": "completed",
                "progress_pct": 100,
                "step_message": "Graded 24 submissions successfully.",
                "input_payload": {"lab": 3},
                "result_payload": {"graded": 24, "failed": 0},
                "created_at": ANCHOR_NOW - timedelta(days=3),
                "completed_at": ANCHOR_NOW - timedelta(days=3) + timedelta(minutes=2),
            },
        )
        get_or_create(
            AIAsyncJob,
            {"id": det_uuid("ajob", inst_code, "run")},
            {
                "institution_id": inst_id,
                "user_id": inst_admin.id,
                "role": "institution_admin",
                "job_type": "report_export",
                "title": f"{inst_code} Semester Analytics Export",
                "status": "running",
                "progress_pct": 65,
                "step_message": "Compiling department KPIs...",
                "input_payload": {"range": "6m"},
                "created_at": ANCHOR_NOW - timedelta(minutes=5),
            },
        )

        # Institution RAG Document + DocumentChunks (embedding=None, is_fallback=True for SQLite/Postgres safety)
        idoc, _ = get_or_create(
            InstitutionDocument,
            {"id": det_uuid("idoc", inst_code, "handbook")},
            {
                "institution_id": inst_id,
                "uploaded_by": inst_admin.id,
                "scope_type": "institution",
                "scope_id": inst_id,
                "filename": f"{inst_code}_Lab_Integrity_Handbook_2026.pdf",
                "file_path": f"/uploads/docs/{inst_code}_handbook.pdf",
                "doc_type": "pdf",
                "file_size": 245760,
                "page_count": 12,
                "chunks": [{"chunk_id": f"{inst_code}-c1", "page": 1, "text": "Lab attendance minimum is 75%.", "tokens": 12}],
                "status": "indexed",
                "created_at": WINDOW_START + timedelta(days=10),
            },
        )
        safe_flush()
        for ch_i, ch_text in enumerate([
            f"{inst.name} requires minimum 75% lab session attendance and prohibits unauthorized tab switching during proctored exams.",
            f"Grading rubric at {inst.name} allocates 50% to automated test cases, 20% to lab reports, 10% code quality, 10% viva, and 10% quiz.",
        ]):
            get_or_create(
                DocumentChunk,
                {"id": det_uuid("dchunk", idoc.id, ch_i)},
                {
                    "document_id": idoc.id,
                    "institution_id": inst_id,
                    "scope_type": "institution",
                    "scope_id": inst_id,
                    "chunk_id": f"{inst_code}-chunk-{ch_i}",
                    "chunk_index": ch_i,
                    "page": ch_i + 1,
                    "page_number": ch_i + 1,
                    "section_title": "Academic Integrity & Rubrics",
                    "text": ch_text,
                    "embedding": None,
                    "is_fallback": True,
                },
            )

        # Learner & User Memories for institutional students
        for st in inst_students[:8]:
            get_or_create(
                AILearnerMemory,
                {"user_id": st.id},
                {
                    "id": det_uuid("almem", st.id),
                    "goal": "Master data structures and pass all semester labs with >85%.",
                    "preferred_language": "python",
                    "tutor_notes": "Responds well to Socratic trace-table walkthroughs.",
                    "snapshot": "## Learner Profile\n- Strongest: Arrays\n- Focus area: Recursion & Graphs",
                    "snapshot_at": ANCHOR_NOW - timedelta(days=1),
                },
            )
            get_or_create(
                AIUserMemory,
                {"id": det_uuid("aumem", st.id, 0)},
                {
                    "user_id": st.id,
                    "institution_id": inst_id,
                    "category": "learning_style",
                    "source": "auto",
                    "content": "Prefers step-by-step dry runs before hints.",
                    "is_active": True,
                },
            )

    # Individual learner AIUsageLog + AILearnerMemory + AIUserMemory (6 months)
    for entry in ctx["individuals"][:25]:
        u = entry["user"]
        get_or_create(
            AILearnerMemory,
            {"user_id": u.id},
            {
                "id": det_uuid("almem", u.id),
                "goal": "Crack product engineering DSA interviews in 6 months.",
                "preferred_language": "python",
                "tutor_notes": "Consistent practice cadence; push harder on DP state transitions.",
                "snapshot": f"## {u.full_name}\n- Track: {entry['cohort'].title()}\n- Focus: Graphs, DP, Trees",
                "snapshot_at": ANCHOR_NOW - timedelta(days=2),
            },
        )
        for u_i in range(4 if fast else 8):
            get_or_create(
                AIUsageLog,
                {"id": det_uuid("aiuse_ind", u.id, u_i)},
                {
                    "institution_id": None,
                    "user_id": u.id,
                    "role": "platform_user",
                    "feature": rng.choice(["hint", "chat", "code_assist"]),
                    "model": "gemini-flash-latest",
                    "provider": "gemini",
                    "prompt_tokens": rng.randint(250, 900),
                    "completion_tokens": rng.randint(150, 600),
                    "total_tokens": rng.randint(500, 1400),
                    "estimated_cost_usd": 0.0002,
                    "latency_ms": rng.randint(240, 950),
                    "success": True,
                    "created_at": dt_between(rng, entry["created_at"], ANCHOR_NOW),
                },
            )

    # 6 Monthly AI Eval Runs (2026-07 .. 2026-12)
    for m_i, m_num in enumerate([7, 8, 9, 10, 11, 12]):
        score = round(0.80 + m_i * 0.028, 3)
        get_or_create(
            AIEvalRun,
            {"id": det_uuid("aieval", m_num)},
            {
                "triggered_by_user_id": superadmin.id,
                "suite_name": "golden_v1",
                "total_cases": 50,
                "passed_cases": int(50 * score),
                "overall_score": score,
                "socratic_non_leak_rate": round(min(0.99, 0.88 + m_i * 0.02), 3),
                "tool_routing_accuracy": round(min(0.98, 0.84 + m_i * 0.025), 3),
                "hitl_enforcement_rate": 1.0,
                "citation_grounding_rate": round(min(0.97, 0.82 + m_i * 0.025), 3),
                "status": "completed",
                "details_json": [{"case": "socratic_no_solution_leak", "passed": True}],
                "duration_ms": 14200,
                "created_at": datetime(2026, m_num, 20, 10, 0, 0),
            },
        )

    # Governance: ImpersonationSession & DataExportJob
    get_or_create(
        ImpersonationSession,
        {"id": det_uuid("imp", 0)},
        {
            "admin_id": superadmin.id,
            "target_id": ctx["inst_admins"][ctx["institutions"][0].id].id,
            "reason": "Investigating reported CSV roster import mismatch (#TKT-2026-0004).",
            "started_at": ANCHOR_NOW - timedelta(days=12),
            "ended_at": ANCHOR_NOW - timedelta(days=12) + timedelta(minutes=18),
            "revoked": False,
        },
    )
    get_or_create(
        DataExportJob,
        {"id": det_uuid("dexp", 0)},
        {
            "user_id": ctx["individuals"][0]["user"].id,
            "requested_by": ctx["individuals"][0]["user"].id,
            "kind": "gdpr",
            "status": "ready",
            "file_path": "/exports/gdpr_learner01_202612.zip",
            "created_at": ANCHOR_NOW - timedelta(days=5),
            "expires_at": ANCHOR_NOW + timedelta(days=25),
        },
    )
    safe_flush()

    # =========================================================================
    # C. PLATFORM OPS, COMMS, HELP DESK, INCIDENTS, AUDIT & SECURITY LOGS
    # =========================================================================
    # 1. Platform Announcements (12 across 6 months: sent, scheduled, draft)
    p_ann_specs = [
        ("NexLab 2.4 Sandbox Upgrade — Python 3.11 & GCC 13", "info", "all", "sent", 160),
        ("Scheduled Maintenance Window (Completed)", "warning", "all", "sent", 125),
        ("New Socratic AI Copilot Guardrails for Exams", "info", "instructors", "sent", 95),
        ("Interactive ML & Data Structures Simulations Live", "info", "all", "sent", 70),
        ("Updated Enterprise Billing & GST Invoicing", "info", "institution_admins", "sent", 45),
        ("High-Concurrency Exam Proctoring Hardening", "warning", "institution_admins", "sent", 20),
        ("Year-End Coding Grand Prix Now Open!", "info", "platform_users", "sent", 2),
        ("Q1 2027 Platform Infrastructure Upgrade", "warning", "all", "scheduled", -4),
        ("Draft: Spring 2027 Curriculum Packs", "info", "instructors", "draft", 0),
    ]
    for pa_i, (title, prio, aud, st, days_ago) in enumerate(p_ann_specs):
        ts = ANCHOR_NOW - timedelta(days=days_ago) if days_ago >= 0 else ANCHOR_NOW + timedelta(days=abs(days_ago))
        get_or_create(
            PlatformAnnouncement,
            {"id": det_uuid("pann", pa_i)},
            {
                "title": title,
                "body": f"{title}. All services remain monitored 24/7 by NexLab Platform Ops.",
                "priority": prio,
                "audience_type": aud,
                "status": st,
                "recipient_count": 126 if st == "sent" else 0,
                "read_count": rng.randint(65, 118) if st == "sent" else 0,
                "scheduled_for": ts if st == "scheduled" else None,
                "sent_at": ts if st == "sent" else None,
                "created_by": superadmin.id,
                "created_at": ts - timedelta(hours=2),
            },
        )

    # 2. Institutional Announcements, Interactions & Scheduled Announcements
    for inst in ctx["institutions"]:
        inst_id = inst.id
        inst_code = inst.code
        inst_admin = ctx["inst_admins"][inst_id]
        inst_students = ctx["students"][inst_id]
        ann_items = [
            ("Welcome to 2026-2027 Virtual Labs", "normal", "general", "all", "sent", True, 165),
            ("Mid-Term Practical Exam Schedule Published", "important", "exam", "students", "sent", True, 80),
            ("Lab Slot Rescheduled — Section B", "urgent", "schedule", "students", "sent", False, 35),
            ("Winter Finals Proctoring Guidelines", "important", "exam", "all", "sent", False, 6),
            ("Upcoming Holiday Lab Closure Notice", "normal", "cancellation", "all", "scheduled", False, -3),
            ("Draft: Next Semester Orientation", "normal", "event", "instructors", "draft", False, 0),
        ]
        for a_i, (atitle, prio, cat, targ, st, pinned, days_ago) in enumerate(ann_items):
            ts = ANCHOR_NOW - timedelta(days=days_ago) if days_ago >= 0 else ANCHOR_NOW + timedelta(days=abs(days_ago))
            ann, _ = get_or_create(
                Announcement,
                {"id": det_uuid("ann", inst_code, a_i)},
                {
                    "institution_id": inst_id,
                    "author_id": inst_admin.id,
                    "author_role": "institution_admin",
                    "title": atitle,
                    "message": f"[{inst.name}] {atitle}. Please check your schedule and lab portal for details.",
                    "priority": prio,
                    "category": cat,
                    "target": targ,
                    "status": st,
                    "is_pinned": pinned,
                    "send_at": ts if st == "scheduled" else None,
                    "reach_count": len(inst_students) if st == "sent" else 0,
                    "views_count": int(len(inst_students) * 0.8) if st == "sent" else 0,
                    "likes_count": max(2, len(inst_students) // 4) if st == "sent" else 0,
                    "created_at": ts,
                    "updated_at": ts,
                },
            )
            safe_flush()
            if st == "sent":
                for st_i, u in enumerate(inst_students[:10]):
                    get_or_create(
                        AnnouncementInteraction,
                        {"announcement_id": ann.id, "user_id": u.id},
                        {
                            "id": det_uuid("anni", ann.id, u.id),
                            "liked": (st_i % 3 == 0),
                            "read_at": ts + timedelta(hours=st_i + 1),
                            "created_at": ts + timedelta(hours=st_i + 1),
                        },
                    )

        # ScheduledAnnouncements (2 per inst: 1 sent, 1 pending)
        for sa_i, (stitle, sst, offset_d) in enumerate([
            ("Weekly Attendance Digest Reminder", "sent", -14),
            ("Final Grade Lock Reminder", "pending", 4),
        ]):
            get_or_create(
                ScheduledAnnouncement,
                {"id": det_uuid("sann", inst_code, sa_i)},
                {
                    "institution_id": inst_id,
                    "created_by": inst_admin.id,
                    "title": stitle,
                    "message": f"Automated reminder for {inst.name}: {stitle}.",
                    "target": "all",
                    "send_at": ANCHOR_NOW + timedelta(days=offset_d),
                    "status": sst,
                    "sent_at": ANCHOR_NOW + timedelta(days=offset_d) if sst == "sent" else None,
                },
            )

    # 3. Help Desk: FAQArticles, SupportCannedReplies, 24 SupportTickets + Replies, PlatformIncidents
    faq_specs = [
        ("getting_started", "Getting Started", "How do I join a live lab session?", "Open your Student Dashboard and click Join Lab on any active session card.", ["join lab", "session"]),
        ("getting_started", "Getting Started", "How do I reset my password?", "Use Settings -> Security or contact your Institution Admin.", ["password", "login"]),
        ("academic_sessions", "Academic & Sessions", "How does auto-grading compute final scores?", "Weighted sum of test cases, lab report, code quality, viva, and quiz rubrics.", ["grading", "rubric"]),
        ("academic_sessions", "Academic & Sessions", "What triggers a proctoring alert?", "Repeated tab switches, exiting fullscreen, or blocked paste actions.", ["proctoring", "exam"]),
        ("billing_subscription", "Billing & Plans", "How do I upgrade from Free to Pro?", "Navigate to Billing -> Plan Tiers and submit an upgrade request.", ["billing", "pro"]),
        ("account_security", "Account & Security", "Is my code isolated during execution?", "Yes, every run executes inside a resource-capped, network-disabled sandbox.", ["sandbox", "security"]),
    ]
    for f_i, (cat, ctitle, q, a, tags) in enumerate(faq_specs):
        get_or_create(
            FAQArticle,
            {"id": det_uuid("faq", f_i)},
            {
                "category": cat,
                "category_title": ctitle,
                "question": q,
                "answer": a,
                "tags": json.dumps(tags),
                "order": f_i,
                "is_published": True,
                "helpful_count": rng.randint(15, 85),
                "unhelpful_count": rng.randint(0, 4),
            },
        )

    canned_specs = [
        ("CSV Roster Format", "technical", "/csv", "Please ensure your CSV includes headers: full_name, email, roll_number, section."),
        ("Sandbox Timeout Guidance", "technical", "/timeout", "Verify your algorithm avoids O(n^2) loops on n >= 10^5 inputs."),
        ("Billing Receipt Copy", "billing", "/invoice", "Your GST-compliant invoice PDF is available under Billing -> Invoices."),
        ("Exam Proctor Review", "academic", "/proctor", "Instructors can review and dismiss false-positive proctor events in the Integrity Queue."),
    ]
    for cr_i, (ctitle, ccat, sc, body) in enumerate(canned_specs):
        get_or_create(
            SupportCannedReply,
            {"id": det_uuid("canned", cr_i)},
            {
                "title": ctitle,
                "category": ccat,
                "shortcut": sc,
                "body": body,
                "is_active": True,
                "created_by": superadmin.id,
            },
        )

    # 24 Support Tickets across 6 months (valid ALLOWED_SUPPORT_CATEGORIES!)
    ticket_cats = ["technical", "billing", "academic", "general", "security", "ai", "account", "bug", "feature_request"]
    ticket_objs: list[SupportTicket] = []
    for t_i in range(24):
        is_inst_tkt = t_i < 16
        if is_inst_tkt:
            inst = ctx["institutions"][t_i % len(ctx["institutions"])]
            req_user = ctx["inst_admins"][inst.id] if t_i % 3 == 0 else ctx["instructors"][inst.id][0]
            req_role = req_user.role
            t_inst_id = inst.id
        else:
            req_user = ctx["individuals"][t_i % len(ctx["individuals"])]["user"]
            req_role = "platform_user"
            t_inst_id = None

        t_cat = ticket_cats[t_i % len(ticket_cats)]
        t_prio = ["low", "medium", "high", "urgent"][t_i % 4]
        t_status = "open" if t_i >= 20 else ("in_progress" if t_i >= 16 else ("closed" if t_i < 6 else "resolved"))
        created = ANCHOR_NOW - timedelta(days=max(1, (23 - t_i) * 7))
        fr_due, res_due = compute_sla_deadlines(t_prio, created)
        t_num = f"TKT-2026-{t_i + 1:04d}"

        tkt, _ = get_or_create(
            SupportTicket,
            {"ticket_number": t_num},
            {
                "id": det_uuid("tkt", t_num),
                "institution_id": t_inst_id,
                "user_id": req_user.id,
                "requester_role": req_role,
                "assigned_to_user_id": superadmin.id,
                "category": t_cat,
                "priority": t_prio,
                "status": t_status,
                "subject": f"[{t_cat.title()}] Demo Support Inquiry #{t_i + 1}",
                "message": f"Requesting assistance regarding {t_cat} workflow observed on {created.strftime('%d %b %Y')}.",
                "attachments_json": json.dumps([]),
                "context_json": json.dumps({"page": "/dashboard", "browser": "Chrome 131"}),
                "sla_first_response_due": fr_due,
                "sla_resolution_due": res_due,
                "sla_breached": (t_i in (3, 11, 19)),
                "created_at": created,
                "updated_at": created + timedelta(hours=4),
            },
        )
        ticket_objs.append(tkt)
        safe_flush()

        # 2 replies per ticket (1 external, 1 internal on even tickets)
        get_or_create(
            SupportTicketReply,
            {"id": det_uuid("tktr", t_num, 0)},
            {
                "ticket_id": tkt.id,
                "sender_id": superadmin.id,
                "sender_role": "platform_admin",
                "sender_name": superadmin.full_name,
                "body": "Thanks for reaching out — we have investigated and applied the recommended configuration.",
                "is_internal": False,
                "created_at": created + timedelta(hours=2),
            },
        )
        if t_i % 2 == 0:
            get_or_create(
                SupportTicketReply,
                {"id": det_uuid("tktr", t_num, 1)},
                {
                    "ticket_id": tkt.id,
                    "sender_id": superadmin.id,
                    "sender_role": "platform_admin",
                    "sender_name": superadmin.full_name,
                    "body": "Internal note: verified telemetry logs; no systemic regression.",
                    "is_internal": True,
                    "created_at": created + timedelta(hours=1),
                },
            )

    # 16 Platform Incidents across all 8 INCIDENT_SOURCES
    inc_sources = [
        "http_500", "docker_runner", "docker_daemon", "ai_provider",
        "ai_quota", "exam_session", "host_resource", "job_failure",
    ]
    for inc_i in range(16):
        src = inc_sources[inc_i % len(inc_sources)]
        sev = ["low", "medium", "high", "critical"][inc_i % 4]
        ist = "open" if inc_i >= 13 else ("acknowledged" if inc_i >= 10 else "resolved")
        seen_dt = ANCHOR_NOW - timedelta(days=(15 - inc_i) * 10 + 1)
        get_or_create(
            PlatformIncident,
            {"id": det_uuid("pinc", inc_i)},
            {
                "fingerprint": f"fp-{src}-{inc_i:02d}",
                "source": src,
                "severity": sev,
                "title": f"[{src}] Transient anomaly detected (#{inc_i + 1})",
                "occurrence_count": rng.randint(1, 14),
                "status": ist,
                "institution_id": ctx["institutions"][inc_i % len(ctx["institutions"])].id if inc_i % 2 == 0 else None,
                "linked_ticket_id": ticket_objs[inc_i].id if inc_i < 4 else None,
                "metadata_json": json.dumps({"region": "ap-south-1", "auto_recovered": ist == "resolved"}),
                "first_seen_at": seen_dt,
                "last_seen_at": seen_dt + timedelta(minutes=25),
            },
        )

    # 4. Notifications, AuditLogs, SecurityEvents, PlatformUserChangeRequests & EmailOTPs
    notif_types = ["session_reminder", "grade_published", "alert", "announcement", "catchup_available"]
    for inst in ctx["institutions"]:
        inst_id = inst.id
        inst_code = inst.code
        inst_admin = ctx["inst_admins"][inst_id]
        inst_students = ctx["students"][inst_id]

        for n_i, st in enumerate(inst_students[:16]):
            for k in range(3):
                nt = notif_types[(n_i + k) % len(notif_types)]
                get_or_create(
                    Notification,
                    {"id": det_uuid("notif", inst_code, st.id, k)},
                    {
                        "user_id": st.id,
                        "type": nt,
                        "title": f"{nt.replace('_', ' ').title()} — {inst.code}",
                        "message": f"Update for {st.full_name}: check your {nt.replace('_', ' ')} details.",
                        "is_read": (k < 2),
                        "created_at": ANCHOR_NOW - timedelta(days=k * 12 + 1),
                    },
                )

        # AuditLogs (24 per institution + 8 platform-level below)
        audit_actions = [
            ("create_user", "user", "low"),
            ("bulk_upload", "user", "medium"),
            ("send_announcement", "session", "low"),
            ("assign_instructor", "section", "low"),
            ("enroll_students", "section", "low"),
            ("force_logout", "user", "high"),
        ]
        for al_i in range(24):
            act, ttype, sev = audit_actions[al_i % len(audit_actions)]
            get_or_create(
                AuditLog,
                {"id": det_uuid("audit", inst_code, al_i)},
                {
                    "institution_id": inst_id,
                    "actor_id": inst_admin.id,
                    "action": act,
                    "target_type": ttype,
                    "severity": sev,
                    "detail": f"Automated 6-month audit record ({act}) at {inst.name}.",
                    "created_at": ANCHOR_NOW - timedelta(days=al_i * 7 + 1),
                },
            )

        # SecurityEvents (12 per institution)
        for se_i in range(12):
            sev = ["low", "medium", "high", "critical"][se_i % 4]
            get_or_create(
                SecurityEvent,
                {"id": det_uuid("secevt", inst_code, se_i)},
                {
                    "institution_id": inst_id,
                    "user_id": inst_students[se_i % len(inst_students)].id,
                    "user_name": inst_students[se_i % len(inst_students)].full_name,
                    "event_type": ["login_anomaly", "ai_budget_threshold_80", "proctor_lockdown_breach", "password_policy_check"][se_i % 4],
                    "title": f"Security Telemetry Event #{se_i + 1}",
                    "ip_address": f"103.21.{10 + se_i}.{40 + se_i}",
                    "location": "Bengaluru, IN",
                    "severity": sev,
                    "details": "Recorded by NexLab security telemetry pipeline.",
                    "created_at": ANCHOR_NOW - timedelta(days=se_i * 14 + 2),
                },
            )

    # Platform-scope AuditLogs
    for p_al in range(8):
        get_or_create(
            AuditLog,
            {"id": det_uuid("audit_plat", p_al)},
            {
                "institution_id": None,
                "actor_id": superadmin.id,
                "action": "update_config" if p_al % 2 == 0 else "create_user",
                "target_type": "user",
                "severity": "medium",
                "detail": f"Platform-level governance action #{p_al + 1}.",
                "created_at": ANCHOR_NOW - timedelta(days=p_al * 20 + 3),
            },
        )

    # PlatformUserChangeRequests (6 rows: approved, rejected, pending)
    for cr_i, (st, days_ago) in enumerate([
        ("approved", 90), ("approved", 55), ("rejected", 35),
        ("approved", 20), ("pending", 3), ("pending", 1),
    ]):
        inst = ctx["institutions"][cr_i % len(ctx["institutions"])]
        target_u = ctx["students"][inst.id][cr_i % len(ctx["students"][inst.id])]
        req_by = ctx["inst_admins"][inst.id]
        get_or_create(
            PlatformUserChangeRequest,
            {"id": det_uuid("pucr", cr_i)},
            {
                "user_id": target_u.id,
                "requested_by": req_by.id,
                "approved_by": superadmin.id if st != "pending" else None,
                "from_role": "student",
                "to_role": "instructor" if cr_i % 2 == 0 else "student",
                "from_institution_id": inst.id,
                "to_institution_id": inst.id,
                "reason": "Teaching Assistant elevation for lab section.",
                "status": st,
                "created_at": ANCHOR_NOW - timedelta(days=days_ago),
            },
        )

    # EmailOTPs (4 rows: 2 verified, 2 expired)
    for o_i in range(4):
        is_exp = o_i >= 2
        get_or_create(
            EmailOTP,
            {"id": det_uuid("otp", o_i)},
            {
                "email": f"onboarding{o_i}@nexlab.demo",
                "purpose": "individual_register" if o_i % 2 == 0 else "institution_register",
                "code_hash": EmailOTP.hash_code("123456"),
                "receipt_hash": EmailOTP.hash_receipt(f"receipt-demo-{o_i}"),
                "verified": (not is_exp),
                "expires_at": ANCHOR_NOW - timedelta(days=10) if is_exp else ANCHOR_NOW + timedelta(minutes=10),
                "verified_at": None if is_exp else ANCHOR_NOW - timedelta(minutes=2),
            },
        )

    safe_flush()
    return ctx


# ============================================================================
# CLI ENTRYPOINT & VERIFICATION
# ============================================================================

"""
NexLab Master Platform Demo Seed CLI
====================================

Seeds a complete, realistic 6-month (2026-06-27 to 2026-12-27) demo dataset
covering all 5 NexLab roles and every major domain:
  - 1 Platform Super Admin (`superadmin@nexlab.io` / `Admin@1234`)
  - 3 Institutions (NDU Pro, BIT Enterprise, SCA Starter/Past-Due) with
    8 departments, 8 batches, 16 sections, 10 subjects, 3 admins,
    12 instructors, and 60 institutional students
  - 50 Individual Learners (`learner01..50@nexlab.demo` / `Demo@1234`) across
    4 behavioral cohorts (Power, Steady, Casual/Churning, Newcomer)
  - 150 real coding problems + 48 real interactive simulations + 5 study plans
  - 6 months of lab sessions (ended, live active, scheduled), attendance,
    submissions, grades, vivas, proctored exams, proctor events, feedback
  - 6 months of analytics snapshots, rankings, interventions, AI usage/budget
    alerts/approvals/copilot sessions, billing invoices, support tickets,
    platform incidents, announcements, and audit/security logs.

Usage:
  cd backend
  python3 database/seed_master_demo.py                # Idempotent full seed
  python3 database/seed_master_demo.py --fast         # Lighter catalog for CI
  python3 database/seed_master_demo.py --reset        # Drop & recreate tables first
  python3 database/seed_master_demo.py --verify       # Run post-seed integrity checks
"""


import argparse
import os
import sys
import time
from pathlib import Path

# Ensure backend/ is on sys.path when invoked from repo root or backend/
BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from sqlalchemy import inspect, text

from app import create_app
from app.db_rls import rls_bypass_context
from app.extensions import db
import app.models  # noqa: F401 — ensure all 108 models are registered on metadata








PRESERVED_TABLES = {
    "alembic_version",
    "platform_courses",
    "platform_exercises",
    "practice_problems",
    "practice_test_cases",
    "practice_study_plans",
    "practice_plan_sections",
    "groq_usage",
    "platform_metrics_daily",
}


def _safe_reset_postgres() -> None:
    """Truncate non-preserved tables while keeping Alembic, FORCE RLS policies,
    pg_trgm/pgvector indexes, helper tables, and existing courses/practice library."""
    inspector = inspect(db.engine)
    existing_tables = sorted(inspector.get_table_names(schema="public"))
    to_truncate = [t for t in existing_tables if t not in PRESERVED_TABLES]
    if not to_truncate:
        return
    quoted = ", ".join(f'"{t}"' for t in to_truncate)
    with rls_bypass_context(db.session):
        db.session.execute(text(f"TRUNCATE TABLE {quoted} RESTART IDENTITY CASCADE"))
        db.session.commit()
    print(f"[MASTER SEED] Truncated {len(to_truncate)} tables; preserved: {sorted(PRESERVED_TABLES & set(existing_tables))}")


def _verify_database() -> dict[str, int]:
    """Verify table counts and key relational invariants after seeding."""
    inspector = inspect(db.engine)
    tables = sorted(inspector.get_table_names())
    counts: dict[str, int] = {}
    non_empty = 0
    for tbl in tables:
        cnt = db.session.execute(text(f'SELECT COUNT(*) FROM "{tbl}"')).scalar() or 0
        counts[tbl] = int(cnt)
        if cnt > 0:
            non_empty += 1

    # Core assertions matching the user's requested demo scale
    assert counts.get("institutions", 0) >= 3, f"Expected >=3 institutions, got {counts.get('institutions')}"
    ind_count = db.session.execute(
        text("SELECT COUNT(*) FROM users WHERE role = 'platform_user'")
    ).scalar() or 0
    stu_count = db.session.execute(
        text("SELECT COUNT(*) FROM users WHERE role = 'student'")
    ).scalar() or 0
    instr_count = db.session.execute(
        text("SELECT COUNT(*) FROM users WHERE role = 'instructor'")
    ).scalar() or 0
    assert ind_count >= 50, f"Expected >=50 individual learners, got {ind_count}"
    assert stu_count >= 60, f"Expected >=60 institutional students, got {stu_count}"
    assert instr_count >= 12, f"Expected >=12 instructors, got {instr_count}"
    assert counts.get("practice_submissions", 0) >= 500, "Expected rich 6-month practice submissions"
    assert counts.get("lab_sessions", 0) >= 30, "Expected rich 6-month lab sessions"
    assert counts.get("ai_usage_log", 0) >= 200, "Expected 6-month AI usage telemetry"
    assert counts.get("institution_daily_kpis", 0) >= 60, "Expected 6-month KPI snapshots"

    if db.engine.dialect.name == "postgresql":
        pol_cnt = db.session.execute(text("SELECT COUNT(*) FROM pg_policies WHERE schemaname = 'public'")).scalar() or 0
        print(f"\n[VERIFY] PostgreSQL RLS policies intact: {pol_cnt}")
        if "alembic_version" in tables:
            ver = [r[0] for r in db.session.execute(text("SELECT version_num FROM alembic_version")).fetchall()]
            print(f"[VERIFY] Alembic version: {ver}")

    print(f"[VERIFY] {non_empty}/{len(tables)} tables populated cleanly.")
    print(
        f"[VERIFY] Users: 1 platform_admin, 3 institution_admin, "
        f"{instr_count} instructors, {stu_count} students, {ind_count} individual learners."
    )
    key_tables = [
        "institutions", "users", "departments", "batches", "sections", "subjects",
        "experiments", "lab_sessions", "session_attendance", "code_attempts", "grades",
        "exams", "exam_attempts", "proctor_events", "practice_problems", "practice_test_cases",
        "practice_study_plans", "practice_plan_sections", "practice_submissions",
        "platform_courses", "platform_exercises", "platform_progress", "issued_certificates",
        "institution_daily_kpis", "student_metric_snapshots", "rank_snapshots", "interventions",
        "ai_usage_log", "ai_approval_requests", "ai_budget_alerts", "admin_chat_sessions",
        "invoices", "webhook_events", "support_tickets", "platform_incidents", "announcements",
        "audit_logs", "platform_metrics_daily",
    ]
    print("[VERIFY] Key Table Row Counts:")
    for t in key_tables:
        if t in counts:
            print(f"  - {t:<28} {counts[t]:>6}")
    return counts


def run_master_seed(reset: bool = False, fast: bool = False, verify: bool = False) -> None:
    t0 = time.time()
    app = create_app()
    with app.app_context():
        is_pg = db.engine.dialect.name == "postgresql"
        if reset:
            if is_pg:
                print("[MASTER SEED] --reset requested on PostgreSQL: safe TRUNCATE (preserving Alembic, RLS, courses & practice library)...")
                _safe_reset_postgres()
            else:
                print("[MASTER SEED] --reset requested on SQLite: dropping and recreating all schema tables...")
                db.drop_all()
                db.create_all()
        elif not is_pg:
            db.create_all()

        with rls_bypass_context(db.session):
            print("[Phase 1/4] Seeding platform defaults, 3 institutions, 60 students, 50 individual learners & billing...")
            ctx = seed_phase1()
            db.session.commit()

            print("[Phase 2/4] Seeding practice problems, courses, 48 simulations & 6-month individual activity...")
            ctx = seed_phase2(ctx, fast=fast)
            db.session.commit()

            print("[Phase 3/4] Seeding institutional labs, 6-month sessions, submissions, grades, exams & proctoring...")
            ctx = seed_phase3(ctx, fast=fast)
            db.session.commit()

            print("[Phase 4/4] Seeding 6-month analytics snapshots, rankings, interventions, AI telemetry & platform ops...")
            ctx = seed_phase4(ctx, fast=fast)
            db.session.commit()

            if verify:
                _verify_database()

    elapsed = time.time() - t0
    print(f"\n[MASTER SEED] Completed in {elapsed:.2f}s!")
    print("Demo Login Credentials:")
    print(f"  - Platform Super Admin : superadmin@nexlab.io      / {ADMIN_PASSWORD}")
    print(f"  - Institution Admin    : admin@ndu.nexlab.demo     / {DEMO_PASSWORD}  (also @bit, @sca)")
    print(f"  - Instructor           : prof.sharma@ndu.nexlab.demo / {DEMO_PASSWORD}")
    print(f"  - Institutional Student: student01@ndu.nexlab.demo / {DEMO_PASSWORD}")
    print(f"  - Individual Learner   : learner01@nexlab.demo     / {DEMO_PASSWORD}  (learner01..learner50)")


def main() -> None:
    parser = argparse.ArgumentParser(description="Seed the complete 6-month NexLab demo platform dataset.")
    parser.add_argument("--reset", action="store_true", help="Drop and recreate all tables before seeding.")
    parser.add_argument("--fast", action="store_true", help="Use a lighter dataset size for fast smoke testing.")
    parser.add_argument("--verify", action="store_true", help="Run post-seed row count and integrity assertions.")
    args = parser.parse_args()
    run_master_seed(reset=args.reset, fast=args.fast, verify=args.verify)


if __name__ == "__main__":
    main()
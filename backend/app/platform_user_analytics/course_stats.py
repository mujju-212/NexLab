"""
Platform User Course Statistics & Certificate Eligibility Engine
Computes per-course completion %, exercises solved/total, XP earned,
and certificate eligibility (100% completion) across the curated catalog.
"""
from datetime import datetime
from typing import Dict, Any, List, Optional
from collections import defaultdict

from app.extensions import db
from app.models.platform_content import PlatformCourse, PlatformExercise, PlatformProgress


def get_user_course_analytics(user_id: str, read_only: bool = False) -> Dict[str, Any]:
    """
    Computes comprehensive course progress rollups and certificate eligibility
    for a free / self-signup user across all published courses.
    When read_only=True, never inserts or commits IssuedCertificate rows.
    """
    # 1. Fetch all published courses ordered by order_index
    courses = PlatformCourse.query.filter_by(is_published=True).order_by(PlatformCourse.order_index.asc()).all()

    # 2. Fetch all progress records for this user
    progress_records = PlatformProgress.query.filter_by(user_id=user_id).all()
    prog_by_course = defaultdict(list)
    for p in progress_records:
        prog_by_course[p.course_id].append(p)

    course_items: List[Dict[str, Any]] = []
    total_exercises_catalog = 0
    total_exercises_solved = 0
    total_course_xp = 0
    enrolled_count = 0
    completed_count = 0
    certificates: List[Dict[str, Any]] = []

    for course in courses:
        # Exercises in this course
        published_exercises = course.exercises.filter_by(is_published=True).all()
        published_ex_ids = {ex.id for ex in published_exercises}
        exercise_count = len(published_exercises)
        total_exercises_catalog += exercise_count

        total_xp_possible = sum(ex.xp_reward or 0 for ex in published_exercises)

        user_progs = [p for p in prog_by_course.get(course.id, []) if p.exercise_id in published_ex_ids]
        solved_progs = [p for p in user_progs if p.status in ('solved', 'completed')]
        attempted_progs = [p for p in user_progs if p.status == 'attempted']

        solved_count = len(solved_progs)
        attempted_count = len(attempted_progs)
        course_xp = sum(p.xp_earned or 0 for p in user_progs)

        total_exercises_solved += solved_count
        total_course_xp += course_xp

        pct = round((float(solved_count) / max(1, float(exercise_count))) * 100.0, 1) if exercise_count > 0 else 0.0
        cert_eligible = (exercise_count > 0 and solved_count >= exercise_count)

        if solved_count > 0 or attempted_count > 0:
            enrolled_count += 1

        clean_title = (course.title or '').replace('\ufffd', '-').strip()

        completed_at = None
        if cert_eligible:
            completed_count += 1
            solved_times = [p.solved_at for p in solved_progs if p.solved_at]
            completed_dt = max(solved_times) if solved_times else datetime.utcnow()
            completed_at = completed_dt.isoformat()
            from app.models.user import User as _User
            _u = _User.query.get(user_id)
            _recipient = (_u.full_name if _u and _u.full_name else 'Learner')
            tpl = None
            if read_only:
                from app.models.certificates import IssuedCertificate
                cert_row = IssuedCertificate.query.filter_by(
                    user_id=user_id,
                    course_slug=course.slug,
                    track_type='course',
                ).first()
                cert_id = cert_row.certificate_code if cert_row else None
                issuer_name = 'NexLab Academy'
                signatory_name = 'NexLab Academic Team'
                signatory_title = 'Director of Curriculum'
                accent_color = '#312e81'
            else:
                from app.services.certificate_renderer import ensure_issued_certificate
                try:
                    cert_row, tpl = ensure_issued_certificate(
                        user_id=user_id,
                        recipient_name=_recipient,
                        course_slug=course.slug,
                        course_title=clean_title,
                        track_type='course',
                        institution_id=_u.institution_id if _u else None,
                        issued_at=completed_dt,
                        commit=True,
                    )
                    cert_id = cert_row.certificate_code
                    issuer_name = tpl.issuer_name if tpl and tpl.issuer_name else 'NexLab Academy'
                    signatory_name = tpl.signatory_name if tpl and tpl.signatory_name else 'NexLab Academic Team'
                    signatory_title = tpl.signatory_title if tpl and tpl.signatory_title else 'Director of Curriculum'
                    accent_color = tpl.accent_color if tpl and tpl.accent_color else '#312e81'
                except Exception:
                    db.session.rollback()
                    cert_id = None
                    issuer_name = 'NexLab Academy'
                    signatory_name = 'NexLab Academic Team'
                    signatory_title = 'Director of Curriculum'
                    accent_color = '#312e81'
            if cert_id:
                certificates.append({
                    'certificate_id': cert_id,
                    'course_id': course.id,
                    'course_title': clean_title,
                    'course_slug': course.slug,
                    'recipient_name': _recipient,
                    'issuer_name': issuer_name,
                    'signatory_name': signatory_name,
                    'signatory_title': signatory_title,
                    'accent_color': accent_color,
                    'layout_style': getattr(tpl, 'layout_style', None) or 'executive_parchment',
                    'exercise_count': exercise_count,
                    'difficulty': course.difficulty,
                    'completed_at': completed_at,
                    'verification_slug': cert_id,
                    'verify_url': f"/verify/{cert_id}",
                    'download_url': f"/api/platform-user/courses/{course.id}/certificate",
                    'type': 'course',
                })
        else:
            cert_id = None

        course_items.append({
            'id': course.id,
            'slug': course.slug,
            'title': clean_title,
            'description': course.description,
            'thumbnail_url': course.thumbnail_url,
            'difficulty': course.difficulty,
            'tags': course.tags or [],
            'language': course.language,
            'exercise_count': exercise_count,
            'solved_count': solved_count,
            'attempted_count': attempted_count,
            'xp_earned': course_xp,
            'total_xp_possible': total_xp_possible,
            'completion_pct': pct,
            'cert_eligible': cert_eligible,
            'certificate_id': cert_id,
            'completed_at': completed_at,
        })

    # Also blend completed Study Plan certificates
    try:
        from app.models.practice import StudyPlan, StudyPlanProgress
        completed_plans = (
            db.session.query(StudyPlanProgress, StudyPlan)
            .join(StudyPlan, StudyPlanProgress.plan_id == StudyPlan.id)
            .filter(StudyPlanProgress.student_id == user_id, StudyPlanProgress.completed_at.isnot(None))
            .all()
        )
        from app.models.user import User as _User
        _u = _User.query.get(user_id)
        _recipient = (_u.full_name if _u and _u.full_name else 'Learner')
        for prog, plan in completed_plans:
            tpl = None
            if read_only:
                from app.models.certificates import IssuedCertificate
                cert_row = IssuedCertificate.query.filter_by(
                    user_id=user_id,
                    course_slug=plan.slug,
                    track_type='study_plan',
                ).first()
                if not cert_row:
                    continue
                plan_cert_id = cert_row.certificate_code
            else:
                from app.services.certificate_renderer import ensure_issued_certificate
                cert_row, tpl = ensure_issued_certificate(
                    user_id=user_id,
                    recipient_name=_recipient,
                    course_slug=plan.slug,
                    course_title=plan.title,
                    track_type='study_plan',
                    institution_id=_u.institution_id if _u else None,
                    issued_at=prog.completed_at or datetime.utcnow(),
                    commit=True,
                )
                plan_cert_id = cert_row.certificate_code
            certificates.append({
                'certificate_id': plan_cert_id,
                'course_id': plan.id,
                'course_title': f"Study Plan: {plan.title}",
                'course_slug': plan.slug,
                'recipient_name': _recipient,
                'issuer_name': tpl.issuer_name if tpl and tpl.issuer_name else 'NexLab Academy',
                'signatory_name': tpl.signatory_name if tpl and tpl.signatory_name else 'NexLab Academic Team',
                'signatory_title': tpl.signatory_title if tpl and tpl.signatory_title else 'Director of Curriculum',
                'accent_color': tpl.accent_color if tpl and tpl.accent_color else '#312e81',
                'completed_at': (prog.completed_at.isoformat() + 'Z') if prog.completed_at else datetime.utcnow().isoformat(),
                'verification_slug': plan_cert_id,
                'verify_url': f"/verify/{plan_cert_id}",
                'download_url': f"/api/practice/plans/{plan.id}/certificate",
                'type': 'study_plan',
            })
    except Exception:
        pass

    # Sort courses: active with progress first, then alphabetical or order_index
    course_items.sort(key=lambda c: (c['completion_pct'] == 0, -c['completion_pct']))

    now = datetime.utcnow()
    month_start = datetime(now.year, now.month, 1)
    courses_active_this_month = sum(
        1 for c in courses
        if any(
            (p.solved_at and p.solved_at >= month_start) or
            (p.created_at and p.created_at >= month_start) or
            (p.updated_at and p.updated_at >= month_start)
            for p in prog_by_course.get(c.id, [])
        )
    )
    enrolled_this_month = courses_active_this_month
    completed_pct = round((float(completed_count) / float(enrolled_count)) * 100.0) if enrolled_count > 0 else 0

    overall_pct = round((float(total_exercises_solved) / max(1, float(total_exercises_catalog))) * 100.0, 1)

    return {
        'total_courses': len(courses),
        'enrolled_courses': enrolled_count,
        'enrolled_this_month': enrolled_this_month,
        'completed_courses': completed_count,
        'completed_pct': completed_pct,
        'active_courses': enrolled_count,
        'total_exercises_catalog': total_exercises_catalog,
        'total_exercises_solved': total_exercises_solved,
        'total_course_xp': total_course_xp,
        'overall_completion_pct': overall_pct,
        'certificates': certificates,
        'courses': course_items,
    }

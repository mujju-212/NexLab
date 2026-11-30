"""
Institution Admin Autonomous AI Tool Suite for NexLab.

All tools strictly enforce `institution_id` scoping so no cross-tenant reads
or mutations can ever occur.

Covers:
  - CSV/Excel spreadsheet inspection & repair workflow (`InstitutionDocument` + `csv_repair_service`)
  - Confirmed bulk user import with plan quota enforcement & audit logging
  - Deep institution analytics (`overview`, `student_achievements`, `proctoring`,
    `instructors`, `engagement`, `billing_quotas`)
  - Custom Docker environment requests (`EnvironmentProfile`)
  - Institution help/support tickets (`SupportTicket`)

Exported registry `EXTRA_INSTITUTION_ADMIN_TOOLS` matches `role_tools.py`'s exact
3-tuple format: `tool_name -> (callable, description, 'both')`.
"""
import json
import logging
import os
import re
import uuid
from datetime import datetime, timedelta

from flask import g
from sqlalchemy import func, desc

from app.extensions import db
from app.institution.audit import write_audit
from app.models.user import User
from app.models.institution import Institution
from app.models.academic import Department
from app.models.subject import EnvironmentProfile, Subject
from app.models.help import SupportTicket, compute_sla_deadlines
from app.models.plan_catalog import PlanTier
from app.models.admin_copilot import InstitutionDocument
from app.models.practice import StudentXP, PracticeSubmission
from app.models.knowledge import StudentRanking
from app.models.certificates import IssuedCertificate
from app.models.proctor_event import ProctorEvent
from app.models.grading import Grade
from app.models.session import LabSession
from app.models.ai_usage import AIUsageLog

log = logging.getLogger(__name__)


def _resolve_inst_id(institution_id=None) -> str | None:
    return institution_id or getattr(g, 'institution_id', None)


def _resolve_user_id(user_id=None) -> str | None:
    return user_id or getattr(g, 'user_id', None)


def _to_int(value, default: int = 30) -> int:
    if value is None or isinstance(value, bool):
        return default
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _coerce_str(value, default: str = '') -> str:
    if value is None or isinstance(value, bool):
        return default
    return str(value).strip() or default


def _slugify(name: str) -> str:
    slug = re.sub(r'[^a-z0-9]+', '-', (name or '').lower()).strip('-')
    return slug[:40] or f"env-{uuid.uuid4().hex[:6]}"


def _parse_packages(raw) -> list[str]:
    if not raw:
        return []
    if isinstance(raw, (list, tuple)):
        return [str(p).strip() for p in raw if str(p).strip()]
    return [p.strip() for p in re.split(r'[,\n;]+', str(raw)) if p.strip()]


def _get_plan_tier_for_institution(inst: Institution) -> PlanTier | None:
    return PlanTier.query.filter_by(
        scope='institution',
        key=(inst.plan or 'free').lower().strip(),
    ).first()


# ──────────────────────────────────────────────────────────────────────────────
# 1. Spreadsheet Inspection & Repair (pre-import confirmation step)
# ──────────────────────────────────────────────────────────────────────────────

def institution_inspect_and_repair_spreadsheet(
    attachment_id: str = None,
    filename: str = '',
    default_role: str = 'student',
    institution_id: str = None,
    user_id: str = None,
    **kw,
) -> dict:
    """Inspect and auto-repair the latest uploaded CSV/Excel file for bulk user import."""
    iid = _resolve_inst_id(institution_id)
    uid = _resolve_user_id(user_id)
    if not iid:
        return {'success': False, 'error': 'institution_id is required (institution-scoped tool).'}

    q = InstitutionDocument.query.filter(
        InstitutionDocument.institution_id == iid,
        InstitutionDocument.doc_type.in_(['csv', 'xlsx', 'xls']),
    )
    if attachment_id:
        doc = q.filter(InstitutionDocument.id == str(attachment_id).strip()).first()
    elif filename:
        doc = q.filter(InstitutionDocument.filename.ilike(f"%{filename.strip()}%")).order_by(
            desc(InstitutionDocument.created_at)
        ).first()
    else:
        if uid:
            doc = q.filter(InstitutionDocument.uploaded_by == uid).order_by(
                desc(InstitutionDocument.created_at)
            ).first()
            if not doc:
                doc = q.order_by(desc(InstitutionDocument.created_at)).first()
        else:
            doc = q.order_by(desc(InstitutionDocument.created_at)).first()

    if not doc:
        return {
            'success': False,
            'error': 'No uploaded CSV/Excel spreadsheet found for your institution. Please upload a .csv or .xlsx file first.',
        }

    def _resolve_safe_upload_path(raw_path: str | None) -> str | None:
        if not raw_path:
            return None
        try:
            from flask import current_app
            upload_root = os.path.join(current_app.root_path, '..', 'uploads', 'institution_docs')
        except Exception:
            upload_root = os.path.abspath(
                os.path.join(os.path.dirname(__file__), '..', '..', 'uploads', 'institution_docs')
            )
        real_root = os.path.realpath(upload_root)
        real_target = os.path.realpath(raw_path)
        try:
            if os.path.commonpath([real_root, real_target]) != real_root:
                return None
        except ValueError:
            return None
        return real_target

    safe_file_path = _resolve_safe_upload_path(doc.file_path)
    if not safe_file_path:
        return {
            'success': False,
            'error': f"Attachment '{doc.filename}' path is outside the allowed upload directory.",
            'attachment_id': doc.id,
        }

    if not os.path.exists(safe_file_path):
        return {
            'success': False,
            'error': f"Attachment '{doc.filename}' file is missing on disk.",
            'attachment_id': doc.id,
        }

    try:
        from app.ai.csv_repair_service import inspect_and_repair_spreadsheet
    except ImportError as exc:
        return {
            'success': False,
            'error': f"csv_repair_service is not available yet: {exc}",
            'attachment_id': doc.id,
            'filename': doc.filename,
        }

    try:
        with open(safe_file_path, 'rb') as f:
            file_bytes = f.read()
        result = inspect_and_repair_spreadsheet(
            raw_bytes=file_bytes,
            filename=doc.filename,
            default_role=_coerce_str(default_role, 'student').lower(),
            institution_id=iid,
        )
    except Exception as exc:
        log.warning('[institution_admin_tools] inspect_and_repair_spreadsheet failed: %s', exc)
        return {
            'success': False,
            'error': f"Failed to inspect spreadsheet '{doc.filename}': {exc}",
            'attachment_id': doc.id,
        }

    cleaned_rows = result.get('cleaned_rows') or result.get('rows') or []
    preview_rows = result.get('preview_rows') or cleaned_rows[:10]
    return {
        'success': True,
        'attachment_id': doc.id,
        'filename': doc.filename,
        'default_role': _coerce_str(default_role, 'student').lower(),
        'total_rows': result.get('total_rows', len(cleaned_rows)),
        'preview_rows': preview_rows,
        'repairs_applied': result.get('repairs_applied', []),
        'issues': result.get('issues', []),
        'quota_check': result.get('quota_check', {}),
        'requires_confirmation': True,
        'confirmation_payload': {
            'action': 'institution_bulk_import_users_confirmed',
            'attachment_id': doc.id,
            'filename': doc.filename,
            'default_role': _coerce_str(default_role, 'student').lower(),
            'cleaned_rows': cleaned_rows,
        },
        'message': (
            f"Inspected '{doc.filename}' ({len(cleaned_rows)} cleaned rows ready). "
            "Review repairs/issues and confirm to commit the bulk import."
        ),
    }


# ──────────────────────────────────────────────────────────────────────────────
# 2. Confirmed Bulk User Import
# ──────────────────────────────────────────────────────────────────────────────

def institution_bulk_import_users_confirmed(
    cleaned_rows: list = None,
    default_role: str = 'student',
    institution_id: str = None,
    user_id: str = None,
    **kw,
) -> dict:
    """Commit a user-approved cleaned bulk user import with quota checks and audit logging."""
    iid = _resolve_inst_id(institution_id)
    uid = _resolve_user_id(user_id)
    if not iid:
        return {'success': False, 'error': 'institution_id is required (institution-scoped tool).'}
    if not cleaned_rows or not isinstance(cleaned_rows, list):
        return {'success': False, 'error': 'cleaned_rows list is required to commit bulk user import.'}

    inst = db.session.get(Institution, iid)
    if not inst:
        return {'success': False, 'error': 'Institution not found.'}

    role_default = _coerce_str(default_role, 'student').lower()
    if role_default not in ('student', 'instructor', 'ta'):
        role_default = 'student'

    # Enforce student_quota / instructor_quota from custom limits or PlanTier
    # (only count committable rows that are not flagged needs_review)
    tier = _get_plan_tier_for_institution(inst)
    custom_limits = inst.get_custom_limits()
    student_quota = custom_limits.get('students_limit')
    if student_quota is None:
        student_quota = tier.students_limit if tier else None
    instructor_quota = custom_limits.get('instructors_limit')
    if instructor_quota is None:
        instructor_quota = tier.instructors_limit if tier else None

    curr_students = User.query.filter_by(institution_id=iid, role='student', is_active=True).count()
    curr_instructors = User.query.filter(
        User.institution_id == iid,
        User.role.in_(['instructor', 'ta']),
        User.is_active.is_(True),
    ).count()

    committable = [r for r in cleaned_rows if isinstance(r, dict) and not r.get('needs_review')]
    incoming_students = sum(1 for r in committable if str(r.get('role') or role_default).lower() == 'student')
    incoming_instructors = sum(1 for r in committable if str(r.get('role') or role_default).lower() in ('instructor', 'ta'))

    if student_quota is not None and (curr_students + incoming_students) > int(student_quota):
        return {
            'success': False,
            'error': (
                f"Student quota exceeded: current {curr_students} + import {incoming_students} "
                f"> limit {student_quota}. Upgrade your plan or reduce the batch."
            ),
            'quota_check': {
                'student_quota': student_quota,
                'current_students': curr_students,
                'incoming_students': incoming_students,
            },
        }
    if instructor_quota is not None and (curr_instructors + incoming_instructors) > int(instructor_quota):
        return {
            'success': False,
            'error': (
                f"Instructor quota exceeded: current {curr_instructors} + import {incoming_instructors} "
                f"> limit {instructor_quota}. Upgrade your plan or reduce the batch."
            ),
            'quota_check': {
                'instructor_quota': instructor_quota,
                'current_instructors': curr_instructors,
                'incoming_instructors': incoming_instructors,
            },
        }

    try:
        from app.ai.csv_repair_service import commit_cleaned_user_import
    except ImportError as exc:
        return {'success': False, 'error': f"csv_repair_service is not available yet: {exc}"}

    try:
        result = commit_cleaned_user_import(
            institution_id=iid,
            actor_user_id=uid,
            cleaned_rows=cleaned_rows,
            default_role=role_default,
        )
    except Exception as exc:
        db.session.rollback()
        log.warning('[institution_admin_tools] commit_cleaned_user_import failed: %s', exc)
        return {'success': False, 'error': f"Bulk user import failed: {exc}"}

    # Note: csv_repair_service.commit_cleaned_user_import writes the single canonical
    # AuditLog entry containing batch_id and created_user_ids rollback manifest.
    created = result.get('created_count', result.get('created', 0))
    skipped = result.get('skipped_count', result.get('skipped', 0))
    return {
        'success': True,
        'batch_id': result.get('batch_id'),
        'created_count': created,
        'skipped_count': skipped,
        'skipped_needs_review_count': result.get('skipped_needs_review_count', len(result.get('skipped_needs_review') or [])),
        'skipped_privileged_count': result.get('skipped_privileged_count', len(result.get('skipped_privileged') or [])),
        'onboarding_instructions': result.get('onboarding_instructions', ''),
        'details': result,
        'message': (
            f"Bulk import completed (batch {result.get('batch_id')}): "
            f"{created} users created, {skipped} skipped."
        ),
    }


# ──────────────────────────────────────────────────────────────────────────────
# 3. Deep Institution Analytics
# ──────────────────────────────────────────────────────────────────────────────

def institution_deep_analytics(
    focus: str = 'overview',
    department_name: str = '',
    days: int = 30,
    institution_id: str = None,
    **kw,
) -> dict:
    """Strictly institution-scoped analytics across 6 operational focuses."""
    iid = _resolve_inst_id(institution_id)
    if not iid:
        return {'success': False, 'error': 'institution_id is required (institution-scoped tool).'}

    inst = db.session.get(Institution, iid)
    if not inst:
        return {'success': False, 'error': 'Institution not found.'}

    f = _coerce_str(focus, 'overview').lower()
    window = max(1, min(_to_int(days, 30), 365))
    since = datetime.utcnow() - timedelta(days=window)

    dept = None
    if department_name:
        dept = Department.query.filter(
            Department.institution_id == iid,
            Department.name.ilike(f"%{department_name.strip()}%"),
        ).first()

    def _base_user_q(role: str = None):
        q = User.query.filter_by(institution_id=iid, is_active=True)
        if role:
            q = q.filter(User.role == role)
        if dept:
            q = q.filter(User.department_id == dept.id)
        return q

    if f == 'student_achievements':
        stu_q = db.session.query(
            User.id, User.full_name, User.roll_number,
            StudentXP.total_xp, StudentXP.level, StudentXP.level_name,
            StudentXP.problems_solved, StudentXP.streak_days,
        ).join(StudentXP, StudentXP.student_id == User.id).filter(
            User.institution_id == iid, User.role == 'student', User.is_active.is_(True)
        )
        if dept:
            stu_q = stu_q.filter(User.department_id == dept.id)
        top_xp = stu_q.order_by(desc(StudentXP.total_xp)).limit(10).all()

        top_rankings = db.session.query(
            User.id, User.full_name,
            func.avg(StudentRanking.rank_score).label('avg_rank_score'),
        ).join(StudentRanking, StudentRanking.student_id == User.id).filter(
            StudentRanking.institution_id == iid,
            *([] if not dept else [User.department_id == dept.id]),
        ).group_by(User.id, User.full_name).order_by(desc('avg_rank_score')).limit(10).all()

        certs_q = IssuedCertificate.query.filter(
            IssuedCertificate.institution_id == iid,
            IssuedCertificate.status == 'active',
        )
        if dept:
            certs_q = certs_q.join(User, User.id == IssuedCertificate.user_id).filter(User.department_id == dept.id)
        certs_issued = certs_q.count()

        return {
            'success': True,
            'focus': f,
            'department': dept.name if dept else 'All Departments',
            'certificates_issued': certs_issued,
            'top_students_by_xp': [
                {
                    'student_id': r.id,
                    'name': r.full_name,
                    'roll_number': r.roll_number,
                    'total_xp': int(r.total_xp or 0),
                    'level': int(r.level or 1),
                    'level_name': r.level_name,
                    'problems_solved': int(r.problems_solved or 0),
                    'streak_days': int(r.streak_days or 0),
                }
                for r in top_xp
            ],
            'top_students_by_ranking': [
                {
                    'student_id': r.id,
                    'name': r.full_name,
                    'avg_rank_score': round(float(r.avg_rank_score or 0.0), 1),
                }
                for r in top_rankings
            ],
        }

    if f == 'proctoring':
        pq = ProctorEvent.query.filter(
            ProctorEvent.institution_id == iid,
            ProctorEvent.recorded_at >= since,
        )
        by_type_q = db.session.query(ProctorEvent.event_type, func.count(ProctorEvent.id)).filter(
            ProctorEvent.institution_id == iid,
            ProctorEvent.recorded_at >= since,
        )
        by_sev_q = db.session.query(ProctorEvent.severity, func.count(ProctorEvent.id)).filter(
            ProctorEvent.institution_id == iid,
            ProctorEvent.recorded_at >= since,
        )
        if dept:
            pq = pq.join(User, User.id == ProctorEvent.student_id).filter(User.department_id == dept.id)
            by_type_q = by_type_q.join(User, User.id == ProctorEvent.student_id).filter(User.department_id == dept.id)
            by_sev_q = by_sev_q.join(User, User.id == ProctorEvent.student_id).filter(User.department_id == dept.id)
        events_total = pq.count()
        by_type = dict(by_type_q.group_by(ProctorEvent.event_type).all())
        by_severity = dict(by_sev_q.group_by(ProctorEvent.severity).all())
        top_offenders = db.session.query(
            User.id, User.full_name, func.count(ProctorEvent.id).label('event_count')
        ).join(ProctorEvent, ProctorEvent.student_id == User.id).filter(
            ProctorEvent.institution_id == iid,
            ProctorEvent.recorded_at >= since,
            *([] if not dept else [User.department_id == dept.id]),
        ).group_by(User.id, User.full_name).order_by(desc('event_count')).limit(10).all()

        return {
            'success': True,
            'focus': f,
            'window_days': window,
            'department': dept.name if dept else 'All Departments',
            'total_events': events_total,
            'by_event_type': {str(k): int(v) for k, v in by_type.items()},
            'by_severity': {str(k or 'unknown'): int(v) for k, v in by_severity.items()},
            'top_students_flagged': [
                {'student_id': r.id, 'name': r.full_name, 'event_count': int(r.event_count)}
                for r in top_offenders
            ],
        }

    if f == 'instructors':
        instructors = _base_user_q('instructor').limit(50).all()
        inst_ids = [u.id for u in instructors]
        grades_map = {}
        if inst_ids:
            g_rows = db.session.query(
                Grade.graded_by, func.count(Grade.id)
            ).filter(
                Grade.graded_by.in_(inst_ids),
                Grade.graded_at >= since,
            ).group_by(Grade.graded_by).all()
            grades_map = {gid: int(c) for gid, c in g_rows}

        total_graded = sum(grades_map.values())
        return {
            'success': True,
            'focus': f,
            'window_days': window,
            'department': dept.name if dept else 'All Departments',
            'active_instructors': len(instructors),
            'total_grades_recorded_window': total_graded,
            'grading_velocity_per_day': round(total_graded / window, 2),
            'instructors': [
                {
                    'instructor_id': u.id,
                    'name': u.full_name,
                    'email': u.email,
                    'grades_recorded_window': grades_map.get(u.id, 0),
                    'last_login': u.last_login.isoformat() + 'Z' if u.last_login else None,
                }
                for u in sorted(instructors, key=lambda x: grades_map.get(x.id, 0), reverse=True)[:15]
            ],
        }

    if f == 'engagement':
        ai_agg_q = db.session.query(
            func.count(AIUsageLog.id),
            func.coalesce(func.sum(AIUsageLog.total_tokens), 0),
            func.coalesce(func.sum(AIUsageLog.estimated_cost_usd), 0),
        ).filter(AIUsageLog.institution_id == iid, AIUsageLog.created_at >= since)
        by_feature_q = db.session.query(AIUsageLog.feature, func.count(AIUsageLog.id)).filter(
            AIUsageLog.institution_id == iid, AIUsageLog.created_at >= since
        )
        stu_ids_sq = db.session.query(User.id).filter_by(institution_id=iid, role='student')
        if dept:
            dept_user_ids = db.session.query(User.id).filter_by(institution_id=iid, department_id=dept.id)
            ai_agg_q = ai_agg_q.filter(AIUsageLog.user_id.in_(dept_user_ids))
            by_feature_q = by_feature_q.filter(AIUsageLog.user_id.in_(dept_user_ids))
            stu_ids_sq = stu_ids_sq.filter(User.department_id == dept.id)
        ai_agg = ai_agg_q.first()
        by_feature = dict(by_feature_q.group_by(AIUsageLog.feature).all())
        sessions_q = LabSession.query.filter(
            LabSession.institution_id == iid,
            LabSession.created_at >= since,
        )
        if dept:
            from app.models.academic import SectionSubject
            sessions_q = sessions_q.join(
                SectionSubject, SectionSubject.id == LabSession.section_subject_id
            )
            if hasattr(Subject, 'department_id'):
                sessions_q = sessions_q.join(
                    Subject, Subject.id == SectionSubject.subject_id
                ).filter(Subject.department_id == dept.id)
            else:
                sessions_q = sessions_q.join(
                    User, User.id == SectionSubject.instructor_id
                ).filter(User.department_id == dept.id)
        sessions_count = sessions_q.count()
        subs_count = PracticeSubmission.query.filter(
            PracticeSubmission.student_id.in_(stu_ids_sq),
            PracticeSubmission.submitted_at >= since,
            PracticeSubmission.is_run.is_(False),
        ).count()
        return {
            'success': True,
            'focus': f,
            'window_days': window,
            'department': dept.name if dept else 'All Departments',
            'ai_calls': int(ai_agg[0] or 0) if ai_agg else 0,
            'ai_tokens': int(ai_agg[1] or 0) if ai_agg else 0,
            'ai_estimated_cost_usd': round(float(ai_agg[2] or 0.0), 4) if ai_agg else 0.0,
            'ai_calls_by_feature': {str(k or 'other'): int(v) for k, v in by_feature.items()},
            'lab_sessions_created': sessions_count,
            'practice_submissions': subs_count,
        }

    if f == 'billing_quotas':
        tier = _get_plan_tier_for_institution(inst)
        custom = inst.get_custom_limits()
        s_lim = custom.get('students_limit')
        if s_lim is None:
            s_lim = tier.students_limit if tier else None
        i_lim = custom.get('instructors_limit')
        if i_lim is None:
            i_lim = tier.instructors_limit if tier else None
        sub_lim = custom.get('subjects_limit')
        if sub_lim is None:
            sub_lim = tier.subjects_limit if tier else None
        tok_lim = custom.get('ai_tokens_monthly')
        if tok_lim is None:
            tok_lim = tier.ai_tokens_monthly if tier else None

        s_used = User.query.filter_by(institution_id=iid, role='student', is_active=True).count()
        i_used = User.query.filter_by(institution_id=iid, role='instructor', is_active=True).count()
        sub_used = Subject.query.filter_by(institution_id=iid, is_active=True).count()
        month_ago = datetime.utcnow() - timedelta(days=30)
        tok_used = int(db.session.query(func.coalesce(func.sum(AIUsageLog.total_tokens), 0)).filter(
            AIUsageLog.institution_id == iid, AIUsageLog.created_at >= month_ago
        ).scalar() or 0)

        def _pct(used, lim):
            if lim is None or lim <= 0:
                return 100.0 if (lim == 0 and used > 0) else (0.0 if lim == 0 else None)
            return round((used / lim) * 100.0, 1)

        return {
            'success': True,
            'focus': f,
            'plan': inst.plan,
            'subscription_status': inst.subscription_status,
            'billing_cycle': inst.billing_cycle,
            'next_billing_date': inst._computed_next_billing_date(),
            'quotas': {
                'students': {'used': s_used, 'limit': s_lim, 'utilization_pct': _pct(s_used, s_lim)},
                'instructors': {'used': i_used, 'limit': i_lim, 'utilization_pct': _pct(i_used, i_lim)},
                'subjects': {'used': sub_used, 'limit': sub_lim, 'utilization_pct': _pct(sub_used, sub_lim)},
                'ai_tokens_30d': {'used': tok_used, 'limit': tok_lim, 'utilization_pct': _pct(tok_used, tok_lim)},
            },
        }

    # Default: overview
    students_cnt = _base_user_q('student').count()
    instructors_cnt = _base_user_q('instructor').count()
    subjects_q = Subject.query.filter_by(institution_id=iid, is_active=True)
    if dept and hasattr(Subject, 'department_id'):
        subjects_q = subjects_q.filter(Subject.department_id == dept.id)
    subjects_cnt = subjects_q.count()
    sessions_q = LabSession.query.filter(
        LabSession.institution_id == iid, LabSession.created_at >= since
    )
    if dept:
        from app.models.academic import SectionSubject
        sessions_q = sessions_q.join(
            SectionSubject, SectionSubject.id == LabSession.section_subject_id
        )
        if hasattr(Subject, 'department_id'):
            sessions_q = sessions_q.join(
                Subject, Subject.id == SectionSubject.subject_id
            ).filter(Subject.department_id == dept.id)
        else:
            sessions_q = sessions_q.join(
                User, User.id == SectionSubject.instructor_id
            ).filter(User.department_id == dept.id)
    sessions_cnt = sessions_q.count()
    proctor_q = ProctorEvent.query.filter(
        ProctorEvent.institution_id == iid, ProctorEvent.recorded_at >= since
    )
    certs_q = IssuedCertificate.query.filter_by(institution_id=iid, status='active')
    if dept:
        proctor_q = proctor_q.join(User, User.id == ProctorEvent.student_id).filter(User.department_id == dept.id)
        certs_q = certs_q.join(User, User.id == IssuedCertificate.user_id).filter(User.department_id == dept.id)
    proctor_cnt = proctor_q.count()
    certs_cnt = certs_q.count()
    open_tickets_q = SupportTicket.query.filter(
        SupportTicket.institution_id == iid,
        SupportTicket.status.in_(['open', 'in_progress']),
    )
    if dept:
        open_tickets_q = open_tickets_q.join(User, User.id == SupportTicket.user_id).filter(User.department_id == dept.id)
    open_tickets = open_tickets_q.count()
    return {
        'success': True,
        'focus': 'overview',
        'institution_name': inst.name,
        'plan': inst.plan,
        'window_days': window,
        'department': dept.name if dept else 'All Departments',
        'active_students': students_cnt,
        'active_instructors': instructors_cnt,
        'active_subjects': subjects_cnt,
        'lab_sessions_window': sessions_cnt,
        'proctor_events_window': proctor_cnt,
        'certificates_issued': certs_cnt,
        'open_support_tickets': open_tickets,
    }


# ──────────────────────────────────────────────────────────────────────────────
# 4. Institution Custom Docker Environment Requests
# ──────────────────────────────────────────────────────────────────────────────

def institution_manage_docker_env_requests(
    action: str = 'list',
    name: str = '',
    base_image: str = 'python:3.11-slim',
    packages: str = '',
    description: str = '',
    institution_id: str = None,
    user_id: str = None,
    **kw,
) -> dict:
    """List or submit custom Docker EnvironmentProfile requests scoped to the institution."""
    iid = _resolve_inst_id(institution_id)
    uid = _resolve_user_id(user_id)
    if not iid:
        return {'success': False, 'error': 'institution_id is required (institution-scoped tool).'}

    act = _coerce_str(action, 'list').lower()
    if act == 'list':
        envs = EnvironmentProfile.query.filter_by(institution_id=iid).order_by(
            desc(EnvironmentProfile.created_at)
        ).limit(25).all()
        return {
            'success': True,
            'action': 'list',
            'count': len(envs),
            'environments': [e.to_dict() for e in envs],
        }

    if act in ('submit', 'create', 'request'):
        display_name = _coerce_str(name)
        if not display_name:
            return {'success': False, 'error': 'name is required to submit a custom Docker environment request.'}
        import re as _re
        clean_image = _coerce_str(base_image, 'python:3.11-slim')
        if not _re.fullmatch(r'[a-z0-9][a-z0-9._/-]*(?::[a-zA-Z0-9._-]+)?', clean_image) or '..' in clean_image:
            return {'success': False, 'error': f"Invalid Docker base_image '{clean_image}'."}
        unique_name = f"{_slugify(display_name)}-{iid[:6]}-{uuid.uuid4().hex[:4]}"
        pip_pkgs = _parse_packages(packages)
        _pep508_re = _re.compile(r'^[A-Za-z0-9]([A-Za-z0-9._-]*[A-Za-z0-9])?(?:\[[A-Za-z0-9._,-]+\])?(?:\s*(?:===|==|!=|<=|>=|<|>|~=)\s*[A-Za-z0-9.*+_!-]+(?:\s*,\s*(?:===|==|!=|<=|>=|<|>|~=)\s*[A-Za-z0-9.*+_!-]+)*)?$')
        invalid_pkgs = [p for p in pip_pkgs if not _pep508_re.fullmatch(p.strip())]
        if invalid_pkgs:
            return {'success': False, 'error': f"Invalid PEP 508 pip package specifier(s): {', '.join(invalid_pkgs)}"}
        env = EnvironmentProfile(
            institution_id=iid,
            name=unique_name,
            display_name=display_name,
            docker_image=clean_image,
            is_platform_default=False,
            pip_packages=pip_pkgs,
            build_status='pending',
            created_by=uid,
            review_note=_coerce_str(description),
        )
        db.session.add(env)
        db.session.commit()
        write_audit(
            uid, iid, 'docker_env_requested', 'environment_profile', env.id,
            {'display_name': display_name, 'docker_image': env.docker_image, 'pip_packages': pip_pkgs},
            module='environments', severity='medium',
        )
        return {
            'success': True,
            'action': 'submit',
            'environment': env.to_dict(),
            'message': f"Submitted custom Docker environment request '{display_name}' (pending platform admin approval).",
        }

    return {'success': False, 'error': f"Unsupported action '{act}'. Use list or submit."}


# ──────────────────────────────────────────────────────────────────────────────
# 5. Institution Help / Support Tickets
# ──────────────────────────────────────────────────────────────────────────────

def institution_manage_help_tickets(
    action: str = 'list',
    subject: str = '',
    description: str = '',
    priority: str = 'medium',
    institution_id: str = None,
    user_id: str = None,
    **kw,
) -> dict:
    """List or create SupportTicket rows scoped strictly to the institution."""
    iid = _resolve_inst_id(institution_id)
    uid = _resolve_user_id(user_id)
    if not iid:
        return {'success': False, 'error': 'institution_id is required (institution-scoped tool).'}

    act = _coerce_str(action, 'list').lower()
    if act == 'list':
        tickets = SupportTicket.query.filter_by(institution_id=iid).order_by(
            desc(SupportTicket.updated_at)
        ).limit(25).all()
        return {
            'success': True,
            'action': 'list',
            'count': len(tickets),
            'tickets': [t.to_dict(include_replies=False) for t in tickets],
        }

    if act in ('create', 'submit', 'open'):
        subj = _coerce_str(subject)
        desc_text = _coerce_str(description)
        if not subj or not desc_text:
            return {'success': False, 'error': 'Both subject and description are required to create a support ticket.'}
        if not uid:
            return {'success': False, 'error': 'Authenticated user_id is required to create a support ticket.'}
        prio = _coerce_str(priority, 'medium').lower()
        if prio not in ('low', 'medium', 'high', 'urgent'):
            prio = 'medium'
        now = datetime.utcnow()
        fr_due, res_due = compute_sla_deadlines(prio, now)
        ticket = SupportTicket(
            ticket_number=f"TKT-{now.strftime('%Y%m%d')}-{uuid.uuid4().hex[:6].upper()}",
            institution_id=iid,
            user_id=uid,
            requester_role='institution_admin',
            subject=subj[:255],
            category=_coerce_str(kw.get('category'), 'general'),
            priority=prio,
            message=desc_text,
            status='open',
            sla_first_response_due=fr_due,
            sla_resolution_due=res_due,
        )
        db.session.add(ticket)
        db.session.commit()
        write_audit(
            uid, iid, 'support_ticket_created', 'support_ticket', ticket.id,
            {'ticket_number': ticket.ticket_number, 'priority': prio, 'subject': subj},
            module='support', severity='low',
        )
        return {
            'success': True,
            'action': 'create',
            'ticket': ticket.to_dict(),
            'message': f"Created support ticket {ticket.ticket_number}: '{ticket.subject}'.",
        }

    return {'success': False, 'error': f"Unsupported action '{act}'. Use list or create."}


# ──────────────────────────────────────────────────────────────────────────────
# 6. Next-Level Approval-Gated Tool: Rollback Bulk Import Batch
# ──────────────────────────────────────────────────────────────────────────────

def institution_rollback_bulk_import(
    batch_id: str,
    reason: str = '',
    preview: bool = False,
    institution_id: str = None,
    actor_user_id: str = None,
    **kw,
) -> dict:
    """
    Preview or roll back unactivated users created in a recent bulk import batch
    strictly within the same institution. Never deletes/deactivates users who have
    already logged in (last_login is not None).
    """
    from app.models.academic import AuditLog

    iid = _resolve_inst_id(institution_id)
    uid = actor_user_id or _resolve_user_id(kw.get('user_id'))
    if not iid:
        return {'success': False, 'error': 'institution_id is required (institution-scoped tool).'}
    bid = _coerce_str(batch_id)
    if not bid:
        return {'success': False, 'error': 'batch_id is required to roll back a bulk import.'}
    reason_text = _coerce_str(reason, 'Rollback requested by institution administrator')

    try:
        manifest_log = AuditLog.query.filter(
            AuditLog.institution_id == str(iid),
            AuditLog.action == 'bulk_import_users',
            AuditLog.target_id == bid,
        ).order_by(desc(AuditLog.created_at)).first()

        if not manifest_log:
            return {
                'success': False,
                'error': f"Bulk import batch '{bid}' not found for your institution.",
            }

        try:
            manifest = json.loads(manifest_log.detail or '{}')
        except (TypeError, ValueError):
            manifest = {}

        user_ids = [str(u) for u in (manifest.get('created_user_ids') or []) if u]
        if not user_ids:
            return {
                'success': False,
                'error': f"Batch '{bid}' has no recorded created_user_ids in its rollback manifest.",
            }

        users = User.query.filter(
            User.institution_id == str(iid),
            User.id.in_(user_ids),
        ).all()

        eligible: list[User] = []
        skipped_activated: list[dict] = []
        already_inactive: list[dict] = []

        for u in users:
            if not u.is_active:
                already_inactive.append({'id': u.id, 'email': u.email, 'name': u.full_name})
            elif u.last_login is not None:
                skipped_activated.append({
                    'id': u.id,
                    'email': u.email,
                    'name': u.full_name,
                    'last_login': u.last_login.isoformat() + 'Z',
                    'reason': 'User has already logged in; preserved to protect active data.',
                })
            else:
                eligible.append(u)

        if preview:
            return {
                'success': True,
                'preview': True,
                'batch_id': bid,
                'total_in_manifest': len(user_ids),
                'eligible_for_rollback_count': len(eligible),
                'eligible_for_rollback': [
                    {'id': u.id, 'email': u.email, 'name': u.full_name, 'role': u.role}
                    for u in eligible[:50]
                ],
                'skipped_activated_count': len(skipped_activated),
                'skipped_activated': skipped_activated[:50],
                'already_inactive_count': len(already_inactive),
                'message': (
                    f"Preview for batch {bid}: {len(eligible)} unactivated account(s) eligible for "
                    f"deactivation, {len(skipped_activated)} already-activated account(s) preserved."
                ),
            }

        now = datetime.utcnow()
        rolled_back_ids: list[str] = []
        for u in eligible:
            u.is_active = False
            u.status = 'suspended'
            u.suspension_reason = f"Bulk import rollback ({bid}): {reason_text}"[:500]
            u.force_logout_at = now
            rolled_back_ids.append(u.id)

        db.session.commit()
        write_audit(
            uid,
            str(iid),
            'bulk_import_rollback',
            'bulk_import_batch',
            bid,
            {
                'batch_id': bid,
                'reason': reason_text,
                'rolled_back_count': len(rolled_back_ids),
                'rolled_back_user_ids': rolled_back_ids,
                'skipped_activated_count': len(skipped_activated),
                'already_inactive_count': len(already_inactive),
            },
            module='users',
            severity='high',
            commit=True,
        )
        return {
            'success': True,
            'preview': False,
            'batch_id': bid,
            'rolled_back_count': len(rolled_back_ids),
            'rolled_back_user_ids': rolled_back_ids,
            'skipped_activated_count': len(skipped_activated),
            'skipped_activated': skipped_activated[:50],
            'already_inactive_count': len(already_inactive),
            'message': (
                f"Rolled back batch {bid}: deactivated {len(rolled_back_ids)} unactivated account(s); "
                f"preserved {len(skipped_activated)} already-activated account(s)."
            ),
        }
    except Exception as exc:
        db.session.rollback()
        log.warning('[institution_admin_tools] institution_rollback_bulk_import failed: %s', exc)
        return {'success': False, 'error': f"Bulk import rollback failed: {exc}"}


# ──────────────────────────────────────────────────────────────────────────────
# 7. Next-Level Tool: Tenant-Scoped Audit Log Investigation
# ──────────────────────────────────────────────────────────────────────────────

def audit_log_investigation(
    query: str = None,
    action_type: str = None,
    days: int = 7,
    limit: int = 25,
    institution_id: str = None,
    **kw,
) -> dict:
    """Structured security & activity investigation strictly scoped to the caller's institution."""
    from sqlalchemy import or_
    from app.models.academic import AuditLog

    iid = _resolve_inst_id(institution_id)
    if not iid:
        return {'success': False, 'error': 'institution_id is required (institution-scoped tool).'}

    window = max(1, min(_to_int(days, 7), 365))
    cap = max(1, min(_to_int(limit, 25), 100))
    since = datetime.utcnow() - timedelta(days=window)

    try:
        q = AuditLog.query.filter(
            AuditLog.institution_id == str(iid),
            AuditLog.created_at >= since,
        )
        if action_type:
            at = _coerce_str(action_type).lower()
            q = q.filter(AuditLog.action.ilike(f"%{at}%"))
        if query:
            kw_q = f"%{_coerce_str(query)}%"
            q = q.filter(or_(
                AuditLog.action.ilike(kw_q),
                AuditLog.detail.ilike(kw_q),
                AuditLog.target_type.ilike(kw_q),
                AuditLog.target_id.ilike(kw_q),
                AuditLog.module.ilike(kw_q),
            ))

        logs = q.order_by(desc(AuditLog.created_at)).limit(cap).all()

        sev_counts: dict[str, int] = {}
        action_counts: dict[str, int] = {}
        for row in logs:
            sev = str(row.severity or 'low')
            sev_counts[sev] = sev_counts.get(sev, 0) + 1
            act = str(row.action or 'unknown')
            action_counts[act] = action_counts.get(act, 0) + 1

        return {
            'success': True,
            'scope': 'institution',
            'institution_id': str(iid),
            'window_days': window,
            'count': len(logs),
            'summary': {
                'by_severity': sev_counts,
                'top_actions': dict(sorted(action_counts.items(), key=lambda x: -x[1])[:10]),
            },
            'entries': [l.to_dict() for l in logs],
        }
    except Exception as exc:
        db.session.rollback()
        log.warning('[institution_admin_tools] audit_log_investigation failed: %s', exc)
        return {'success': False, 'error': f"Audit log investigation failed: {exc}"}


# ──────────────────────────────────────────────────────────────────────────────
# Exported registry (3-tuple matching role_tools.py)
# ──────────────────────────────────────────────────────────────────────────────

EXTRA_INSTITUTION_ADMIN_TOOLS = {
    'institution_inspect_and_repair_spreadsheet': (
        institution_inspect_and_repair_spreadsheet,
        "institution_inspect_and_repair_spreadsheet(attachment_id?, filename?, default_role='student') — Inspect and auto-repair an uploaded CSV/Excel user sheet. Returns preview_rows, repairs_applied, issues, quota_check, and a confirmation_payload for bulk import.",
        'both',
    ),
    'institution_bulk_import_users_confirmed': (
        institution_bulk_import_users_confirmed,
        "institution_bulk_import_users_confirmed(cleaned_rows, default_role='student') — Commit a user-approved cleaned bulk user import, strictly enforcing student/instructor plan quotas and writing audit log.",
        'both',
    ),
    'institution_rollback_bulk_import': (
        institution_rollback_bulk_import,
        "institution_rollback_bulk_import(batch_id, reason?, preview=False) — Preview or roll back unactivated user accounts created in a bulk import batch strictly within your institution (preserves already-activated accounts).",
        'both',
    ),
    'audit_log_investigation': (
        audit_log_investigation,
        "audit_log_investigation(query?, action_type?, days=7, limit=25) — Investigate security and admin activity in your institution's audit logs with severity and action summaries.",
        'both',
    ),
    'institution_deep_analytics': (
        institution_deep_analytics,
        "institution_deep_analytics(focus='overview'|'student_achievements'|'proctoring'|'instructors'|'engagement'|'billing_quotas', department_name?, days=30) — Deep institution-scoped analytics across XP/rankings/certificates, proctoring violations, instructor grading velocity, AI usage, and plan quotas.",
        'both',
    ),
    'institution_manage_docker_env_requests': (
        institution_manage_docker_env_requests,
        "institution_manage_docker_env_requests(action='list'|'submit', name?, base_image='python:3.11-slim', packages?, description?) — List or submit custom Docker EnvironmentProfile requests for your institution.",
        'both',
    ),
    'institution_manage_help_tickets': (
        institution_manage_help_tickets,
        "institution_manage_help_tickets(action='list'|'create', subject?, description?, priority='medium') — List or create institution-scoped help/support tickets with SLA deadlines.",
        'both',
    ),
}

"""
Student-Facing Analytics Blueprint (Two-Track Unified Engine)
Exposes self-scoped Academic (Track 1), Platform (Track 2), and Blended Knowledge Map endpoints.
"""
from datetime import datetime, timedelta
from flask import Blueprint, request, jsonify, g
from app.auth.utils import require_auth, require_role
from app.extensions import db
from app.models.user import User
from app.models.grading import Grade
from app.models.experiment import Experiment
from app.models.submission import CodeAttempt
from app.models.knowledge import ConceptMastery, FocusScore
from app.models.academic import Section, SectionStudent, SectionSubject
from app.models.subject import Subject
from app.models.session import LabSession, SessionAttendance
from app.models.proctor_event import ProctorEvent
from app.analytics.completion import (
    compute_student_completion_rollup,
    compute_student_attendance_rollup,
    get_student_360_overview,
)
from app.analytics.ranking import get_student_all_ranks
from app.analytics.mastery import compute_scoped_mastery, get_concept_prerequisite_graph
from app.analytics.risk import compute_student_risk
from app.analytics.metrics import compute_student_atomic_metrics
from app.analytics.integrity import compute_integrity_confidence
from app.analytics.advanced import forecast_student_trajectory
from app.platform_rank.rating import (
    compute_student_platform_rating,
    get_student_platform_standing,
)
from app.platform_rank.leaderboard import get_platform_leaderboard
from app.platform_rank.practice_mastery import get_practice_topic_mastery
from app.platform_rank.unlock import check_content_unlocks
from app.platform_rank.blended import compute_blended_knowledge_map

student_facing_analytics_bp = Blueprint('student_facing_analytics', __name__)
platform_public_bp = Blueprint('platform_public', __name__)


def _enforce_self_scope(target_student_id: str):
    """Guards that student/platform_user only view their own data, and staff only view same-tenant students."""
    if g.role == 'platform_admin':
        return None
    if g.role in ('student', 'platform_user'):
        if g.user_id != target_student_id:
            return jsonify({'error': 'Access denied: you may only view your own analytics'}), 403
        return None
    if g.role in ('instructor', 'institution_admin'):
        if g.user_id == target_student_id:
            return None
        if not g.institution_id:
            return jsonify({'error': 'Access denied: institution context required'}), 403
        target = User.query.get(target_student_id)
        if not target or target.institution_id != g.institution_id:
            return jsonify({'error': 'Access denied: student not in your institution'}), 403
        if g.role == 'instructor':
            from sqlalchemy import or_
            enrolled = (
                SectionStudent.query
                .join(SectionSubject, SectionSubject.section_id == SectionStudent.section_id)
                .filter(
                    SectionStudent.student_id == target_student_id,
                    or_(
                        SectionSubject.instructor_id == g.user_id,
                        SectionSubject.co_instructor_id == g.user_id,
                    ),
                    SectionSubject.institution_id == g.institution_id,
                )
                .first()
            )
            if not enrolled:
                return jsonify({'error': 'Access denied: student is not enrolled in any of your sections'}), 403
        return None
    return jsonify({'error': 'Forbidden'}), 403


def _resolve_target_institution_id(student_id: str):
    """For platform_admin, resolve the target student's institution instead of g.institution_id."""
    if g.role == 'platform_admin':
        target = db.session.get(User, student_id)
        return target.institution_id if target else g.institution_id
    return g.institution_id


def _normalize_grade_pct(raw_grade, grade_scale):
    """Normalize raw grade to a 0-100 percentage."""
    if raw_grade is None:
        return None
    val = float(raw_grade)
    if grade_scale is not None:
        scale = float(grade_scale)
        if scale > 0 and scale != 100.0 and val <= scale:
            val = (val / scale) * 100.0
    return max(0.0, min(100.0, val))


# ══════════════════════════════════════════════════════════════════════════════
from app.student_analytics.overview_builder import (
    _assigned_experiment_ids,
    build_growth_student_profile,
    build_learning_trend_12_weeks,
    build_recent_activity,
    build_upcoming_goals,
    build_achievements,
    build_concept_breakdowns,
    build_summary_kpis,
)

# ══════════════════════════════════════════════════════════════════════════════
# UNIFIED OVERVIEW (The One Call for the Student Analytics Hub)
# ══════════════════════════════════════════════════════════════════════════════

@student_facing_analytics_bp.route('/overview', methods=['GET'])
@require_auth
def student_analytics_overview():
    """
    Returns the comprehensive unified Student Profile fusing:
      - Academic Track (enrolled subjects, completion, academic mastery, multi-scope ranks, gentle standing)
      - Platform Track (rating, level, streak, badges, global rank, unlocks)
      - Blended 'What I Know' competency map
      - Curated highlights & next steps
      - Enriched Growth Dashboard telemetry (12-week trend, recent activity, upcoming goals, achievements)
    """
    student_id = request.args.get('student_id') or g.user_id
    blocked = _enforce_self_scope(student_id)
    if blocked:
        return blocked

    period = request.args.get('period', '30d')
    target_iid = _resolve_target_institution_id(student_id)
    from app.analytics.freshness import cached as _fresh_cached

    def _build_overview_payload():
        return _compute_student_overview_payload(student_id, target_iid, period)

    payload = _fresh_cached(
        f'student_overview:{student_id}:{period}',
        _build_overview_payload,
        ttl=45,
        institution_id=target_iid,
    )
    return jsonify(payload), 200


def _compute_student_overview_payload(student_id: str, target_iid, period: str):
    assigned_ids = _assigned_experiment_ids(student_id, institution_id=target_iid)

    # 1. Academic 360 overview
    academic_360 = get_student_360_overview(student_id=student_id, institution_id=target_iid)

    # 2. Platform Standing (Track 2) — read-only
    platform_standing = get_student_platform_standing(student_id, commit=False)

    # 3. Content Unlocks
    unlocks = check_content_unlocks(student_id)

    # 4. Blended Knowledge Map
    blended_map = compute_blended_knowledge_map(student_id, institution_id=target_iid)

    # 5. Highlights & Next Steps
    strong_topics = blended_map.get('strong_topics', [])
    focus_topics = blended_map.get('focus_topics', [])

    standing_band = academic_360.get('risk', {}).get('risk_band', 'ok')
    primary_reason = academic_360.get('risk', {}).get('primary_reason', '')

    suggestions = []
    if focus_topics:
        suggestions.append(f'Strengthen fundamental comprehension in {", ".join(focus_topics[:2])}.')
    if standing_band in ('critical', 'high'):
        suggestions.append('Attend upcoming lab session and review pre-lab materials with your instructor.')
    elif standing_band in ('ok', 'watch') and (academic_360.get('grades', {}).get('avg_grade') is not None or academic_360.get('attendance', {}).get('attendance_rate') is not None):
        suggestions.append('Continue building on your recorded academic and practice progress.')

    highlights = {
        'strong_topics': strong_topics,
        'focus_topics': focus_topics,
        'suggestions': suggestions,
        'next_unlock': unlocks.get('next_unlock'),
    }

    # 6. Enriched Visual & Telemetry Modules for Growth Dashboard
    student_profile = build_growth_student_profile(student_id, target_iid)

    # Historical charts contain only recorded weekly grades and rating snapshots.
    learning_trend = build_learning_trend_12_weeks(student_id, period=period, assigned_ids=assigned_ids)

    recent_activity = build_recent_activity(student_id, period=period, assigned_ids=assigned_ids)
    upcoming_goals = build_upcoming_goals(
        completion=academic_360.get('completion', {}),
        unlocks=unlocks,
        focus_topics=focus_topics,
        knowledge_map=blended_map.get('knowledge_map', []),
    )
    achievements = build_achievements(student_id, platform_standing)
    concept_breakdown = build_concept_breakdowns(blended_map.get('knowledge_map', []))
    summary_kpis = build_summary_kpis(
        average_blended=blended_map.get('average_blended_mastery'),
        completion=academic_360.get('completion', {}),
        platform=platform_standing,
        knowledge_map=blended_map.get('knowledge_map', []),
    )

    return {
        'student_id': student_id,
        'academic': {
            'completion': academic_360.get('completion', {}),
            'attendance': academic_360.get('attendance', {}),
            'grades': academic_360.get('grades', {}),
            'mastery': academic_360.get('mastery', {}),
            'ranks': academic_360.get('ranks', {}),
            'standing': {
                'band': standing_band,
                'primary_reason': primary_reason,
            },
        },
        'platform': platform_standing,
        'unlocks': unlocks,
        'knowledge_map': blended_map.get('knowledge_map', []),
        'highlights': highlights,
        'profile': student_profile,
        'summary_kpis': summary_kpis,
        'learning_trend': learning_trend,
        'strongest_concepts': concept_breakdown['strongest'],
        'focus_next_concepts': concept_breakdown['focus_next'],
        'recent_activity': recent_activity,
        'upcoming_goals': upcoming_goals,
        'achievements': achievements,
    }


# ══════════════════════════════════════════════════════════════════════════════
# TRACK 1 — ACADEMIC ANALYTICS ENDPOINTS
# ══════════════════════════════════════════════════════════════════════════════

@student_facing_analytics_bp.route('/subjects', methods=['GET'])
@require_auth
def student_subjects_analytics():
    """
    Returns performance metrics grouped per enrolled subject:
    avg grade, completion status, weighted subject score rollup, and experiment progress.
    """
    student_id = request.args.get('student_id') or g.user_id
    blocked = _enforce_self_scope(student_id)
    if blocked:
        return blocked

    # Find enrolled sections
    target_iid = _resolve_target_institution_id(student_id)
    enrollments = SectionStudent.query.filter_by(student_id=student_id).all()
    sec_ids = [e.section_id for e in enrollments]

    ss_q = SectionSubject.query.filter(SectionSubject.section_id.in_(sec_ids)) if sec_ids else None
    if ss_q is not None and target_iid:
        ss_q = ss_q.filter(SectionSubject.institution_id == target_iid)
    sec_subjects = ss_q.all() if ss_q is not None else []

    subject_ids = list({ss.subject_id for ss in sec_subjects if ss.subject_id})
    subj_q = Subject.query.filter(Subject.id.in_(subject_ids)) if subject_ids else None
    if subj_q is not None and target_iid:
        subj_q = subj_q.filter(Subject.institution_id == target_iid)
    subjects_map = {
        subj.id: subj for subj in subj_q.all()
    } if subj_q is not None else {}

    exp_q = (
        Experiment.query
        .filter(Experiment.subject_id.in_(subject_ids), Experiment.is_published == True)
    ) if subject_ids else None
    if exp_q is not None and target_iid:
        exp_q = exp_q.filter(Experiment.institution_id == target_iid)
    all_exps = exp_q.order_by(Experiment.exp_number.asc()).all() if exp_q is not None else []
    exps_by_subject = {}
    all_exp_ids = []
    for e in all_exps:
        exps_by_subject.setdefault(e.subject_id, []).append(e)
        all_exp_ids.append(e.id)

    all_grades_map = {}
    all_submitted_ids = set()
    if all_exp_ids:
        for g_row in Grade.query.filter(
            Grade.student_id == student_id,
            Grade.experiment_id.in_(all_exp_ids),
        ).order_by(Grade.created_at.desc(), Grade.graded_at.desc()).all():
            all_grades_map.setdefault(g_row.experiment_id, g_row)

        all_submitted_ids = {
            r[0] for r in db.session.query(CodeAttempt.experiment_id).filter(
                CodeAttempt.student_id == student_id,
                CodeAttempt.experiment_id.in_(all_exp_ids),
                CodeAttempt.is_final_submission == True,
            ).all()
        }

    subjects_summary = []
    seen_subject_ids = set()
    for ss in sec_subjects:
        if not ss.subject_id or ss.subject_id in seen_subject_ids:
            continue
        seen_subject_ids.add(ss.subject_id)
        subject = subjects_map.get(ss.subject_id)
        if not subject:
            continue

        exps = exps_by_subject.get(subject.id, [])
        grades_map = all_grades_map
        submitted_ids = all_submitted_ids

        completed_count = 0
        total_grade_weighted = 0.0
        total_weightage = 0.0

        exp_items = []
        for e in exps:
            g_item = grades_map.get(e.id)
            raw_final_grade = float(g_item.final_grade) if (g_item and g_item.final_grade is not None) else None
            # Completion means a final submission exists. A grade imported or
            # entered without a student submission is not evidence of completion.
            is_comp = e.id in submitted_ids
            if is_comp:
                completed_count += 1

            w = float(e.weightage or 0.0)
            scale = float(e.grade_scale or 0.0)
            normalized_grade = (
                _normalize_grade_pct(raw_final_grade, scale)
                if raw_final_grade is not None and scale > 0 else None
            )
            if normalized_grade is not None and w > 0:
                total_grade_weighted += normalized_grade * w
                total_weightage += w

            exp_items.append({
                'experiment_id': e.id,
                'exp_number': e.exp_number,
                'title': e.title,
                'final_grade': normalized_grade,
                'is_completed': is_comp,
                'weightage': w,
            })

        total_exps = len(exps)
        completion_pct = round(100.0 * (completed_count / total_exps), 1) if total_exps > 0 else None
        subject_avg = round(total_grade_weighted / total_weightage, 1) if total_weightage > 0 else None

        subjects_summary.append({
            'subject_id': subject.id,
            'subject_name': subject.name,
            'subject_code': subject.code,
            'total_experiments': total_exps,
            'completed_experiments': completed_count,
            'completion_pct': completion_pct,
            'subject_average': subject_avg,
            'experiments': exp_items,
        })

    return jsonify({'subjects': subjects_summary}), 200


@student_facing_analytics_bp.route('/mastery', methods=['GET'])
@require_auth
def student_scoped_mastery():
    """
    Returns scoped concept mastery per enrolled subject with weak concepts and next-step advice.
    """
    student_id = request.args.get('student_id') or g.user_id
    blocked = _enforce_self_scope(student_id)
    if blocked:
        return blocked

    target_iid = _resolve_target_institution_id(student_id)
    subject_id = request.args.get('subject_id')
    scope_level = 'subject' if subject_id else 'institution'
    scope_id = subject_id if subject_id else None

    mastery_data = compute_scoped_mastery(
        student_id=student_id,
        scope_level=scope_level,
        scope_id=scope_id,
        institution_id=target_iid,
    )

    # Prerequisite intelligence scoped to tenant
    prereq_graph = get_concept_prerequisite_graph(
        student_id=student_id,
        subject_id=subject_id,
        institution_id=target_iid,
    )
    prerequisite_blocks = [
        {
            'concept': n['concept'],
            'blocked_by': [mp['prerequisite'] for mp in (n.get('missing_prereqs') or [])],
        }
        for n in (prereq_graph.get('nodes') or [])
        if n.get('is_blocked')
    ]

    return jsonify({
        'student_id': student_id,
        'subject_id': subject_id,
        'scope_average': mastery_data.get('scope_avg', 0.0),
        'concepts': mastery_data.get('concepts', []),
        'weak_concepts': mastery_data.get('weak_concepts', []),
        'blocked_concepts': prereq_graph.get('blocked_concepts', []),
        'prerequisite_blocks': prerequisite_blocks,
    }), 200


@student_facing_analytics_bp.route('/ranks', methods=['GET'])
@require_auth
def student_unified_ranks():
    """
    Returns unified standings across both tracks:
      - Academic: Section, Subject, Year, Department, Institution
      - Platform: Rating, Global Rank, Global Percentile, Rank Movement
    """
    student_id = request.args.get('student_id') or g.user_id
    blocked = _enforce_self_scope(student_id)
    if blocked:
        return blocked

    target_iid = _resolve_target_institution_id(student_id)
    # Academic multi-scope ranks
    academic_ranks = get_student_all_ranks(student_id=student_id, institution_id=target_iid)

    # Platform standing (Track 2) — read-only
    platform_standing = get_student_platform_standing(student_id, commit=False)

    return jsonify({
        'student_id': student_id,
        'academic': academic_ranks,
        'platform': {
            'rating': platform_standing.get('rating'),
            'level': platform_standing.get('level'),
            'level_name': platform_standing.get('level_name'),
            'global_rank': platform_standing.get('global_rank'),
            'global_percentile': platform_standing.get('global_percentile'),
            'rank_movement': platform_standing.get('rank_movement'),
        },
    }), 200


@student_facing_analytics_bp.route('/standing', methods=['GET'])
@require_auth
def student_gentle_standing():
    """
    Student-facing gentle health standing.
    Reframes risk into constructive pedagogical guidance without alarming numbers.
    """
    student_id = request.args.get('student_id') or g.user_id
    blocked = _enforce_self_scope(student_id)
    if blocked:
        return blocked

    target_iid = _resolve_target_institution_id(student_id)
    now = datetime.utcnow()
    start_dt = now.replace(month=1, day=1) if now.month > 6 else now.replace(year=now.year - 1, month=7, day=1)
    atomic = compute_student_atomic_metrics(
        student_id=student_id,
        institution_id=target_iid,
        window_start=start_dt,
        window_end=now,
    )
    risk_info = compute_student_risk(student_metrics=atomic)

    band = risk_info.get('risk_band', 'ok')
    primary_reason = risk_info.get('primary_reason', '')

    suggestions = []
    if band == 'critical':
        status_label = 'Requires Immediate Attention'
        suggestions.append('Schedule office hours or viva guidance with your lab instructor.')
        suggestions.append('Complete missing code submissions for ended sessions.')
    elif band == 'high':
        status_label = 'Needs Support'
        suggestions.append('Focus on concept weak points identified in your diagnostic map.')
        suggestions.append('Utilize diagnostic hints and AI guided explanations.')
    elif band == 'watch':
        status_label = 'Steady Progress'
        suggestions.append('Keep attendance consistent and ensure all pre-lab modules are completed.')
    else:
        status_label = 'On Track & Thriving'
        suggestions.append('Excellent work! Explore advanced practice problems and competitive challenges.')

    return jsonify({
        'student_id': student_id,
        'status_label': status_label,
        'standing_band': band,
        'primary_reason': primary_reason or 'Consistent academic engagement recorded.',
        'suggestions': suggestions,
    }), 200


@student_facing_analytics_bp.route('/attendance', methods=['GET'])
@require_auth
def student_attendance_analytics():
    """
    Returns student attendance rate, active participation rate, and session history.
    """
    student_id = request.args.get('student_id') or g.user_id
    blocked = _enforce_self_scope(student_id)
    if blocked:
        return blocked

    target_iid = _resolve_target_institution_id(student_id)
    subject_id = request.args.get('subject_id')
    rollup = compute_student_attendance_rollup(
        student_id=student_id,
        scope_level='subject' if subject_id else 'student',
        scope_id=subject_id,
        institution_id=target_iid,
    )
    return jsonify(rollup), 200


@student_facing_analytics_bp.route('/integrity', methods=['GET'])
@require_auth
def student_integrity_transparency():
    """
    Student's own integrity record (proctoring events and transparency summary).
    """
    student_id = request.args.get('student_id') or g.user_id
    blocked = _enforce_self_scope(student_id)
    if blocked:
        return blocked

    confidence_data = compute_integrity_confidence(
        student_id=student_id,
        institution_id=g.institution_id,
        include_counterpart_pii=(g.role != 'student'),
    )
    return jsonify(confidence_data), 200


@student_facing_analytics_bp.route('/trends', methods=['GET'])
@require_auth
def student_trends_analytics():
    """
    Returns historical score trajectory and focus performance.
    """
    student_id = request.args.get('student_id') or g.user_id
    blocked = _enforce_self_scope(student_id)
    if blocked:
        return blocked

    # Aggregate grades over time (batch-load Experiments and Exams to avoid N+1)
    from app.models.exam import Exam
    grades = (
        Grade.query
        .filter(Grade.student_id == student_id, Grade.final_grade.isnot(None))
        .order_by(Grade.created_at.asc())
        .all()
    )
    exp_ids = list({gr.experiment_id for gr in grades if gr.experiment_id})
    exp_map = {
        e.id: e for e in Experiment.query.filter(Experiment.id.in_(exp_ids)).all()
    } if exp_ids else {}
    exam_ids = list({gr.exam_id for gr in grades if getattr(gr, 'exam_id', None)})
    exam_map = {
        ex.id: ex for ex in Exam.query.filter(Exam.id.in_(exam_ids)).all()
    } if exam_ids else {}

    trend_points = []
    for gr in grades:
        if getattr(gr, 'exam_id', None):
            ex = exam_map.get(gr.exam_id)
            if not ex or not getattr(ex, 'results_released', False):
                continue
        exp = exp_map.get(gr.experiment_id) if gr.experiment_id else None
        scale = float(exp.grade_scale) if (exp and exp.grade_scale) else None
        norm_final = _normalize_grade_pct(gr.final_grade, scale)
        idx = len(trend_points)
        trend_points.append({
            'index': idx + 1,
            'experiment_id': gr.experiment_id,
            'experiment_title': exp.title if exp else (exam_map[gr.exam_id].title if getattr(gr, 'exam_id', None) and gr.exam_id in exam_map else f'Exp {idx+1}'),
            'final_grade': norm_final,
            'auto_grade': float(gr.auto_grade) if gr.auto_grade is not None else None,
            'created_at': gr.created_at.isoformat() if gr.created_at else None,
        })

    return jsonify({
        'student_id': student_id,
        'points_count': len(trend_points),
        'grades_trend': trend_points,
    }), 200


@student_facing_analytics_bp.route('/forecast', methods=['GET'])
@require_auth
def student_performance_forecast():
    """
    Computes 95% confidence interval projected performance trajectory.
    """
    student_id = request.args.get('student_id') or g.user_id
    blocked = _enforce_self_scope(student_id)
    if blocked:
        return blocked

    forecast_data = forecast_student_trajectory(student_id=student_id)
    return jsonify(forecast_data), 200


# ══════════════════════════════════════════════════════════════════════════════
# TRACK 2 & BLENDED ENDPOINTS
# ══════════════════════════════════════════════════════════════════════════════

@student_facing_analytics_bp.route('/platform-standing', methods=['GET'])
@require_auth
def student_platform_standing():
    """
    Returns Track-2 competitive standing: rating, level, badges, streak, problems solved.
    """
    student_id = request.args.get('student_id') or g.user_id
    blocked = _enforce_self_scope(student_id)
    if blocked:
        return blocked

    standing = get_student_platform_standing(student_id, commit=False)
    return jsonify(standing), 200


@student_facing_analytics_bp.route('/practice-mastery', methods=['GET'])
@require_auth
def student_practice_mastery():
    """
    Returns practice topic strength across all nexlab topics.
    """
    student_id = request.args.get('student_id') or g.user_id
    blocked = _enforce_self_scope(student_id)
    if blocked:
        return blocked

    mastery = get_practice_topic_mastery(student_id)
    return jsonify({'topics': mastery}), 200


@student_facing_analytics_bp.route('/unlocks', methods=['GET'])
@require_auth
def student_content_unlocks():
    """
    Returns tiered content access and progression toward next unlock tier.
    """
    student_id = request.args.get('student_id') or g.user_id
    blocked = _enforce_self_scope(student_id)
    if blocked:
        return blocked

    unlocks = check_content_unlocks(student_id)
    return jsonify(unlocks), 200


@student_facing_analytics_bp.route('/knowledge-map', methods=['GET'])
@require_auth
def student_knowledge_map():
    """
    Returns the blended competency map fusing Academic and Practice mastery.
    """
    student_id = request.args.get('student_id') or g.user_id
    blocked = _enforce_self_scope(student_id)
    if blocked:
        return blocked

    target_iid = _resolve_target_institution_id(student_id)
    kmap = compute_blended_knowledge_map(student_id=student_id, institution_id=target_iid)
    return jsonify(kmap), 200


@student_facing_analytics_bp.route('/knowledge-map-dashboard', methods=['GET'])
@require_auth
def student_knowledge_map_dashboard():
    """
    Returns calculated interactive knowledge map analytics matching the reference mockup UI:
      - 5 KPI summary metrics (blended mastery, concepts mastered, strong areas, areas to improve, not started)
      - Hierarchical radial mindmap graph across 5 core domains with concept nodes and scores
      - Active concept deep diagnostics with mastery/practice/academic breakdown and recommended actions
      - Top strengths list (1-5)
      - Focus next list (1-5)
      - Learning path & unlocks progress
    """
    student_id = request.args.get('student_id') or g.user_id
    blocked = _enforce_self_scope(student_id)
    if blocked:
        return blocked

    view = request.args.get('view', 'blended')
    subject = request.args.get('subject', 'all')
    topic = request.args.get('topic', 'all')
    period = request.args.get('period', '30d')

    target_iid = _resolve_target_institution_id(student_id)
    from app.student_analytics.knowledge_map_builder import build_knowledge_map_dashboard_payload
    payload = build_knowledge_map_dashboard_payload(
        student_id=student_id,
        view=view,
        subject=subject,
        topic=topic,
        period=period,
        institution_id=target_iid,
    )
    return jsonify(payload), 200


@student_facing_analytics_bp.route('/academic-dashboard', methods=['GET'])
@require_auth
def student_academic_dashboard():
    """
    Returns calculated academic performance analytics matching the reference mockup UI:
      - 5 KPI summary metrics with sparklines & progress rings
      - 12-week academic performance trends across enrolled subjects
      - Subject performance with sparklines
      - Concept mastery bar levels
      - Attendance donut chart
      - Risk & guidance advice cards
      - Recent grades records
      - Course completion progress
    """
    student_id = request.args.get('student_id') or g.user_id
    blocked = _enforce_self_scope(student_id)
    if blocked:
        return blocked

    subject_id = request.args.get('subject_id')
    semester = request.args.get('semester')
    experiment_id = request.args.get('experiment_id')
    period = request.args.get('period', '30d')

    target_iid = _resolve_target_institution_id(student_id)
    from app.student_analytics.academic_dashboard_builder import build_academic_dashboard_payload
    payload = build_academic_dashboard_payload(
        student_id=student_id,
        subject_id=subject_id,
        semester=semester,
        experiment_id=experiment_id,
        period=period,
        institution_id=target_iid,
    )
    return jsonify(payload), 200


@student_facing_analytics_bp.route('/platform-dashboard', methods=['GET'])
@require_auth
def student_platform_dashboard():
    """
    Returns calculated platform performance practice analytics matching the reference mockup UI:
      - Profile standing with rating, level, streak, and badges
      - 4 KPI summary metrics (problems solved, acceptance rate, avg time, hints used)
      - 12-week dual-axis practice activity trend (problems line + XP bars)
      - Difficulty distribution donut chart
      - Topic performance with strongest and needs-focus toggles
      - Recent practice submissions table
      - Next unlock requirements
      - Platform leaderboards (global, topic, friends, institution)
    """
    student_id = request.args.get('student_id') or g.user_id
    blocked = _enforce_self_scope(student_id)
    if blocked:
        return blocked

    problem_type = request.args.get('problem_type', 'all')
    difficulty = request.args.get('difficulty', 'all')
    topic = request.args.get('topic', 'all')
    period = request.args.get('period', '30d')

    target_iid = _resolve_target_institution_id(student_id)
    from app.student_analytics.platform_dashboard_builder import build_platform_dashboard_payload
    payload = build_platform_dashboard_payload(
        student_id=student_id,
        problem_type=problem_type,
        difficulty=difficulty,
        topic=topic,
        period=period,
        institution_id=target_iid,
    )
    return jsonify(payload), 200




# ══════════════════════════════════════════════════════════════════════════════
# PUBLIC / PLATFORM LEADERBOARDS (Track 2)
# ══════════════════════════════════════════════════════════════════════════════

@platform_public_bp.route('/public-stats', methods=['GET'])
def platform_public_stats():
    """Real, unauthenticated platform counters for the sign-in / sign-up hero.

    Tenancy-safe: only aggregate counts, no names or per-tenant detail.
    """
    from app.db_rls import rls_bypass_context
    from app.models.user import User
    from app.models.institution import Institution
    from app.models.experiment import Experiment

    try:
        with rls_bypass_context():
            active_students = User.query.filter_by(role='student', is_active=True).count()
            institutions = Institution.query.count()
            experiments = Experiment.query.filter_by(is_published=True).count()
    except Exception:
        # Never fabricate a number if the probe fails.
        return jsonify({
            'active_students': None,
            'institutions': None,
            'experiments': None,
            'available': False,
        }), 200

    return jsonify({
        'active_students': active_students,
        'institutions': institutions,
        'experiments': experiments,
        'available': True,
    }), 200


@platform_public_bp.route('/leaderboard', methods=['GET'])
@require_auth
def platform_leaderboard():
    """
    Returns Track-2 platform leaderboard.
    Scopes: global, topic (needs scope_id), institution (needs scope_id).
    Periods: all_time, monthly, weekly.
    Enforces tenant privacy: NO private grades, risk, or proctor violations are returned.
    """
    scope = request.args.get('scope', 'global')
    scope_id = request.args.get('scope_id')
    period = request.args.get('period', 'all_time')
    try:
        limit = max(1, min(100, int(request.args.get('limit', 50))))
    except (TypeError, ValueError):
        limit = 50

    if scope == 'institution':
        if g.role != 'platform_admin':
            if not g.institution_id:
                return jsonify({'error': 'Institution leaderboard is unavailable for this account'}), 403
            if scope_id and scope_id != g.institution_id:
                return jsonify({'error': 'Access denied: rankings are limited to your institution'}), 403
            scope_id = g.institution_id
        elif not scope_id:
            scope_id = g.institution_id

    data = get_platform_leaderboard(
        scope=scope,
        scope_id=scope_id,
        period=period,
        current_student_id=g.user_id,
        limit=limit,
    )
    for entry in data.get('leaderboard', []):
        entry['is_current_user'] = entry.get('student_id') == g.user_id
    if data.get('my_standing'):
        data['my_standing']['is_current_user'] = data['my_standing'].get('student_id') == g.user_id
    return jsonify(data), 200

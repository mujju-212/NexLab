"""
app/admin/metrics.py — Platform-wide daily metric snapshots (Phase 3, M3).

One row per (day, metric) in platform_metrics_daily keeps the admin
dashboards O(1): trends read the snapshot table instead of recomputing
across the hot submission/usage tables. The nightly APScheduler job
(jobs.py, 'platform_metric_snapshots') refreshes yesterday; the backfill
helper recomputes history on demand.
"""
from datetime import datetime, timedelta

from flask import Blueprint, jsonify, request

from app.auth.utils import require_role
from app.extensions import db

admin_metrics_bp = Blueprint('admin_metrics', __name__)

METRICS = (
    'signups',            # users created that day (all roles)
    'platform_signups',   # direct platform_user accounts created that day
    'dau',                # distinct users with real activity that day
    'mau',                # distinct users active in trailing 30 days
    'solves',             # accepted practice submissions + course solves
    'submissions',        # practice submissions (graded, non-run)
    'exec_runs',          # sandbox executions (lab code attempts)
    'exec_errors',        # failed/errored sandbox executions
    'ai_calls',           # AIUsageLog rows
    'ai_tokens',          # total AI tokens consumed that day
    'ai_cost_usd',        # total estimated AI cost (USD) that day
    'ai_failed_calls',    # failed AI calls that day
    'proctor_events',     # proctor events recorded that day
    'plagiarism_flags',   # plagiarism flags detected that day
    'sessions_held',      # lab sessions scheduled that day
)


def compute_platform_daily(day) -> dict:
    """Live-compute every metric for one calendar day (UTC)."""
    from sqlalchemy import func
    from app.models.user import User
    from app.models.session import LabSession
    from app.models.ai_usage import AIUsageLog
    from app.models.submission import CodeAttempt
    from app.models.practice import PracticeSubmission
    from app.models.platform_content import PlatformProgress

    start = datetime.combine(day, datetime.min.time())
    end = start + timedelta(days=1)
    mau_start = end - timedelta(days=30)

    signups = User.query.filter(
        User.created_at >= start, User.created_at < end).count()
    platform_signups = User.query.filter(
        User.created_at >= start, User.created_at < end,
        User.role == 'platform_user').count()

    def _active_users_between(win_start, win_end) -> int:
        from sqlalchemy import union, select
        parts = [
            select(PracticeSubmission.student_id.label('uid')).where(
                PracticeSubmission.submitted_at >= win_start,
                PracticeSubmission.submitted_at < win_end,
                PracticeSubmission.student_id.isnot(None),
            ),
            select(CodeAttempt.student_id.label('uid')).where(
                CodeAttempt.submitted_at >= win_start,
                CodeAttempt.submitted_at < win_end,
                CodeAttempt.student_id.isnot(None),
            ),
            select(PlatformProgress.user_id.label('uid')).where(
                PlatformProgress.created_at >= win_start,
                PlatformProgress.created_at < win_end,
                PlatformProgress.user_id.isnot(None),
            ),
            select(AIUsageLog.user_id.label('uid')).where(
                AIUsageLog.created_at >= win_start,
                AIUsageLog.created_at < win_end,
                AIUsageLog.user_id.isnot(None),
            ),
        ]
        try:
            from app.models.exam import ExamAttempt
            parts.append(
                select(ExamAttempt.student_id.label('uid')).where(
                    ExamAttempt.started_at >= win_start,
                    ExamAttempt.started_at < win_end,
                    ExamAttempt.student_id.isnot(None),
                )
            )
        except Exception:
            pass
        unioned = union(*parts).subquery()
        return int(db.session.query(func.count()).select_from(unioned).scalar() or 0)

    dau = _active_users_between(start, end)
    mau = _active_users_between(mau_start, end)

    solves = PracticeSubmission.query.filter(
        PracticeSubmission.submitted_at >= start, PracticeSubmission.submitted_at < end,
        PracticeSubmission.status == 'Accepted',
        PracticeSubmission.is_run == False,  # noqa: E712
    ).count() + PlatformProgress.query.filter(
        PlatformProgress.solved_at >= start, PlatformProgress.solved_at < end,
        PlatformProgress.status == 'solved',
    ).count()

    submissions = PracticeSubmission.query.filter(
        PracticeSubmission.submitted_at >= start, PracticeSubmission.submitted_at < end,
        PracticeSubmission.is_run == False,  # noqa: E712
    ).count()

    exec_runs = CodeAttempt.query.filter(
        CodeAttempt.submitted_at >= start, CodeAttempt.submitted_at < end).count()
    exec_errors = 0
    try:
        exec_errors = CodeAttempt.query.filter(
            CodeAttempt.submitted_at >= start, CodeAttempt.submitted_at < end,
            CodeAttempt.status.in_(['error', 'runtime_error', 'timeout', 'failed', 'Error']),
        ).count()
    except Exception:
        exec_errors = 0

    ai_row = db.session.query(
        func.count(AIUsageLog.id),
        func.coalesce(func.sum(AIUsageLog.total_tokens), 0),
        func.coalesce(func.sum(AIUsageLog.estimated_cost_usd), 0.0),
    ).filter(
        AIUsageLog.created_at >= start, AIUsageLog.created_at < end,
    ).first()
    ai_calls = int(ai_row[0] or 0) if ai_row else 0
    ai_tokens = int(ai_row[1] or 0) if ai_row else 0
    ai_cost_usd = round(float(ai_row[2] or 0.0), 6) if ai_row else 0.0
    ai_failed_calls = AIUsageLog.query.filter(
        AIUsageLog.created_at >= start, AIUsageLog.created_at < end,
        AIUsageLog.success == False,  # noqa: E712
    ).count()

    proctor_events = 0
    try:
        from app.models.proctor_event import ProctorEvent
        proctor_events = ProctorEvent.query.filter(
            ProctorEvent.recorded_at >= start, ProctorEvent.recorded_at < end,
        ).count()
    except Exception:
        proctor_events = 0

    plagiarism_flags = 0
    try:
        from app.models.feedback import PlagiarismFlag
        plagiarism_flags = PlagiarismFlag.query.filter(
            PlagiarismFlag.detected_at >= start, PlagiarismFlag.detected_at < end,
        ).count()
    except Exception:
        plagiarism_flags = 0

    sessions_held = LabSession.query.filter(
        LabSession.scheduled_at >= start, LabSession.scheduled_at < end).count()

    return {
        'signups': signups,
        'platform_signups': platform_signups,
        'dau': dau,
        'mau': mau,
        'solves': solves,
        'submissions': submissions,
        'exec_runs': exec_runs,
        'exec_errors': exec_errors,
        'ai_calls': ai_calls,
        'ai_tokens': ai_tokens,
        'ai_cost_usd': ai_cost_usd,
        'ai_failed_calls': ai_failed_calls,
        'proctor_events': proctor_events,
        'plagiarism_flags': plagiarism_flags,
        'sessions_held': sessions_held,
    }


def snapshot_platform_metrics(day=None) -> dict:
    """Upsert one day's metrics (defaults to yesterday — the last full day)."""
    from sqlalchemy import text
    if day is None:
        day = (datetime.utcnow() - timedelta(days=1)).date()
    values = compute_platform_daily(day)
    for metric, value in values.items():
        db.session.execute(text("""
            INSERT INTO platform_metrics_daily (day, metric, institution_id, value)
            VALUES (:day, :metric, 'platform', :value)
            ON CONFLICT (day, metric, institution_id)
            DO UPDATE SET value = EXCLUDED.value, computed_at = now()
        """), {'day': day.isoformat(), 'metric': metric, 'value': value})
    db.session.commit()
    return {'day': day.isoformat(), **values}


def backfill_platform_metrics(days=30) -> dict:
    """Recompute the last N days (inclusive of today)."""
    done = []
    today = datetime.utcnow().date()
    for i in range(days):
        day = today - timedelta(days=i)
        snapshot_platform_metrics(day)
        done.append(day.isoformat())
    return {'days': done}


# ── endpoints ──────────────────────────────────────────────────────────────

@admin_metrics_bp.route('/analytics/snapshots', methods=['GET'])
@require_role('platform_admin')
def read_snapshots():
    """?metric=dau&days=30 — read the snapshot series for one metric."""
    from sqlalchemy import text
    metric = request.args.get('metric', 'dau')
    raw_days = request.args.get('days', '30')
    try:
        days = int(raw_days) if raw_days is not None and str(raw_days).strip() != '' else 30
    except (TypeError, ValueError):
        return jsonify({'error': 'days must be an integer between 7 and 365.'}), 400
    days = min(max(days, 7), 365)
    since = (datetime.utcnow() - timedelta(days=days)).date().isoformat()
    rows = db.session.execute(text("""
        SELECT day, value FROM platform_metrics_daily
        WHERE metric = :m AND institution_id = 'platform' AND day >= :since
        ORDER BY day ASC
    """), {'m': metric, 'since': since}).fetchall()
    return jsonify({
        'metric': metric,
        'series': [{'date': r[0].isoformat(), 'value': float(r[1])} for r in rows],
    }), 200


@admin_metrics_bp.route('/analytics/snapshots/backfill', methods=['POST'])
@require_role('platform_admin')
def run_backfill():
    """Recompute snapshots on demand (audited)."""
    from flask import g
    from app.models.academic import AuditLog
    body = request.get_json(silent=True)
    if body is None:
        body = {}
    elif not isinstance(body, dict):
        return jsonify({'error': 'Request body must be a JSON object.'}), 400
    raw_days = body.get('days', 30)
    if isinstance(raw_days, bool):
        return jsonify({'error': 'days must be an integer between 1 and 365.'}), 400
    try:
        days = int(raw_days) if raw_days is not None and str(raw_days).strip() != '' else 30
    except (TypeError, ValueError):
        return jsonify({'error': 'days must be an integer between 1 and 365.'}), 400
    days = min(max(days, 1), 365)
    res = backfill_platform_metrics(days)
    db.session.add(AuditLog(
        institution_id=None, actor_id=g.user_id, action='admin.metrics.backfill',
        target_type='system', target_id='platform_metrics_daily',
        detail=f'Backfilled {len(res["days"])} day(s) of platform metric snapshots',
        module='Platform Analytics', severity='low'))
    db.session.commit()
    return jsonify(res), 200

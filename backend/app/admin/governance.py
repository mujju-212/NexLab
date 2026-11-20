"""
app/admin/governance.py — Platform Admin: governance hardening (Phase 4).

  Impersonation  POST /admin/users/:id/impersonate → 30-minute read-only
                 "view as user" JWT (imp claim); /admin/impersonation/end
                 closes it. Every write path that matters rejects imp
                 tokens via auth.utils.reject_if_impersonating.
  Data exports   POST /admin/users/:id/export → GDPR JSON bundle job with
                 7-day expiry; GET /admin/exports(/:id) list/download.
  Jobs monitor   GET /admin/jobs — APScheduler registry + snapshot freshness.
  Audit export   GET /admin/governance/audit-logs/export — CSV stream.
"""
import csv
import io
import json
import os
from datetime import datetime, timedelta

from flask import Blueprint, Response, jsonify, request, g, send_file

from app.auth.utils import require_role, build_jwt_claims
from app.extensions import db
from app.models.academic import AuditLog
from app.models.governance import ImpersonationSession, DataExportJob
from app.models.user import User
from app.models.institution import Institution
from app.models.platform_admin import PlatformUserChangeRequest

admin_governance_bp = Blueprint('admin_governance', __name__)

_MANAGED_ROLES = {'institution_admin', 'instructor', 'student'}

IMPERSONATION_MINUTES = 30
EXPORT_EXPIRY_DAYS = 7


def _export_directory():
    return os.path.realpath(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'exports'))


def _remove_export_file(path):
    """Delete only files inside the dedicated export directory."""
    if not path:
        return False
    root = _export_directory()
    candidate = os.path.realpath(path)
    try:
        inside_root = os.path.commonpath((root, candidate)) == root
    except ValueError:
        inside_root = False
    if not inside_root:
        raise ValueError('Export path is outside the dedicated export directory.')
    if os.path.isfile(candidate):
        os.remove(candidate)
        return True
    return False


def cleanup_expired_exports(now=None):
    """Enforce the stated TTL and remove sensitive export files from disk."""
    now = now or datetime.utcnow()
    expired = DataExportJob.query.filter(
        DataExportJob.status == 'ready', DataExportJob.expires_at <= now).all()
    changed = 0
    for job in expired:
        try:
            _remove_export_file(job.file_path)
        except (OSError, ValueError):
            from flask import current_app
            current_app.logger.exception('Could not safely remove expired export %s', job.id)
            continue
        job.file_path = None
        job.status = 'expired'
        changed += 1
    if changed:
        db.session.commit()
    return changed


def _audit(action, detail, target_type, target_id, severity='medium'):
    db.session.add(AuditLog(
        institution_id=None, actor_id=g.user_id, action=action,
        target_type=target_type, target_id=target_id, detail=detail,
        module='Platform Governance', severity=severity,
        ip_address=request.remote_addr or '',
    ))


# ══ Two-person user role / institution changes ════════════════════════════

def _change_request_payload(item):
    user = User.query.get(item.user_id)
    requester = User.query.get(item.requested_by)
    reviewer = User.query.get(item.approved_by) if item.approved_by else None
    from_inst = Institution.query.get(item.from_institution_id) if item.from_institution_id else None
    to_inst = Institution.query.get(item.to_institution_id) if item.to_institution_id else None
    return {
        **item.to_dict(),
        'user_name': user.full_name if user else None,
        'user_email': user.email if user else None,
        'requester_name': requester.full_name if requester else None,
        'reviewer_name': reviewer.full_name if reviewer else None,
        'from_institution_name': from_inst.name if from_inst else None,
        'to_institution_name': to_inst.name if to_inst else None,
    }


@admin_governance_bp.route('/user-change-requests', methods=['GET'])
@require_role('platform_admin')
def list_user_change_requests():
    status = request.args.get('status', 'pending')
    query = PlatformUserChangeRequest.query
    if status != 'all':
        if status not in {'pending', 'approved', 'rejected'}:
            return jsonify({'error': 'status must be pending, approved, rejected, or all.'}), 400
        query = query.filter_by(status=status)
    rows = query.order_by(PlatformUserChangeRequest.created_at.desc()).limit(200).all()
    return jsonify({'requests': [_change_request_payload(row) for row in rows]}), 200


@admin_governance_bp.route('/user-change-requests', methods=['POST'])
@require_role('platform_admin')
def create_user_change_request():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({'error': 'Request body must be an object.'}), 400
    user_id = data.get('user_id')
    to_role = data.get('to_role')
    to_iid = data.get('to_institution_id')
    reason = data.get('reason')
    if not isinstance(user_id, str) or not user_id:
        return jsonify({'error': 'user_id is required.'}), 400
    if not isinstance(to_role, str) or to_role not in _MANAGED_ROLES:
        return jsonify({'error': 'to_role must be institution_admin, instructor, or student. Platform-admin grants are excluded.'}), 400
    if not isinstance(reason, str) or not 20 <= len(reason.strip()) <= 1000:
        return jsonify({'error': 'reason must be between 20 and 1000 characters.'}), 400
    target = User.query.get(user_id)
    if not target:
        return jsonify({'error': 'Target user not found.'}), 404
    if target.id == g.user_id:
        return jsonify({'error': 'You cannot request a role or institution change for yourself.'}), 400
    if target.role == 'platform_admin':
        return jsonify({'error': 'Platform-admin accounts cannot be changed through this workflow.'}), 403
    if not target.is_active:
        return jsonify({'error': 'Reactivate the user before requesting a role or institution move.'}), 409
    if not isinstance(to_iid, str) or not to_iid:
        return jsonify({'error': 'A destination institution is required for managed tenant roles.'}), 400
    institution = Institution.query.get(to_iid)
    if not institution:
        return jsonify({'error': 'Destination institution not found.'}), 404
    if not institution.is_active:
        return jsonify({'error': 'Destination institution must be active.'}), 409
    if target.role == to_role and target.institution_id == to_iid:
        return jsonify({'error': 'The requested role and institution already match the user.'}), 400
    pending = PlatformUserChangeRequest.query.filter_by(user_id=target.id, status='pending').first()
    if pending:
        return jsonify({'error': 'This user already has a pending role/institution change request.', 'request_id': pending.id}), 409

    change = PlatformUserChangeRequest(
        user_id=target.id, requested_by=g.user_id,
        from_role=target.role, from_institution_id=target.institution_id,
        to_role=to_role, to_institution_id=to_iid, reason=reason.strip(), status='pending',
    )
    db.session.add(change)
    db.session.flush()
    _audit('admin.user.change_request.create',
           f'Request {change.id}: {target.email} {target.role}/{target.institution_id} -> {to_role}/{to_iid}. Reason: {change.reason}',
           'user', target.id, severity='high')
    db.session.commit()
    return jsonify({'request': _change_request_payload(change)}), 201


def _decide_user_change(change_id, decision):
    change = PlatformUserChangeRequest.query.get_or_404(change_id)
    if change.status != 'pending':
        return jsonify({'error': f'Request is already {change.status}.'}), 409
    if change.requested_by == g.user_id:
        return jsonify({'error': 'A different platform admin must review this request.'}), 403
    data = request.get_json(silent=True) or {}
    if not isinstance(data, dict):
        return jsonify({'error': 'Request body must be an object.'}), 400
    note = data.get('review_note', '')
    if not isinstance(note, str) or len(note.strip()) > 1000:
        return jsonify({'error': 'review_note must be text up to 1000 characters.'}), 400

    target = User.query.get(change.user_id)
    if not target:
        return jsonify({'error': 'Target user no longer exists.'}), 409
    if target.role != change.from_role or target.institution_id != change.from_institution_id:
        return jsonify({'error': 'The target user changed since this request was submitted. Reject and create a new request.'}), 409

    destination = None
    if decision == 'approved':
        destination = Institution.query.get(change.to_institution_id)
        if not destination or not destination.is_active:
            return jsonify({'error': 'Destination institution is missing or inactive.'}), 409

    change.status = decision
    change.approved_by = g.user_id
    change.review_note = note.strip() or None
    change.decided_at = datetime.utcnow()
    if decision == 'approved':
        from app.models.academic import SectionStudent, SectionSubject
        inst_changed = (change.from_institution_id != change.to_institution_id)
        leaving_instructor = inst_changed or (change.from_role == 'instructor' and change.to_role != 'instructor')
        leaving_student = inst_changed or (change.from_role == 'student' and change.to_role != 'student')

        if leaving_instructor:
            primary_teaching = SectionSubject.query.filter_by(instructor_id=target.id).all()
            if primary_teaching:
                db.session.rollback()
                return jsonify({
                    'error': 'Cannot approve transfer while user is primary instructor on active section subjects; reassign those classes first.',
                    'active_section_subject_ids': [ss.id for ss in primary_teaching],
                }), 409

        removed_enrollments = 0
        cleared_co_teaching = 0
        if leaving_student:
            removed_enrollments = SectionStudent.query.filter_by(student_id=target.id).delete(synchronize_session=False)
        if leaving_instructor:
            cleared_co_teaching = (
                SectionSubject.query
                .filter_by(co_instructor_id=target.id)
                .update({SectionSubject.co_instructor_id: None}, synchronize_session=False)
            )

        old_department_id = target.department_id
        target.role = change.to_role
        target.institution_id = change.to_institution_id
        if inst_changed:
            # Department IDs are institution-scoped; retaining the old FK would
            # leave the new tenant with a cross-tenant department assignment.
            target.department_id = None
        target.force_logout_at = datetime.utcnow()
        department_note = ' Cleared old tenant department assignment.' if old_department_id and target.department_id is None else ''
        membership_note = ''
        if removed_enrollments or cleared_co_teaching:
            membership_note = f' Cleaned {removed_enrollments} section enrollments and {cleared_co_teaching} co-instructor assignments.'
        _audit('admin.user.change_request.approve',
               f'Approved request {change.id}: {target.email} now {target.role} at institution {target.institution_id}.{department_note}{membership_note}',
               'user', target.id, severity='high')
    else:
        _audit('admin.user.change_request.reject',
               f'Rejected request {change.id} for {target.email}. Note: {note.strip() or "none"}',
               'user', target.id, severity='high')
    db.session.commit()
    if decision == 'approved':
        from app.auth.utils import invalidate_force_logout_cache
        invalidate_force_logout_cache(target.id)
    return jsonify({'request': _change_request_payload(change), 'message': f'Request {decision}.'}), 200


@admin_governance_bp.route('/user-change-requests/<request_id>/approve', methods=['POST'])
@require_role('platform_admin')
def approve_user_change_request(request_id):
    return _decide_user_change(request_id, 'approved')


@admin_governance_bp.route('/user-change-requests/<request_id>/reject', methods=['POST'])
@require_role('platform_admin')
def reject_user_change_request(request_id):
    return _decide_user_change(request_id, 'rejected')


# ══ Impersonation ══════════════════════════════════════════════════════════

@admin_governance_bp.route('/users/<user_id>/impersonate', methods=['POST'])
@require_role('platform_admin')
def impersonate(user_id):
    """Mint a short-lived read-only 'view as user' token. A reason is
    mandatory, platform-admin targets are blocked, and only one active
    impersonation per admin is allowed at a time."""
    from flask_jwt_extended import create_access_token
    target = User.query.get(user_id)
    if not target:
        return jsonify({'error': 'User not found.'}), 404
    if target.role == 'platform_admin':
        return jsonify({'error': 'Platform admin accounts cannot be impersonated.'}), 403

    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({'error': 'Request body must be a JSON object.'}), 400
    raw_reason = data.get('reason')
    if not isinstance(raw_reason, str) or not raw_reason.strip():
        return jsonify({'error': 'An impersonation reason is required.'}), 400
    reason = raw_reason.strip()

    active = ImpersonationSession.query.filter_by(
        admin_id=g.user_id, ended_at=None, revoked=False).first()
    if active:
        return jsonify({'error': 'End your current impersonation session first.'}), 409

    sess = ImpersonationSession(admin_id=g.user_id, target_id=target.id, reason=reason)
    db.session.add(sess)
    db.session.flush()

    claims = build_jwt_claims(target)
    claims['imp'] = {'by': g.user_id, 'sid': sess.id}
    token = create_access_token(
        identity=target.id, additional_claims=claims,
        expires_delta=timedelta(minutes=IMPERSONATION_MINUTES))

    _audit('admin.user.impersonate',
           f'Impersonating {target.email} — {reason} (session {sess.id[:8]}, '
           f'{IMPERSONATION_MINUTES} min, read-only)', 'user', target.id, severity='high')
    db.session.commit()
    return jsonify({
        'token': token,
        'session_id': sess.id,
        'expires_in_minutes': IMPERSONATION_MINUTES,
        'read_only': True,
    }), 201


@admin_governance_bp.route('/impersonation/end', methods=['POST'])
@require_role('student', 'platform_user', 'instructor', 'institution_admin', 'platform_admin')
def end_impersonation():
    """Close the impersonation session. Callable with EITHER the impersonation
    token itself (role claim = target) or the admin's own token."""
    from flask_jwt_extended import get_jwt
    claims = get_jwt()
    imp = claims.get('imp')
    if imp:
        imp_sid = imp.get('sid') if isinstance(imp, dict) else None
        if not imp_sid:
            return jsonify({'error': 'Invalid impersonation session.'}), 400
        sess = ImpersonationSession.query.get(imp_sid)
        if not sess or sess.ended_at or sess.revoked:
            return jsonify({'ended': True, 'already': True}), 200
        sess.ended_at = datetime.utcnow()
        _audit('admin.user.impersonate_end',
               f'Impersonation session {sess.id[:8]} ended by the banner',
               'user', sess.target_id, severity='low')
        db.session.commit()
        return jsonify({'ended': True}), 200

    # admin path: end by session_id
    if claims.get('role') != 'platform_admin':
        return jsonify({'error': 'Insufficient permissions'}), 403
    _body = request.get_json(silent=True)
    if _body is not None and not isinstance(_body, dict):
        return jsonify({'error': 'Request body must be a JSON object.'}), 400
    sid = (_body or {}).get('session_id')
    if sid is not None and not isinstance(sid, str):
        return jsonify({'error': 'session_id must be a string.'}), 400
    sess = ImpersonationSession.query.get(sid) if sid else ImpersonationSession.query.filter_by(
        admin_id=g.user_id, ended_at=None, revoked=False).first()
    if not sess:
        return jsonify({'error': 'No active impersonation session.'}), 404
    if sess.admin_id != g.user_id:
        return jsonify({'error': "Cannot end another administrator's impersonation session."}), 403
    sess.ended_at = datetime.utcnow()
    _audit('admin.user.impersonate_end',
           f'Impersonation session {sess.id[:8]} ended by admin', 'user', sess.target_id,
           severity='low')
    db.session.commit()
    return jsonify({'ended': True}), 200


@admin_governance_bp.route('/impersonation/history', methods=['GET'])
@require_role('platform_admin')
def impersonation_history():
    rows = (ImpersonationSession.query
            .order_by(ImpersonationSession.started_at.desc()).limit(50).all())
    admin_ids = {r.admin_id for r in rows} | {r.target_id for r in rows}
    names = {u.id: (u.full_name, u.email) for u in
             User.query.filter(User.id.in_(admin_ids)).all()} if admin_ids else {}
    return jsonify({'sessions': [{
        **r.to_dict(),
        'admin_name': names.get(r.admin_id, (None, None))[0],
        'target_name': names.get(r.target_id, (None, None))[0],
        'target_email': names.get(r.target_id, (None, None))[1],
    } for r in rows]}), 200


# ══ Data export jobs (GDPR / portability) ══════════════════════════════════

def _build_export_bundle(user):
    from app.models.platform_content import PlatformProgress, PlatformExercise, PlatformCourse
    from app.models.practice import PracticeSubmission, StudentXP
    from app.models.grading import Grade
    from app.models.exam import ExamAttempt
    from app.models.submission import CodeAttempt
    from sqlalchemy import or_

    bundle = {
        'generated_at': datetime.utcnow().isoformat() + 'Z',
        'kind': 'gdpr_portability_bundle',
        'profile': user.to_dict(include_sensitive=True) if hasattr(user.to_dict, '__call__') else user.to_dict(),
        'platform_progress': [p.to_dict() for p in
                              PlatformProgress.query.filter_by(user_id=user.id).all()],
        'practice_submissions': [s.to_dict() for s in
                                 PracticeSubmission.query.filter_by(student_id=user.id).all()],
        'code_attempts': [a.to_dict() for a in
                          CodeAttempt.query.filter_by(student_id=user.id).all()],
        'grades': [gr.to_dict() for gr in Grade.query.filter_by(student_id=user.id).all()],
        'exam_attempts': [ea.to_dict() for ea in
                          ExamAttempt.query.filter_by(student_id=user.id).all()],
        'xp': (StudentXP.query.filter_by(student_id=user.id).first() or None).to_dict()
              if StudentXP.query.filter_by(student_id=user.id).first() else None,
        'audit_about_user': [l.to_dict() for l in
                             AuditLog.query.filter(
                                 AuditLog.target_id == user.id,
                                 AuditLog.target_type == 'user').limit(200).all()],
    }
    return bundle


@admin_governance_bp.route('/users/<user_id>/export', methods=['POST'])
@require_role('platform_admin')
def create_export(user_id):
    user = User.query.get(user_id)
    if not user:
        return jsonify({'error': 'User not found.'}), 404
    raw_body = request.get_json(silent=True)
    if raw_body is None:
        data = {}
    elif isinstance(raw_body, dict):
        data = raw_body
    else:
        return jsonify({'error': 'Request body must be a JSON object.'}), 400
    kind = data.get('kind', 'gdpr')
    if kind != 'gdpr':
        return jsonify({'error': "kind must be 'gdpr'."}), 400

    job = DataExportJob(
        user_id=user.id, requested_by=g.user_id, kind=kind,
        status='pending',
        expires_at=datetime.utcnow() + timedelta(days=EXPORT_EXPIRY_DAYS))
    db.session.add(job)
    db.session.flush()

    try:
        bundle = _build_export_bundle(user)
        out_dir = _export_directory()
        os.makedirs(out_dir, mode=0o700, exist_ok=True)
        try:
            os.chmod(out_dir, 0o700)
        except OSError:
            pass
        path = os.path.join(out_dir, f'{kind}_{user.id[:8]}_{job.id[:8]}.json')
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, 'w', encoding='utf-8') as f:
            json.dump(bundle, f, indent=2, default=str)
        job.file_path = path
        job.status = 'ready'
        _audit('admin.user.export', f'GDPR export generated for {user.email}',
               'user', user.id, severity='medium')
    except Exception as exc:
        _uid = user_id
        _kind = kind
        _actor = g.user_id
        db.session.rollback()
        from flask import current_app
        current_app.logger.warning('[governance] GDPR export failed for %s: %s', _uid, exc)
        job = DataExportJob(
            user_id=_uid,
            requested_by=_actor,
            kind=_kind,
            status='failed',
        )
        db.session.add(job)
        _audit('admin.user.export', f'GDPR export FAILED for user {_uid}: {exc}',
               'user', _uid, severity='high')
    db.session.commit()
    return jsonify({'job': job.to_dict()}), 201


@admin_governance_bp.route('/exports', methods=['GET'])
@require_role('platform_admin')
def list_exports():
    cleanup_expired_exports()
    rows = DataExportJob.query.order_by(DataExportJob.created_at.desc()).limit(50).all()
    return jsonify({'jobs': [j.to_dict() for j in rows]}), 200


@admin_governance_bp.route('/exports/<job_id>', methods=['GET'])
@require_role('platform_admin')
def download_export(job_id):
    job = DataExportJob.query.get(job_id)
    if not job:
        return jsonify({'error': 'Export job not found.'}), 404
    if job.expires_at and job.expires_at <= datetime.utcnow():
        cleanup_expired_exports()
        return jsonify({'error': 'Export expired.'}), 410
    if job.status != 'ready' or not job.file_path:
        return jsonify({'error': 'Export unavailable or expired.'}), 410
    path = os.path.realpath(job.file_path)
    try:
        if os.path.commonpath((_export_directory(), path)) != _export_directory():
            return jsonify({'error': 'Export unavailable.'}), 410
    except ValueError:
        return jsonify({'error': 'Export unavailable.'}), 410
    if not os.path.isfile(path):
        return jsonify({'error': 'Export unavailable or expired.'}), 410
    return send_file(path, as_attachment=True,
                     download_name=os.path.basename(path),
                     mimetype='application/json')


# ══ Jobs monitor ════════════════════════════════════════════════════════════

@admin_governance_bp.route('/jobs', methods=['GET'])
@require_role('platform_admin')
def jobs_monitor():
    from app.jobs import scheduler
    from sqlalchemy import text
    from datetime import timezone
    def _iso_utc(dt):
        if not dt:
            return None
        if dt.tzinfo is not None:
            return dt.astimezone(timezone.utc).isoformat().replace('+00:00', 'Z')
        return dt.isoformat() + 'Z'
    jobs = []
    try:
        for j in scheduler.get_jobs():
            jobs.append({
                'id': j.id,
                'trigger': str(j.trigger),
                'next_run': _iso_utc(getattr(j, 'next_run_time', None)),
            })
    except Exception as exc:
        from flask import current_app
        current_app.logger.warning('[governance] scheduler.get_jobs failed: %s', exc)
    snap = db.session.execute(text("""
        SELECT metric, MAX(day) AS last_day, MAX(computed_at) AS last_computed
        FROM platform_metrics_daily GROUP BY metric ORDER BY metric
    """)).fetchall()
    return jsonify({
        'scheduler_running': bool(scheduler.running),
        'jobs': jobs,
        'metric_snapshots': [{
            'metric': r[0],
            'last_day': r[1].isoformat() if r[1] else None,
            'last_computed': _iso_utc(r[2]),
        } for r in snap],
    }), 200


# ══ Audit CSV export ═══════════════════════════════════════════════════════

@admin_governance_bp.route('/governance/audit-logs/export', methods=['GET'])
@require_role('platform_admin')
def audit_csv():
    try:
        days = min(max(int(request.args.get('days', 30) or 30), 1), 365)
    except (TypeError, ValueError):
        days = 30
    since = datetime.utcnow() - timedelta(days=days)
    q = AuditLog.query.filter(AuditLog.created_at >= since)
    if request.args.get('institution_id'):
        q = q.filter_by(institution_id=request.args['institution_id'])
    logs = q.order_by(AuditLog.created_at.desc()).limit(20000).all()

    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(['id', 'created_at', 'actor', 'action', 'severity', 'module',
                'institution_id', 'target_type', 'target_id', 'detail', 'ip'])
    def _csv_safe(v):
        if isinstance(v, str) and v and v[0] in ('=', '+', '-', '@', '\t', '\r'):
            return "'" + v
        return v

    for l in logs:
        w.writerow([_csv_safe(c) for c in [
            l.id,
            l.created_at.isoformat() if l.created_at else '',
            l.actor.full_name if l.actor else l.actor_id,
            l.action, l.severity, l.module or '',
            l.institution_id or 'platform', l.target_type or '', l.target_id or '',
            (l.detail or '').replace('\n', ' '),
            l.ip_address or '',
        ]])
    _audit('admin.audit.export', f'Audit CSV export: {len(logs)} rows ({days}d)',
           'system', 'audit_logs', severity='medium')
    db.session.commit()
    return Response(
        buf.getvalue(), mimetype='text/csv',
        headers={'Content-Disposition':
                 f'attachment; filename=nexlab_audit_{datetime.utcnow().strftime("%Y%m%d")}.csv'})

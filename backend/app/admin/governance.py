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

from flask import Blueprint, Response, jsonify, request, g, send_file, stream_with_context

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

def _change_request_payloads(items):
    if not items:
        return []
    user_ids = set()
    inst_ids = set()
    for item in items:
        if item.user_id:
            user_ids.add(item.user_id)
        if item.requested_by:
            user_ids.add(item.requested_by)
        if item.approved_by:
            user_ids.add(item.approved_by)
        if item.from_institution_id:
            inst_ids.add(item.from_institution_id)
        if item.to_institution_id:
            inst_ids.add(item.to_institution_id)
    users = {u.id: u for u in User.query.filter(User.id.in_(user_ids)).all()} if user_ids else {}
    insts = {i.id: i for i in Institution.query.filter(Institution.id.in_(inst_ids)).all()} if inst_ids else {}
    out = []
    for item in items:
        user = users.get(item.user_id)
        requester = users.get(item.requested_by)
        reviewer = users.get(item.approved_by) if item.approved_by else None
        from_inst = insts.get(item.from_institution_id) if item.from_institution_id else None
        to_inst = insts.get(item.to_institution_id) if item.to_institution_id else None
        out.append({
            **item.to_dict(),
            'user_name': user.full_name if user else None,
            'user_email': user.email if user else None,
            'requester_name': requester.full_name if requester else None,
            'reviewer_name': reviewer.full_name if reviewer else None,
            'from_institution_name': from_inst.name if from_inst else None,
            'to_institution_name': to_inst.name if to_inst else None,
        })
    return out


def _change_request_payload(item):
    return _change_request_payloads([item])[0]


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
    return jsonify({'requests': _change_request_payloads(rows)}), 200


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
    if not target.is_active or (target.status or 'active') != 'active':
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
    q_change = PlatformUserChangeRequest.query.filter_by(id=change_id)
    try:
        if db.engine.dialect.name != 'sqlite':
            q_change = q_change.with_for_update()
    except Exception:
        pass
    change = q_change.first()
    if not change:
        return jsonify({'error': 'Change request not found.'}), 404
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

    q_target = User.query.filter_by(id=change.user_id)
    try:
        if db.engine.dialect.name != 'sqlite':
            q_target = q_target.with_for_update()
    except Exception:
        pass
    target = q_target.first()
    if not target:
        return jsonify({'error': 'Target user no longer exists.'}), 409
    if decision == 'approved' and (not target.is_active or (target.status or 'active') != 'active'):
        return jsonify({'error': 'Cannot approve transfer for a suspended or inactive user.'}), 409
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
    if not target.is_active:
        return jsonify({'error': 'Inactive users cannot be impersonated.'}), 400
    if getattr(target, 'is_suspended', False) or (
        target.status == 'suspended'
        and (target.suspended_until is None or target.suspended_until > datetime.utcnow())
    ):
        return jsonify({'error': 'Suspended users cannot be impersonated.'}), 400

    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({'error': 'Request body must be a JSON object.'}), 400
    raw_reason = data.get('reason')
    if not isinstance(raw_reason, str) or not raw_reason.strip():
        return jsonify({'error': 'An impersonation reason is required.'}), 400
    reason = raw_reason.strip()

    # Lock the admin row so concurrent impersonate requests serialize on PostgreSQL.
    User.query.filter_by(id=g.user_id).with_for_update().first()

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
        if str(sess.target_id) != str(g.user_id) and str(sess.admin_id) != str(g.user_id):
            return jsonify({'error': 'Impersonation session does not match token identity.'}), 403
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

    student_xp = StudentXP.query.filter_by(student_id=user.id).first()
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
        'xp': student_xp.to_dict() if student_xp else None,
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
            expires_at=datetime.utcnow() + timedelta(hours=24),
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
    _audit('admin.user.export_download',
           f'GDPR export {job.id} downloaded for user {job.user_id}',
           'data_export', job.id, severity='high')
    db.session.commit()
    return send_file(path, as_attachment=True,
                     download_name=os.path.basename(path),
                     mimetype='application/json')


# ══ Jobs monitor & control ══════════════════════════════════════════════════

_JOB_MANUAL_STATE = {}  # fallback in-memory tracking when scheduler isn't running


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
            next_run = getattr(j, 'next_run_time', None)
            paused = (next_run is None) or bool(_JOB_MANUAL_STATE.get(j.id, {}).get('paused', False))
            jobs.append({
                'id': j.id,
                'name': getattr(j, 'name', None) or j.id,
                'trigger': str(j.trigger),
                'schedule': str(j.trigger),
                'next_run': _iso_utc(next_run),
                'paused': paused,
                'status': 'paused' if paused else 'scheduled',
                'last_manual_run': _JOB_MANUAL_STATE.get(j.id, {}).get('last_manual_run'),
            })
    except Exception as exc:
        from flask import current_app
        current_app.logger.warning('[governance] scheduler.get_jobs failed: %s', exc)
    snap = []
    try:
        snap = db.session.execute(text("""
            SELECT metric, MAX(day) AS last_day, MAX(computed_at) AS last_computed
            FROM platform_metrics_daily GROUP BY metric ORDER BY metric
        """)).fetchall()
    except Exception:
        db.session.rollback()
    return jsonify({
        'scheduler_running': bool(scheduler.running),
        'jobs': jobs,
        'metric_snapshots': [{
            'metric': r[0],
            'last_day': r[1].isoformat() if hasattr(r[1], 'isoformat') else (str(r[1]) if r[1] else None),
            'last_computed': _iso_utc(r[2]) if hasattr(r[2], 'isoformat') else (str(r[2]) if r[2] else None),
        } for r in snap],
    }), 200


@admin_governance_bp.route('/jobs/<job_id>/run', methods=['POST'])
@require_role('platform_admin')
def run_job_now(job_id):
    """Trigger a scheduled background job immediately or record a manual run."""
    from app.jobs import scheduler
    now_iso = datetime.utcnow().isoformat() + 'Z'
    job = None
    try:
        job = scheduler.get_job(job_id)
    except Exception:
        job = None

    ran_inline = False
    error_msg = None
    if job is not None and callable(getattr(job, 'func', None)):
        try:
            job.func()
            ran_inline = True
        except Exception as exc:
            error_msg = str(exc)[:300]

    state = _JOB_MANUAL_STATE.setdefault(job_id, {})
    state['last_manual_run'] = now_iso
    _audit(
        'admin.jobs.manual_run',
        f'Triggered job {job_id!r} (found={job is not None}, ran_inline={ran_inline}'
        + (f', error={error_msg}' if error_msg else '') + ')',
        'job', job_id, severity='medium',
    )
    db.session.commit()

    if error_msg:
        return jsonify({
            'job_id': job_id,
            'status': 'error',
            'ran_inline': False,
            'last_manual_run': now_iso,
            'error': error_msg,
        }), 500
    return jsonify({
        'job_id': job_id,
        'status': 'completed' if ran_inline else 'recorded',
        'job_found': job is not None,
        'ran_inline': ran_inline,
        'last_manual_run': now_iso,
    }), 200


@admin_governance_bp.route('/jobs/<job_id>/toggle', methods=['POST'])
@require_role('platform_admin')
def toggle_job(job_id):
    """Pause or resume a scheduled background job."""
    from app.jobs import scheduler
    data = request.get_json(silent=True) or {}
    if not isinstance(data, dict):
        return jsonify({'error': 'Request body must be a JSON object.'}), 400

    state = _JOB_MANUAL_STATE.setdefault(job_id, {})
    if 'paused' in data and isinstance(data['paused'], bool):
        new_paused = data['paused']
    elif 'enabled' in data and isinstance(data['enabled'], bool):
        new_paused = not data['enabled']
    else:
        new_paused = not bool(state.get('paused', False))

    scheduler_updated = False
    try:
        job = scheduler.get_job(job_id)
        if job is not None:
            if new_paused:
                scheduler.pause_job(job_id)
            else:
                scheduler.resume_job(job_id)
            scheduler_updated = True
    except Exception as exc:
        from flask import current_app
        current_app.logger.warning('[governance] toggle_job %s failed: %s', job_id, exc)

    state['paused'] = new_paused
    _audit(
        'admin.jobs.toggle',
        f'Job {job_id!r} set to {"paused" if new_paused else "active"} (scheduler_updated={scheduler_updated})',
        'job', job_id, severity='medium',
    )
    db.session.commit()
    return jsonify({
        'job_id': job_id,
        'paused': new_paused,
        'status': 'paused' if new_paused else 'scheduled',
        'scheduler_updated': scheduler_updated,
    }), 200


# ══ Cross-tenant integrity escalations ══════════════════════════════════════

@admin_governance_bp.route('/integrity/escalations', methods=['GET'])
@require_role('platform_admin')
def integrity_escalations():
    """Paginated cross-tenant view of high-severity proctor events & unresolved plagiarism flags."""
    from app.models.proctor_event import ProctorEvent
    from app.models.feedback import PlagiarismFlag

    kind = (request.args.get('type') or 'all').strip().lower()  # all | proctor | plagiarism
    institution_id = (request.args.get('institution_id') or '').strip()
    try:
        page = min(max(int(request.args.get('page', 1) or 1), 1), 100)
    except (TypeError, ValueError):
        page = 1
    try:
        per_page = min(max(int(request.args.get('per_page', 30) or 30), 1), 100)
    except (TypeError, ValueError):
        per_page = 30
    fetch_limit = min(per_page * page, 5000)

    proctor_items = []
    plagiarism_items = []
    proctor_total = 0
    plagiarism_total = 0

    if kind in ('all', 'proctor'):
        pq = ProctorEvent.query.filter(ProctorEvent.severity == 'high')
        if institution_id:
            pq = pq.filter(ProctorEvent.institution_id == institution_id)
        proctor_total = pq.count()
        proctor_items = pq.order_by(ProctorEvent.recorded_at.desc()).limit(fetch_limit).all()

    if kind in ('all', 'plagiarism'):
        fq = PlagiarismFlag.query.filter(PlagiarismFlag.status.in_(['pending', 'open', 'flagged']))
        if institution_id:
            fq = fq.filter(PlagiarismFlag.institution_id == institution_id)
        plagiarism_total = fq.count()
        plagiarism_items = fq.order_by(PlagiarismFlag.detected_at.desc()).limit(fetch_limit).all()

    inst_ids = (
        {e.institution_id for e in proctor_items if e.institution_id}
        | {f.institution_id for f in plagiarism_items if f.institution_id}
    )
    user_ids = (
        {e.student_id for e in proctor_items if e.student_id}
        | {f.student_a_id for f in plagiarism_items if f.student_a_id}
        | {f.student_b_id for f in plagiarism_items if f.student_b_id}
    )
    inst_map = {i.id: i.name for i in Institution.query.filter(Institution.id.in_(inst_ids)).all()} if inst_ids else {}
    user_map = {u.id: u.full_name for u in User.query.filter(User.id.in_(user_ids)).all()} if user_ids else {}

    combined = []
    for e in proctor_items:
        combined.append({
            'id': e.id,
            'type': 'proctor',
            'institution_id': e.institution_id,
            'institution_name': inst_map.get(e.institution_id, 'Unknown'),
            'severity': e.severity or 'high',
            'status': 'open',
            'event_type': e.event_type,
            'student_id': e.student_id,
            'student_name': user_map.get(e.student_id, 'Student'),
            'session_id': e.session_id,
            'exam_id': e.exam_id,
            'timestamp': e.recorded_at.isoformat() + 'Z' if e.recorded_at else None,
        })
    for f in plagiarism_items:
        combined.append({
            'id': f.id,
            'type': 'plagiarism',
            'institution_id': f.institution_id,
            'institution_name': inst_map.get(f.institution_id, 'Unknown'),
            'severity': 'high' if (f.similarity_pct or 0) >= 85 else 'medium',
            'status': f.status,
            'similarity_pct': float(f.similarity_pct or 0),
            'student_a_id': f.student_a_id,
            'student_a_name': user_map.get(f.student_a_id, 'Student A'),
            'student_b_id': f.student_b_id,
            'student_b_name': user_map.get(f.student_b_id, 'Student B'),
            'session_id': f.session_id,
            'experiment_id': f.experiment_id,
            'timestamp': f.detected_at.isoformat() + 'Z' if f.detected_at else None,
        })

    combined.sort(key=lambda x: x.get('timestamp') or '', reverse=True)
    total = proctor_total + plagiarism_total
    start_idx = (page - 1) * per_page
    paged_items = combined[start_idx:start_idx + per_page]

    return jsonify({
        'escalations': paged_items,
        'total': total,
        'counts': {
            'proctor_high': proctor_total,
            'plagiarism_unresolved': plagiarism_total,
            'total': total,
        },
        'page': page,
        'per_page': per_page,
    }), 200


# ══ GDPR Erasure ════════════════════════════════════════════════════════════

@admin_governance_bp.route('/users/<user_id>/gdpr-erase', methods=['POST'])
@require_role('platform_admin')
def gdpr_erase_user(user_id):
    """Anonymize PII on a user account and deactivate it. Requires confirm=True."""
    data = request.get_json(silent=True)
    if not isinstance(data, dict) or data.get('confirm') is not True:
        return jsonify({'error': 'Explicit confirmation ({"confirm": true}) is required for GDPR erasure.'}), 400

    user = User.query.get(user_id)
    if not user:
        return jsonify({'error': 'User not found.'}), 404
    if user.role == 'platform_admin':
        return jsonify({'error': 'Platform admin accounts cannot be GDPR-erased via this endpoint.'}), 403
    if user.id == g.user_id:
        return jsonify({'error': 'You cannot erase your own account.'}), 400
    if (user.status or '') == 'pending_deletion' or (
        isinstance(user.email, str) and user.email.endswith('@anonymized.nexlab.local')
    ):
        return jsonify({'error': 'User account has already been GDPR-erased.'}), 409

    raw_reason = data.get('reason')
    if raw_reason is not None and not isinstance(raw_reason, str):
        return jsonify({'error': 'reason must be a string.'}), 400
    reason = (raw_reason or 'GDPR right-to-erasure request').strip()[:500]
    anon_token = user.id[:8]

    user.email = f'deleted-{user.id}@anonymized.nexlab.local'
    user.full_name = f'Deleted User {anon_token}'
    user.first_name = None
    user.last_name = None
    user.phone = None
    user.location = ''
    user.profile_pic_url = None
    user.bio = ''
    user.website = None
    user.github_url = None
    user.linkedin_url = None
    user.roll_number = None
    user.staff_id = None
    user.totp_secret = None
    user.two_factor_enabled = False
    user.is_active = False
    user.status = 'pending_deletion'
    user.suspension_reason = f'GDPR erased: {reason}'
    user.force_logout_at = datetime.utcnow()

    _audit(
        'admin.user.gdpr_erase',
        f'GDPR erased PII for user {user.id}. Reason: {reason}',
        'user', user.id, severity='critical',
    )
    db.session.commit()
    try:
        from app.auth.utils import invalidate_force_logout_cache
        invalidate_force_logout_cache(user.id)
    except Exception:
        pass
    try:
        from app.notifications import emit_session_revoked
        emit_session_revoked(user_id=user.id, reason='Account GDPR-erased')
    except Exception:
        pass
    return jsonify({
        'erased': True,
        'user_id': user.id,
        'anonymized_email': user.email,
        'is_active': False,
        'status': user.status,
    }), 200


# ══ Expanded Feature Flags ══════════════════════════════════════════════════

_GOVERNANCE_FEATURE_FLAGS = (
    'ai_enabled',
    'ai_agent_enabled',
    'livekit_enabled',
    'proctoring_enabled',
    'plagiarism_enabled',
    'allow_self_registration',
    'ai_hints_enabled',
    'code_execution_enabled',
)


@admin_governance_bp.route('/governance/features', methods=['GET'])
@require_role('platform_admin')
def get_governance_features():
    """Return expanded platform-wide feature flags."""
    from app.models.institution import PlatformConfig
    flags = {
        k: str(PlatformConfig.get(k, 'true')).lower() == 'true'
        for k in _GOVERNANCE_FEATURE_FLAGS
    }
    return jsonify({'features': flags}), 200


@admin_governance_bp.route('/governance/features', methods=['PATCH'])
@require_role('platform_admin')
def update_governance_features():
    """Batch-update one or more expanded platform-wide feature flags."""
    from app.models.institution import PlatformConfig
    data = request.get_json(silent=True)
    if not isinstance(data, dict) or not data:
        return jsonify({'error': 'Request body must be a non-empty JSON object.'}), 400
    unknown = sorted(set(data) - set(_GOVERNANCE_FEATURE_FLAGS))
    if unknown:
        return jsonify({'error': f'Unsupported flags: {", ".join(unknown)}'}), 400

    changed = []
    for k, v in data.items():
        if not isinstance(v, bool):
            return jsonify({'error': f'Flag {k!r} must be a boolean.'}), 400
        PlatformConfig.set(k, 'true' if v else 'false', updated_by=g.user_id)
        changed.append(f'{k}={v}')

    _audit(
        'admin.governance.features_update',
        f'Updated feature flags: {", ".join(changed)}',
        'platform_config', 'features', severity='high',
    )
    db.session.commit()
    flags = {
        k: str(PlatformConfig.get(k, 'true')).lower() == 'true'
        for k in _GOVERNANCE_FEATURE_FLAGS
    }
    return jsonify({'features': flags, 'updated': sorted(data.keys())}), 200


# ══ Audit CSV export ═══════════════════════════════════════════════════════

@admin_governance_bp.route('/governance/audit-logs/export', methods=['GET'])
@require_role('platform_admin')
def audit_csv():
    from sqlalchemy.orm import joinedload

    try:
        days = min(max(int(request.args.get('days', 30) or 30), 1), 365)
    except (TypeError, ValueError):
        days = 30
    try:
        limit = min(max(int(request.args.get('limit', 20000) or 20000), 1), 20000)
    except (TypeError, ValueError):
        limit = 20000
    action = (request.args.get('action') or '').strip()
    severity = (request.args.get('severity') or '').strip().lower()

    since = datetime.utcnow() - timedelta(days=days)
    q = AuditLog.query.options(joinedload(AuditLog.actor)).filter(AuditLog.created_at >= since)
    if request.args.get('institution_id'):
        q = q.filter_by(institution_id=request.args['institution_id'])
    if action:
        q = q.filter_by(action=action)
    if severity in ('low', 'medium', 'high', 'critical'):
        q = q.filter_by(severity=severity)
    q = q.order_by(AuditLog.created_at.desc()).limit(limit)

    def _csv_safe(v):
        if isinstance(v, str) and v and v[0] in ('=', '+', '-', '@', '\t', '\r'):
            return "'" + v
        return v

    def generate():
        buf = io.StringIO()
        w = csv.writer(buf)
        w.writerow(['id', 'created_at', 'actor', 'action', 'severity', 'module',
                    'institution_id', 'target_type', 'target_id', 'detail', 'ip'])
        yield buf.getvalue()
        buf.seek(0)
        buf.truncate(0)
        count = 0
        for l in q.yield_per(500):
            actor_name = l.actor.full_name if l.actor else l.actor_id
            w.writerow([_csv_safe(c) for c in [
                l.id,
                l.created_at.isoformat() if l.created_at else '',
                actor_name,
                l.action, l.severity, l.module or '',
                l.institution_id or 'platform', l.target_type or '', l.target_id or '',
                (l.detail or '').replace('\n', ' '),
                l.ip_address or '',
            ]])
            count += 1
            if count % 500 == 0:
                yield buf.getvalue()
                buf.seek(0)
                buf.truncate(0)
        remaining = buf.getvalue()
        if remaining:
            yield remaining
        _audit('admin.audit.export', f'Audit CSV export: {count} rows ({days}d)',
               'system', 'audit_logs', severity='medium')
        db.session.commit()

    return Response(
        stream_with_context(generate()),
        mimetype='text/csv',
        headers={'Content-Disposition':
                 f'attachment; filename=nexlab_audit_{datetime.utcnow().strftime("%Y%m%d")}.csv'},
    )

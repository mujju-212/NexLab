"""
World-class AI governance, HITL approval queue, budget alerts, policy versioning,
and eval harness API routes.
"""
from datetime import datetime
from flask import Blueprint, g, jsonify, request

from app.ai.approval_service import (
    approve_and_execute_request,
    create_approval_request,
    escalate_approval_request,
    list_approval_requests,
    reject_approval_request,
)
from app.auth.utils import require_auth, require_role
from app.extensions import db, limiter
from app.models.ai_worldclass import AIBudgetAlert, AIEvalRun, AIPolicyVersion

ai_worldclass_bp = Blueprint('ai_worldclass', __name__)

# Legacy approval-workflow action identifiers retained for compatibility with
# existing HITL queue callers and test_ai_worldclass_phase6.py.
_LEGACY_APPROVAL_ACTIONS = frozenset({
    'bulk_enroll_students',
    'reset_grades',
    'archive_batch',
})


def _parse_pagination():
    try:
        page = max(1, int(request.args.get('page', 1)))
    except (TypeError, ValueError):
        page = 1
    try:
        per_page = max(1, min(100, int(request.args.get('per_page', 25))))
    except (TypeError, ValueError):
        per_page = 25
    return page, per_page


# ── HITL Approval Queue ───────────────────────────────────────────────────────

@ai_worldclass_bp.route('/api/ai/approvals', methods=['GET'])
@require_auth
def get_approvals():
    page, per_page = _parse_pagination()
    status = request.args.get('status')
    payload = list_approval_requests(
        actor_role=g.role,
        actor_user_id=g.user_id,
        institution_id=getattr(g, 'institution_id', None),
        status=status,
        page=page,
        per_page=per_page,
    )
    return jsonify(payload), 200


@ai_worldclass_bp.route('/api/ai/approvals', methods=['POST'])
@require_auth
@require_role('instructor', 'institution_admin', 'platform_admin')
@limiter.limit('20 per minute')
def post_approval():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({'error': 'Request body must be a JSON object.'}), 400

    raw_action = data.get('action_name') if 'action_name' in data else data.get('action')
    if not isinstance(raw_action, str):
        return jsonify({'error': 'action_name is required.'}), 400
    action_name = raw_action.strip()
    if not action_name or len(action_name) > 100:
        return jsonify({'error': 'action_name must be a non-empty string (max 100 characters).'}), 400

    from app.ai.role_tools import get_confirm_action_names_for_role, get_tools_for_role
    role_key = 'admin' if g.role == 'platform_admin' else g.role
    allowed_actions = (
        set(get_tools_for_role(role_key).keys())
        | get_confirm_action_names_for_role(role_key)
        | _LEGACY_APPROVAL_ACTIONS
    )
    if action_name not in allowed_actions:
        return jsonify({'error': f'Unregistered or unauthorized action_name "{action_name}" for role "{g.role}".'}), 400

    action_title = (data.get('action_title') or data.get('title') or action_name).strip()
    action_summary = (data.get('action_summary') or data.get('summary') or '').strip()
    action_payload = data.get('action_payload') if data.get('action_payload') is not None else (data.get('payload') if data.get('payload') is not None else data.get('args'))
    if action_payload is None:
        action_payload = {}
    if not isinstance(action_payload, dict):
        return jsonify({'error': 'action_payload must be a JSON object.'}), 400

    risk_level = (data.get('risk_level') or 'high').strip().lower()
    if risk_level not in ('low', 'medium', 'high', 'critical'):
        risk_level = 'high'

    expires_in_hours = data.get('expires_in_hours', 24)
    try:
        expires_in_hours = int(expires_in_hours)
    except (TypeError, ValueError):
        expires_in_hours = 24

    req = create_approval_request(
        requester_user_id=g.user_id,
        requester_role=g.role,
        institution_id=getattr(g, 'institution_id', None),
        action_name=action_name,
        action_title=action_title,
        action_payload=action_payload,
        action_summary=action_summary,
        risk_level=risk_level,
        session_id=data.get('session_id'),
        run_id=data.get('run_id'),
        expires_in_hours=expires_in_hours,
    )
    return jsonify({'approval': req.to_dict()}), 201


@ai_worldclass_bp.route('/api/ai/approvals/<req_id>/approve', methods=['POST'])
@require_auth
def approve_request(req_id):
    data = request.get_json(silent=True) or {}
    if not isinstance(data, dict):
        return jsonify({'error': 'Request body must be a JSON object.'}), 400

    body, status_code = approve_and_execute_request(
        req_id=req_id,
        reviewer_user_id=g.user_id,
        reviewer_role=g.role,
        reviewer_institution_id=getattr(g, 'institution_id', None),
        decision_note=str(data.get('decision_note') or data.get('reason') or data.get('note') or ''),
        expected_digest=data.get('preview_digest'),
    )
    return jsonify(body), status_code


@ai_worldclass_bp.route('/api/ai/approvals/<req_id>/reject', methods=['POST'])
@require_auth
def reject_request(req_id):
    data = request.get_json(silent=True) or {}
    if not isinstance(data, dict):
        return jsonify({'error': 'Request body must be a JSON object.'}), 400

    body, status_code = reject_approval_request(
        req_id=req_id,
        reviewer_user_id=g.user_id,
        reviewer_role=g.role,
        reviewer_institution_id=getattr(g, 'institution_id', None),
        decision_note=str(data.get('decision_note') or data.get('reason') or data.get('note') or ''),
    )
    return jsonify(body), status_code


@ai_worldclass_bp.route('/api/ai/approvals/<req_id>/escalate', methods=['POST'])
@require_auth
def escalate_request(req_id):
    data = request.get_json(silent=True) or {}
    if not isinstance(data, dict):
        return jsonify({'error': 'Request body must be a JSON object.'}), 400

    body, status_code = escalate_approval_request(
        req_id=req_id,
        actor_user_id=g.user_id,
        actor_role=g.role,
        actor_institution_id=getattr(g, 'institution_id', None),
        reason=str(data.get('reason') or data.get('decision_note') or ''),
    )
    return jsonify(body), status_code


# ── Budget Alerts (Platform Admin) ────────────────────────────────────────────

@ai_worldclass_bp.route('/api/ai/harness/admin/budget-alerts', methods=['GET'])
@require_auth
@require_role('platform_admin')
def admin_list_budget_alerts():
    institution_id = request.args.get('institution_id') or None
    unacked_only = str(request.args.get('unacknowledged') or '').lower() in ('1', 'true', 'yes')
    try:
        from app.ai import budget_alerts_service
        if hasattr(budget_alerts_service, 'list_budget_alerts'):
            rows = budget_alerts_service.list_budget_alerts(
                institution_id=institution_id,
                unacknowledged_only=unacked_only,
            )
            return jsonify({'alerts': rows, 'total': len(rows)}), 200
    except ImportError:
        pass

    query = AIBudgetAlert.query
    if institution_id:
        query = query.filter_by(institution_id=institution_id)
    if unacked_only:
        query = query.filter(AIBudgetAlert.acknowledged_at.is_(None))
    rows = query.order_by(AIBudgetAlert.created_at.desc()).limit(100).all()
    return jsonify({'alerts': [r.to_dict() for r in rows], 'total': len(rows)}), 200


@ai_worldclass_bp.route('/api/ai/harness/admin/budget-alerts/<alert_id>/ack', methods=['POST'])
@require_auth
@require_role('platform_admin')
def admin_ack_budget_alert(alert_id):
    try:
        from app.ai import budget_alerts_service
        if hasattr(budget_alerts_service, 'acknowledge_budget_alert'):
            body, status_code = budget_alerts_service.acknowledge_budget_alert(
                alert_id=alert_id,
                actor_user_id=g.user_id,
                actor_role=g.role,
                actor_institution_id=None,
            )
            return jsonify(body), status_code
    except ImportError:
        pass

    alert = AIBudgetAlert.query.filter_by(id=alert_id).first()
    if not alert:
        return jsonify({'error': 'Budget alert not found.'}), 404
    alert.acknowledged_by = g.user_id
    alert.acknowledged_at = datetime.utcnow()
    db.session.commit()
    return jsonify({'alert': alert.to_dict()}), 200


# ── Budget Alerts (Institution Admin) ─────────────────────────────────────────

@ai_worldclass_bp.route('/api/institution/ai/budget-alerts', methods=['GET'])
@require_auth
@require_role('institution_admin')
def institution_list_budget_alerts():
    inst_id = getattr(g, 'institution_id', None)
    if not inst_id:
        return jsonify({'error': 'Institution context required.'}), 403
    unacked_only = str(request.args.get('unacknowledged') or '').lower() in ('1', 'true', 'yes')
    try:
        from app.ai import budget_alerts_service
        if hasattr(budget_alerts_service, 'list_budget_alerts'):
            rows = budget_alerts_service.list_budget_alerts(
                institution_id=inst_id,
                unacknowledged_only=unacked_only,
            )
            return jsonify({'alerts': rows, 'total': len(rows)}), 200
    except ImportError:
        pass

    query = AIBudgetAlert.query.filter_by(institution_id=inst_id)
    if unacked_only:
        query = query.filter(AIBudgetAlert.acknowledged_at.is_(None))
    rows = query.order_by(AIBudgetAlert.created_at.desc()).limit(100).all()
    return jsonify({'alerts': [r.to_dict() for r in rows], 'total': len(rows)}), 200


@ai_worldclass_bp.route('/api/institution/ai/budget-alerts/<alert_id>/ack', methods=['POST'])
@require_auth
@require_role('institution_admin')
def institution_ack_budget_alert(alert_id):
    inst_id = getattr(g, 'institution_id', None)
    if not inst_id:
        return jsonify({'error': 'Institution context required.'}), 403
    try:
        from app.ai import budget_alerts_service
        if hasattr(budget_alerts_service, 'acknowledge_budget_alert'):
            body, status_code = budget_alerts_service.acknowledge_budget_alert(
                alert_id=alert_id,
                actor_user_id=g.user_id,
                actor_role=g.role,
                actor_institution_id=inst_id,
            )
            return jsonify(body), status_code
    except ImportError:
        pass

    alert = AIBudgetAlert.query.filter_by(id=alert_id, institution_id=inst_id).first()
    if not alert:
        return jsonify({'error': 'Budget alert not found.'}), 404
    alert.acknowledged_by = g.user_id
    alert.acknowledged_at = datetime.utcnow()
    db.session.commit()
    return jsonify({'alert': alert.to_dict()}), 200


# ── Policy Versions (Platform Admin) ──────────────────────────────────────────

@ai_worldclass_bp.route('/api/ai/harness/admin/policy-versions', methods=['GET'])
@require_auth
@require_role('platform_admin')
def admin_list_policy_versions():
    institution_id = request.args.get('institution_id') or None
    try:
        from app.ai import policy_version_service
        if hasattr(policy_version_service, 'list_policy_versions'):
            rows = policy_version_service.list_policy_versions(institution_id=institution_id)
            return jsonify({'versions': rows, 'total': len(rows)}), 200
    except ImportError:
        pass

    query = AIPolicyVersion.query
    if institution_id:
        query = query.filter_by(institution_id=institution_id)
    rows = query.order_by(AIPolicyVersion.version_number.desc(), AIPolicyVersion.created_at.desc()).limit(100).all()
    return jsonify({'versions': [r.to_dict() for r in rows], 'total': len(rows)}), 200


@ai_worldclass_bp.route('/api/ai/harness/admin/policy-versions/<version_id>/rollback', methods=['POST'])
@require_auth
@require_role('platform_admin')
def admin_rollback_policy_version(version_id):
    data = request.get_json(silent=True) or {}
    if not isinstance(data, dict):
        return jsonify({'error': 'Request body must be a JSON object.'}), 400
    try:
        from app.ai import policy_version_service
        if hasattr(policy_version_service, 'rollback_policy_version'):
            body, status_code = policy_version_service.rollback_policy_version(
                version_id=version_id,
                actor_user_id=g.user_id,
            )
            return jsonify(body), status_code
    except ImportError:
        return jsonify({'error': 'Policy version service is not available yet.'}), 503

    return jsonify({'error': 'Rollback handler not implemented in policy_version_service.'}), 501


# ── Eval Harness (Platform Admin) ─────────────────────────────────────────────

@ai_worldclass_bp.route('/api/ai/harness/admin/evals', methods=['GET'])
@require_auth
@require_role('platform_admin')
def admin_list_evals():
    suite_name = request.args.get('suite_name') or None
    try:
        from app.ai import eval_harness
        if hasattr(eval_harness, 'list_eval_runs'):
            result = eval_harness.list_eval_runs(suite_name=suite_name)
            return jsonify(result), 200
    except ImportError:
        pass

    query = AIEvalRun.query
    if suite_name:
        query = query.filter_by(suite_name=suite_name)
    rows = query.order_by(AIEvalRun.created_at.desc()).limit(50).all()
    items = [r.to_dict() for r in rows]
    return jsonify({'runs': items, 'eval_runs': items, 'total': len(items)}), 200


@ai_worldclass_bp.route('/api/ai/harness/admin/evals/run', methods=['POST'])
@require_auth
@require_role('platform_admin')
def admin_run_eval():
    data = request.get_json(silent=True) or {}
    if not isinstance(data, dict):
        return jsonify({'error': 'Request body must be a JSON object.'}), 400
    suite_name = str(data.get('suite_name') or 'golden_v1').strip()[:80]
    try:
        from app.ai import eval_harness
        if hasattr(eval_harness, 'run_golden_eval_suite'):
            body = eval_harness.run_golden_eval_suite(
                triggered_by_user_id=g.user_id,
                persist=True,
            )
            return jsonify({'eval_run': body, 'run': body}), 200
    except ImportError:
        return jsonify({'error': 'Eval harness service is not available yet.'}), 503

    return jsonify({'error': 'run_eval_suite not implemented in eval_harness.'}), 501

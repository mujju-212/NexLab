"""
Round 3 AI security & governance remediation regression tests (Track 3):
  - H1: DNS-rebinding (TOCTOU) pinned httpcore SyncBackend in providers/base.py
  - M1: AI kill-switch & disabled_tools enforcement on execute_chat_action / resume_harness_run
  - M2: Stale-permission validation in approve_and_execute_request & execute_ai_async_job
  - L1: Role-scoped CONFIRM_ACTION_NAMES in post_approval
  - L2: Tenant scoping in submit_harness_message_feedback
  - L3: _gemini_embed_http uses shared SSRF-pinned get_http_client()
  - L4: Mandatory expected_digest on approval execution & safe upload path validation
"""
from __future__ import annotations

import json
import socket
import uuid
from unittest.mock import MagicMock, patch

import httpcore
import pytest


# ── H1: DNS-Rebinding TOCTOU Pinning ─────────────────────────────────────────

def test_ssrf_pinned_backend_blocks_private_and_metadata_ips(monkeypatch):
    from app.ai.providers.base import _SSRFPinnedSyncBackend, get_http_client

    backend = _SSRFPinnedSyncBackend()

    # 1. Re-resolving to cloud metadata IP must fail closed even when ALLOW_LOCAL_AI_ENDPOINTS=true
    monkeypatch.setenv('ALLOW_LOCAL_AI_ENDPOINTS', 'true')
    with patch('app.ai.providers.base.socket.getaddrinfo') as mock_gai:
        mock_gai.return_value = [
            (socket.AF_INET, socket.SOCK_STREAM, 6, '', ('169.254.169.254', 443)),
        ]
        with pytest.raises(httpcore.ConnectError, match='link-local'):
            backend.connect_tcp('rebind.example.com', 443)

    # 2. Re-resolving to private IP must fail closed when ALLOW_LOCAL_AI_ENDPOINTS is unset
    monkeypatch.delenv('ALLOW_LOCAL_AI_ENDPOINTS', raising=False)
    with patch('app.ai.providers.base.socket.getaddrinfo') as mock_gai:
        mock_gai.return_value = [
            (socket.AF_INET, socket.SOCK_STREAM, 6, '', ('10.0.0.5', 443)),
        ]
        with pytest.raises(httpcore.ConnectError, match='non-public'):
            backend.connect_tcp('rebind.example.com', 443)

    # 3. Valid public IP must connect directly to the validated IP (not the hostname)
    with patch('app.ai.providers.base.socket.getaddrinfo') as mock_gai, \
         patch('httpcore.backends.sync.SyncBackend.connect_tcp') as mock_super_connect:
        mock_gai.return_value = [
            (socket.AF_INET, socket.SOCK_STREAM, 6, '', ('93.184.216.34', 443)),
        ]
        fake_stream = MagicMock()
        mock_super_connect.return_value = fake_stream
        result = backend.connect_tcp('example.com', 443, timeout=5.0)
        assert result is fake_stream
        assert mock_gai.call_count == 1
        assert mock_super_connect.call_args.args[0] == '93.184.216.34'
        assert mock_super_connect.call_args.args[1] == 443

    # 4. Shared client uses pinned backend and disables redirects
    client = get_http_client()
    assert client.follow_redirects is False
    assert isinstance(client._transport._pool._network_backend, _SSRFPinnedSyncBackend)


# ── M1: AI Kill-Switch & disabled_tools on Confirmed Action Execution ────────

def test_execute_chat_action_and_resume_respect_kill_switch_and_disabled_tools(app, client, db_session):
    from app.ai.routes import _compute_action_preview_digest
    from app.models.admin_copilot import AdminChatMessage, AdminChatSession
    from app.models.ai_provider import HarnessRun
    from app.models.ai_usage import AIPolicy
    from app.models.institution import Institution, PlatformConfig
    from app.models.user import User

    suffix = uuid.uuid4().hex[:8]
    inst = Institution(name=f'KS Inst {suffix}', code=f'ks-{suffix}', is_active=True)
    db_session.add(inst)
    db_session.flush()

    admin = User(
        email=f'admin-{suffix}@example.com',
        password_hash='x',
        full_name='KS Admin',
        role='institution_admin',
        institution_id=inst.id,
        is_active=True,
    )
    db_session.add(admin)
    db_session.flush()

    sess = AdminChatSession(user_id=admin.id, institution_id=inst.id, title='KS Test')
    db_session.add(sess)
    db_session.flush()

    args = {'batch_id': 'b-1'}
    digest = _compute_action_preview_digest('institution_rollback_bulk_import', args)
    payload = {
        'action': 'institution_rollback_bulk_import',
        'args': args,
        'preview_digest': digest,
        'requires_confirmation': True,
    }
    msg = AdminChatMessage(session_id=sess.id, role='assistant', content='pending', pending_action=payload)
    run = HarnessRun(
        user_id=admin.id,
        institution_id=inst.id,
        session_id=sess.id,
        prompt='rollback',
        status='awaiting_confirmation',
        pending_action=payload,
    )
    db_session.add_all([msg, run])
    db_session.commit()

    def _headers():
        from flask_jwt_extended import create_access_token
        with app.app_context():
            tok = create_access_token(identity=admin.id, additional_claims={'role': admin.role, 'institution_id': inst.id})
        return {'Authorization': f'Bearer {tok}'}

    # Global kill switch ON -> 503 and pending_action preserved
    PlatformConfig.set('ai_enabled', 'false')
    db_session.commit()
    try:
        r1 = client.post(
            '/api/ai/chat/actions/execute',
            json={'message_id': msg.id, 'preview_digest': digest},
            headers=_headers(),
        )
        assert r1.status_code == 503
        assert r1.get_json().get('code') == 'AI_KILL_SWITCH_GLOBAL'

        r2 = client.post(
            f'/api/ai/harness/runs/{run.id}/resume',
            json={'preview_digest': digest},
            headers=_headers(),
        )
        assert r2.status_code == 503
        assert r2.get_json().get('code') == 'AI_KILL_SWITCH_GLOBAL'

        db_session.refresh(msg)
        db_session.refresh(run)
        assert msg.pending_action is not None
        assert run.status == 'awaiting_confirmation'
    finally:
        PlatformConfig.set('ai_enabled', 'true')
        db_session.commit()

    # Tenant kill switch ON -> 503
    PlatformConfig.set('ai_tenant_kill_switches', json.dumps({str(inst.id): {'disabled': True, 'reason': 'Paused'}}))
    db_session.commit()
    try:
        r3 = client.post(
            '/api/ai/chat/actions/execute',
            json={'message_id': msg.id, 'preview_digest': digest},
            headers=_headers(),
        )
        assert r3.status_code == 503
        assert r3.get_json().get('code') == 'AI_KILL_SWITCH_TENANT'
    finally:
        PlatformConfig.set('ai_tenant_kill_switches', '{}')
        db_session.commit()

    # disabled_tools_map blocks specific action -> 403
    policy = AIPolicy.get_or_create(inst.id, updated_by=admin.id)
    policy.disabled_tools_json = json.dumps({'institution_admin': ['institution_rollback_bulk_import']})
    db_session.commit()

    r4 = client.post(
        '/api/ai/chat/actions/execute',
        json={'message_id': msg.id, 'preview_digest': digest},
        headers=_headers(),
    )
    assert r4.status_code == 403
    assert r4.get_json().get('code') == 'TOOL_DISABLED'

    r5 = client.post(
        f'/api/ai/harness/runs/{run.id}/resume',
        json={'preview_digest': digest},
        headers=_headers(),
    )
    assert r5.status_code == 403
    assert r5.get_json().get('code') == 'TOOL_DISABLED'


# ── M2 & L4: Stale Permissions & Mandatory Digest on Approval / Async Job ────

def test_approval_requires_digest_and_aborts_on_stale_requester(app, db_session):
    from app.ai.approval_service import approve_and_execute_request, create_approval_request
    from app.models.institution import Institution
    from app.models.user import User

    suffix = uuid.uuid4().hex[:8]
    inst = Institution(name=f'HITL Inst {suffix}', code=f'hitl-{suffix}', is_active=True)
    db_session.add(inst)
    db_session.flush()

    requester = User(
        email=f'req-{suffix}@example.com',
        password_hash='x',
        full_name='Req User',
        role='instructor',
        institution_id=inst.id,
        is_active=True,
    )
    reviewer = User(
        email=f'rev-{suffix}@example.com',
        password_hash='x',
        full_name='Rev Admin',
        role='institution_admin',
        institution_id=inst.id,
        is_active=True,
    )
    db_session.add_all([requester, reviewer])
    db_session.commit()

    req = create_approval_request(
        requester_user_id=requester.id,
        requester_role='instructor',
        institution_id=inst.id,
        action_name='reschedule_or_cancel_session',
        action_title='Reschedule Session',
        action_payload={'session_id': 's-1'},
    )

    # L4: missing expected_digest must return 409
    body_missing, code_missing = approve_and_execute_request(
        req_id=req.id,
        reviewer_user_id=reviewer.id,
        reviewer_role='institution_admin',
        reviewer_institution_id=inst.id,
        expected_digest=None,
    )
    assert code_missing == 409
    assert body_missing.get('code') == 'PREVIEW_DIGEST_MISMATCH'

    # M2: demote requester role before approval executes -> 403 stale permission & status=rejected
    requester.role = 'student'
    db_session.commit()

    body_stale, code_stale = approve_and_execute_request(
        req_id=req.id,
        reviewer_user_id=reviewer.id,
        reviewer_role='institution_admin',
        reviewer_institution_id=inst.id,
        expected_digest=req.preview_digest,
    )
    assert code_stale == 403
    assert body_stale.get('code') == 'REQUESTER_PERMISSION_STALE'
    db_session.refresh(req)
    assert req.status == 'rejected'


def test_async_job_aborts_on_inactive_requester(app, db_session):
    from app.ai.async_jobs import execute_ai_async_job
    from app.models.admin_copilot import AIAsyncJob
    from app.models.institution import Institution
    from app.models.user import User

    suffix = uuid.uuid4().hex[:8]
    inst = Institution(name=f'Job Inst {suffix}', code=f'job-{suffix}', is_active=True)
    db_session.add(inst)
    db_session.flush()

    user = User(
        email=f'jobu-{suffix}@example.com',
        password_hash='x',
        full_name='Job User',
        role='instructor',
        institution_id=inst.id,
        is_active=False,  # Deactivated after enqueue
    )
    db_session.add(user)
    db_session.flush()

    job = AIAsyncJob(
        institution_id=inst.id,
        user_id=user.id,
        role='instructor',
        job_type='bulk_autograde',
        title='Bulk Autograde Test',
        status='queued',
        input_payload={},
    )
    db_session.add(job)
    db_session.commit()

    ok = execute_ai_async_job(app, job.id)
    assert ok is False
    db_session.refresh(job)
    assert job.status == 'failed'
    assert 'inactive' in (job.error_message or '').lower()


# ── L1: Role-Scoped CONFIRM_ACTION_NAMES ─────────────────────────────────────

def test_instructor_cannot_enqueue_admin_only_confirm_action(app, client, db_session):
    from app.ai.role_tools import get_confirm_action_names_for_role
    from flask_jwt_extended import create_access_token
    from app.models.institution import Institution
    from app.models.user import User

    assert 'propose_force_logout_users' not in get_confirm_action_names_for_role('instructor')
    assert 'propose_force_logout_users' in get_confirm_action_names_for_role('institution_admin')

    suffix = uuid.uuid4().hex[:8]
    inst = Institution(name=f'L1 Inst {suffix}', code=f'l1-{suffix}', is_active=True)
    db_session.add(inst)
    db_session.flush()

    instructor = User(
        email=f'inst-{suffix}@example.com',
        password_hash='x',
        full_name='Instructor',
        role='instructor',
        institution_id=inst.id,
        is_active=True,
    )
    db_session.add(instructor)
    db_session.commit()

    with app.app_context():
        token = create_access_token(identity=instructor.id, additional_claims={'role': instructor.role, 'institution_id': inst.id})
    resp = client.post(
        '/api/ai/approvals',
        json={'action_name': 'propose_force_logout_users', 'action_payload': {}},
        headers={'Authorization': f'Bearer {token}'},
    )
    assert resp.status_code == 400


# ── L2: Tenant Scoping on Message Feedback ───────────────────────────────────

def test_message_feedback_is_institution_scoped(app, client, db_session):
    from flask_jwt_extended import create_access_token
    from app.models.admin_copilot import AdminChatMessage, AdminChatSession
    from app.models.institution import Institution
    from app.models.user import User

    suffix = uuid.uuid4().hex[:8]
    inst_a = Institution(name=f'InstA {suffix}', code=f'ia-{suffix}', is_active=True)
    inst_b = Institution(name=f'InstB {suffix}', code=f'ib-{suffix}', is_active=True)
    db_session.add_all([inst_a, inst_b])
    db_session.flush()

    user = User(
        email=f'fb-{suffix}@example.com',
        password_hash='x',
        full_name='FB User',
        role='instructor',
        institution_id=inst_a.id,
        is_active=True,
    )
    db_session.add(user)
    db_session.flush()

    sess_b = AdminChatSession(user_id=user.id, institution_id=inst_b.id, title='Other Tenant')
    db_session.add(sess_b)
    db_session.flush()

    msg_b = AdminChatMessage(session_id=sess_b.id, role='assistant', content='hello')
    db_session.add(msg_b)
    db_session.commit()

    with app.app_context():
        token_a = create_access_token(identity=user.id, additional_claims={'role': user.role, 'institution_id': inst_a.id})
    resp = client.post(
        f'/api/ai/harness/messages/{msg_b.id}/feedback',
        json={'rating': 'up'},
        headers={'Authorization': f'Bearer {token_a}'},
    )
    assert resp.status_code == 404


# ── L3: _gemini_embed_http Uses Shared Pinned HTTP Client ────────────────────

def test_gemini_embed_http_uses_get_http_client():
    from app.ai import rag_embeddings

    fake_resp = MagicMock()
    fake_resp.status_code = 200
    fake_resp.json.return_value = {'embedding': {'values': [0.5, 0.5]}}

    fake_client = MagicMock()
    fake_client.post.return_value = fake_resp

    with patch('app.ai.providers.base.get_http_client', return_value=fake_client) as mock_get_client:
        vec = rag_embeddings._gemini_embed_http('test-key', 'hello', 4, model='text-embedding-004')
        assert mock_get_client.call_count == 1
        assert fake_client.post.call_count == 1
        assert vec == [0.5, 0.5, 0.0, 0.0]


# ── L4: Upload Path Containment in institution_inspect_and_repair_spreadsheet ─

def test_inspect_spreadsheet_blocks_path_outside_upload_root(app, db_session):
    from app.ai.institution_admin_tools import institution_inspect_and_repair_spreadsheet
    from app.models.admin_copilot import InstitutionDocument
    from app.models.institution import Institution
    from app.models.user import User

    suffix = uuid.uuid4().hex[:8]
    inst = Institution(name=f'Path Inst {suffix}', code=f'path-{suffix}', is_active=True)
    db_session.add(inst)
    db_session.flush()

    admin = User(
        email=f'pa-{suffix}@example.com',
        password_hash='x',
        full_name='Path Admin',
        role='institution_admin',
        institution_id=inst.id,
        is_active=True,
    )
    db_session.add(admin)
    db_session.flush()

    doc = InstitutionDocument(
        institution_id=inst.id,
        uploaded_by=admin.id,
        doc_type='csv',
        filename='evil.csv',
        file_path='/etc/passwd',
        file_size=10,
        status='indexed',
    )
    db_session.add(doc)
    db_session.commit()

    res = institution_inspect_and_repair_spreadsheet(
        attachment_id=doc.id,
        institution_id=inst.id,
        user_id=admin.id,
    )
    assert res['success'] is False
    assert 'outside the allowed upload directory' in res['error']

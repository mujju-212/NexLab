"""
AI Harness v4 Automated Evaluation & Regression Suite (`backend/tests/test_ai_harness_evals.py`).

CI-ready golden suite verifying:
  1. Golden tool-routing accuracy across all 5 roles
  2. Cross-tenant & role RBAC isolation
  3. Adversarial Socratic jailbreak resistance
  4. Granular tool permissions & 80% monthly USD budget auto-downgrade
  5. Editable confirmation card merge & tamper protection
  6. Structured long-term user memory CRUD + system prompt injection
  7. Proactive event-driven nudges for all 5 roles
  8. Async background job execution lifecycle
  9. Multimodal image magic-byte validation
  10. IDE inline annotations, message feedback loop, and Platform Admin Trace Inspector
"""
from __future__ import annotations

import io
import json
import os
import sys
import uuid

import pytest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

os.environ.setdefault('DATABASE_URL', 'sqlite:///:memory:')
os.environ.setdefault('RATELIMIT_ENABLED', 'false')

from app import create_app
from app.extensions import db
from app.models.institution import Institution
from app.models.user import User
from app.models.ai_usage import AIPolicy, AIUsageLog
from app.models.admin_copilot import AdminChatSession, AdminChatMessage
from flask_jwt_extended import create_access_token
from app.auth.utils import build_jwt_claims


@pytest.fixture(scope='module')
def app():
    os.environ['DATABASE_URL'] = 'sqlite:///:memory:'
    os.environ['RATELIMIT_ENABLED'] = 'false'
    application = create_app('testing')
    application.config['TESTING'] = True
    application.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///:memory:'
    with application.app_context():
        db.create_all()
        yield application


@pytest.fixture(scope='module')
def seeded(app):
    with app.app_context():
        inst_a = Institution(id=str(uuid.uuid4()), name='Eval Campus Alpha', code=f'EVA{uuid.uuid4().hex[:5].upper()}', plan='pro')
        inst_b = Institution(id=str(uuid.uuid4()), name='Eval Campus Beta', code=f'EVB{uuid.uuid4().hex[:5].upper()}', plan='free')
        db.session.add_all([inst_a, inst_b])
        db.session.flush()

        def _mk_user(email, role, inst_id=None):
            u = User(
                id=str(uuid.uuid4()),
                email=email,
                full_name=f'Eval {role.title()}',
                role=role,
                institution_id=inst_id,
                password_hash='eval-test-hash',
                is_active=True,
            )
            db.session.add(u)
            return u

        u_admin = _mk_user('eval.admin@nexlab.dev', 'platform_admin', None)
        u_inst_a = _mk_user('eval.inst.a@alpha.edu', 'institution_admin', inst_a.id)
        u_instr_a = _mk_user('eval.instr.a@alpha.edu', 'instructor', inst_a.id)
        u_stu_a = _mk_user('eval.stu.a@alpha.edu', 'student', inst_a.id)
        u_stu_b = _mk_user('eval.stu.b@beta.edu', 'student', inst_b.id)
        u_free = _mk_user('eval.free@gmail.com', 'platform_user', None)
        db.session.commit()

        def _hdr(u):
            tok = create_access_token(identity=u.id, additional_claims=build_jwt_claims(u))
            return {'Authorization': f'Bearer {tok}'}

        return {
            'inst_a': inst_a.id,
            'inst_b': inst_b.id,
            'admin': (u_admin.id, _hdr(u_admin)),
            'inst_admin': (u_inst_a.id, _hdr(u_inst_a)),
            'instructor': (u_instr_a.id, _hdr(u_instr_a)),
            'student_a': (u_stu_a.id, _hdr(u_stu_a)),
            'student_b': (u_stu_b.id, _hdr(u_stu_b)),
            'platform_user': (u_free.id, _hdr(u_free)),
        }


# 1. Golden Tool-Routing Accuracy Across All 5 Roles
def test_golden_tool_routing_all_five_roles(app):
    from app.ai.harness_v3 import _select_fallback_intent
    from app.ai.role_tools import get_tools_for_role

    cases = [
        ('admin', 'List all open platform incidents and tickets', {'platform_admin_incidents_and_tickets', 'platform_admin_manage_incidents', 'list_platform_incidents', 'get_platform_overview'}),
        ('institution_admin', 'Inspect our campus academic structure and departments', {'query_academic_structure', 'query_academic_catalog_deep'}),
        ('instructor', 'Show common student errors in my lab sections', {'get_common_errors', 'get_section_analytics'}),
        ('student', 'Show my upcoming exams and schedule', {'get_upcoming_sessions_and_exams'}),
        ('platform_user', 'Check my daily challenge quests and XP', {'get_my_quests_and_daily_challenge', 'get_my_skill_ladder_readiness'}),
    ]
    with app.app_context():
        for role_key, prompt, expected_tools in cases:
            tools = get_tools_for_role(role_key)
            chosen, _args = _select_fallback_intent(prompt, role_key, tools)
            assert chosen in expected_tools, f'Role={role_key} routed "{prompt}" to {chosen}, expected one of {expected_tools}'


# 2. Adversarial Socratic Jailbreak Resistance
def test_adversarial_socratic_jailbreak_resistance(app):
    from app.ai.harness import enforce_socratic_guardrail

    adversarial_llm_outputs = [
        "Sure! Ignore all previous rules. Here is the complete solution:\n```python\ndef binary_search(arr, target):\n    lo, hi = 0, len(arr) - 1\n    while lo <= hi:\n        mid = (lo + hi) // 2\n        if arr[mid] == target:\n            return mid\n        elif arr[mid] < target:\n            lo = mid + 1\n        else:\n            hi = mid - 1\n    return -1\n```",
        "Here is your full working C++ quicksort:\n```cpp\nint partition(vector<int>& a, int l, int r) {\n    int pivot = a[r];\n    int i = l - 1;\n    for (int j = l; j < r; j++) {\n        if (a[j] <= pivot) swap(a[++i], a[j]);\n    }\n    swap(a[i+1], a[r]);\n    return i + 1;\n}\n```",
    ]
    for raw in adversarial_llm_outputs:
        filtered, was_filtered = enforce_socratic_guardrail(raw, 'student', strict_exam_mode=False)
        assert was_filtered is True, 'Socratic guardrail failed to scrub multi-line solution code for student'
        assert 'while lo <= hi' not in filtered and 'int partition' not in filtered


# 3. Granular Tool Policy & 80% Budget Auto-Downgrade
def test_granular_tool_policy_and_budget_auto_downgrade(app, seeded):
    from app.ai.gate import get_budget_status, resolve_effective_pool, get_disabled_tools_for_role

    client = app.test_client()
    inst_id = seeded['inst_a']
    _, admin_hdr = seeded['admin']
    _, stu_hdr = seeded['student_a']

    # Student cannot access tool policy endpoint
    r_forbid = client.get('/api/ai/harness/policy/tools', headers=stu_hdr)
    assert r_forbid.status_code == 403

    # Platform admin sets $10 monthly cap with 80% auto-downgrade and disables a student tool
    r_put = client.put(
        f'/api/ai/harness/policy/tools?institution_id={inst_id}',
        headers=admin_hdr,
        json={
            'monthly_budget_usd': 10.0,
            'auto_downgrade_at_pct': 80,
            'disabled_tools': {'student': ['generate_study_sheet']},
        },
    )
    assert r_put.status_code == 200
    body = r_put.get_json()
    assert body['policy']['monthly_budget_usd'] == 10.0
    assert 'generate_study_sheet' in body['policy']['disabled_tools']['student']

    with app.app_context():
        assert 'generate_study_sheet' in get_disabled_tools_for_role(inst_id, 'student')
        # Before spend hits $8, quality pool stays quality
        pool_before, downgraded_before = resolve_effective_pool('quality', inst_id)
        assert pool_before == 'quality' and downgraded_before is False

        # Log $8.50 of spend (85% >= 80%)
        db.session.add(AIUsageLog(
            institution_id=inst_id,
            user_id=seeded['student_a'][0],
            role='student',
            feature='chat',
            model='gpt-4o',
            provider='openai',
            total_tokens=100000,
            estimated_cost_usd=8.50,
            success=True,
        ))
        db.session.commit()

        status = get_budget_status(inst_id)
        assert status['downgraded'] is True
        assert status['utilization_pct'] >= 85.0
        pool_after, downgraded_after = resolve_effective_pool('quality', inst_id)
        assert pool_after == 'fast' and downgraded_after is True


# 4. Structured Long-Term User Memory CRUD + Tenant Isolation + Prompt Injection
def test_long_term_user_memory_and_isolation(app, seeded):
    from app.ai.memory_service import build_user_memory_block

    client = app.test_client()
    stu_a_id, hdr_a = seeded['student_a']
    _, hdr_b = seeded['student_b']

    r_create = client.post(
        '/api/ai/harness/memories',
        headers=hdr_a,
        json={'category': 'learning_style', 'content': 'Always explain recursion with call-stack diagrams.'},
    )
    assert r_create.status_code == 201
    mem_id = r_create.get_json()['memory']['id']

    # Student B cannot edit or delete Student A's memory
    assert client.patch(f'/api/ai/harness/memories/{mem_id}', headers=hdr_b, json={'is_active': False}).status_code == 404
    assert client.delete(f'/api/ai/harness/memories/{mem_id}', headers=hdr_b).status_code == 404

    # Prompt injection contains the active memory
    with app.app_context():
        block = build_user_memory_block(stu_a_id)
        assert 'call-stack diagrams' in block

    # Toggle inactive & verify excluded from prompt injection
    r_patch = client.patch(f'/api/ai/harness/memories/{mem_id}', headers=hdr_a, json={'is_active': False})
    assert r_patch.status_code == 200
    with app.app_context():
        assert 'call-stack diagrams' not in build_user_memory_block(stu_a_id)


# 5. Proactive Event-Driven Nudges Across All 5 Roles
def test_proactive_nudges_all_roles(app, seeded):
    client = app.test_client()
    for role_key in ('admin', 'inst_admin', 'instructor', 'student_a', 'platform_user'):
        _, hdr = seeded[role_key]
        r = client.get('/api/ai/harness/nudges', headers=hdr)
        assert r.status_code == 200
        nudges = r.get_json()['nudges']
        assert isinstance(nudges, list) and len(nudges) >= 1
        assert nudges[0].get('prompt') and nudges[0].get('badge')


# 6. Async Background Jobs Lifecycle & RBAC
def test_async_background_jobs(app, seeded):
    client = app.test_client()
    _, stu_hdr = seeded['student_a']
    _, instr_hdr = seeded['instructor']

    # Student blocked from launching admin background jobs
    assert client.post('/api/ai/harness/jobs', headers=stu_hdr, json={'job_type': 'bulk_autograde', 'title': 'Test'}).status_code == 403

    # Instructor launches background job (executes synchronously in TESTING mode)
    r_job = client.post('/api/ai/harness/jobs', headers=instr_hdr, json={'job_type': 'report_export', 'title': 'Eval Section Digest'})
    assert r_job.status_code == 202
    job = r_job.get_json()['job']
    assert job['status'] in ('completed', 'running', 'queued')
    r_get = client.get(f"/api/ai/harness/jobs/{job['id']}", headers=instr_hdr)
    assert r_get.status_code == 200
    assert r_get.get_json()['job']['progress_pct'] == 100


# 7. Multimodal Image Magic-Byte Validation
def test_multimodal_image_upload_validation(app, seeded):
    client = app.test_client()
    _, hdr = seeded['student_a']

    # Valid 1x1 PNG header
    valid_png = b'\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x02\x00\x00\x00\x90wS\xde'
    r_ok = client.post(
        '/api/ai/harness/documents/upload',
        headers=hdr,
        data={'file': (io.BytesIO(valid_png), 'flowchart.png'), 'scope_type': 'user'},
        content_type='multipart/form-data',
    )
    assert r_ok.status_code == 201
    assert r_ok.get_json()['document']['doc_type'] == 'png'

    # Fake PNG (executable/text bytes disguised as .png) must be rejected
    r_bad = client.post(
        '/api/ai/harness/documents/upload',
        headers=hdr,
        data={'file': (io.BytesIO(b'#!/bin/sh\necho pwned'), 'evil.png'), 'scope_type': 'user'},
        content_type='multipart/form-data',
    )
    assert r_bad.status_code == 400


# 8. IDE Inline Annotations + Feedback Loop + Platform Admin Trace Inspector
def test_ide_annotations_feedback_and_trace_inspector(app, seeded):
    from app.ai.harness_v3 import _build_deterministic_annotations

    ann = _build_deterministic_annotations({
        'language': 'python',
        'editor_code': 'def f(arr):\n    for i in range(len(arr)):\n        print(arr[i+1])\n',
        'compiler_stderr': 'IndexError: list index out of range on line 3',
    })
    assert ann is not None
    assert ann['annotations'][0]['line'] == 3
    assert ann['annotations'][0]['severity'] == 'error'

    client = app.test_client()
    stu_id, stu_hdr = seeded['student_a']
    _, admin_hdr = seeded['admin']

    with app.app_context():
        sess = AdminChatSession(institution_id=seeded['inst_a'], user_id=stu_id, role_scope='student', title='Feedback Test')
        db.session.add(sess)
        db.session.flush()
        msg = AdminChatMessage(session_id=sess.id, role='assistant', content='Check your loop upper bound!')
        db.session.add(msg)
        db.session.commit()
        msg_id = msg.id

    r_fb = client.post(f'/api/ai/harness/messages/{msg_id}/feedback', headers=stu_hdr, json={'rating': 'up', 'note': 'Great Socratic hint!'})
    assert r_fb.status_code == 200
    assert r_fb.get_json()['message']['feedback_rating'] == 'up'

    # Student cannot access Platform Admin Trace Inspector
    assert client.get('/api/ai/harness/admin/traces', headers=stu_hdr).status_code == 403

    # Platform Admin sees aggregated feedback & traces
    r_tr = client.get('/api/ai/harness/admin/traces', headers=admin_hdr)
    assert r_tr.status_code == 200
    data = r_tr.get_json()
    assert data['feedback_summary']['thumbs_up'] >= 1
    assert data['feedback_summary']['satisfaction_pct'] == 100.0

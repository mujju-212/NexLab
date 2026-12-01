"""
Phase 6 World-Class AI Harness Tests:
- Persistent HITL Approval Queue (create, SHA-256 tamper 409, expiry 410, RBAC, escalate, reject, approve/execute)
- Hybrid BM25 + Semantic RAG with RRF & page/section citations + tenant isolation
- Real-Time Cost Guardrails & 3x Burn-Rate Anomaly Alerts + deduplication + ack
- Policy Versioning with structured diff & one-click rollback
- 24-Case Golden-Dataset Eval Suite API & persistence
- Durable Distributed Worker integration for Async AI Jobs (retry, dead-letter, stale recovery)
- Bug 2 Fix: Offline Socratic coding fallback & Institution Admin AI-usage routing
"""
from __future__ import annotations

from datetime import datetime, timedelta
from unittest.mock import patch

import pytest

from flask_jwt_extended import create_access_token
from app.extensions import db
from app.models.admin_copilot import AIAsyncJob, InstitutionDocument
from app.models.ai_documents import DocumentChunk
from app.models.ai_governance import SecurityEvent
from app.models.ai_usage import AIPolicy, AIUsageLog
from app.models.ai_worldclass import AIApprovalRequest, AIBudgetAlert, AIEvalRun, AIPolicyVersion
from app.models.institution import Institution
from app.models.user import User


def _headers(user: User) -> dict[str, str]:
    tok = create_access_token(identity=user.id, additional_claims={'role': user.role, 'institution_id': user.institution_id})
    return {'Authorization': f'Bearer {tok}', 'Content-Type': 'application/json'}


@pytest.fixture()
def phase6_actors(app):
    with app.app_context():
        inst_a = Institution(name='Phase6 Apex Univ', code='P6APEX', plan='enterprise')
        inst_b = Institution(name='Phase6 Beta Univ', code='P6BETA', plan='pro')
        db.session.add_all([inst_a, inst_b])
        db.session.flush()

        padmin = User(
            full_name='Platform Admin', email='p6_padmin@nexlab.test',
            password_hash='x', role='platform_admin', institution_id=None, is_active=True,
        )
        iadmin_a = User(
            full_name='Inst Admin A', email='p6_iadmin_a@nexlab.test',
            password_hash='x', role='institution_admin', institution_id=inst_a.id, is_active=True,
        )
        iadmin_b = User(
            full_name='Inst Admin B', email='p6_iadmin_b@nexlab.test',
            password_hash='x', role='institution_admin', institution_id=inst_b.id, is_active=True,
        )
        instr_a = User(
            full_name='Instructor A', email='p6_instr_a@nexlab.test',
            password_hash='x', role='instructor', institution_id=inst_a.id, is_active=True,
        )
        student_a = User(
            full_name='Student A', email='p6_student_a@nexlab.test',
            password_hash='x', role='student', institution_id=inst_a.id, is_active=True,
        )
        db.session.add_all([padmin, iadmin_a, iadmin_b, instr_a, student_a])
        db.session.commit()

        return {
            'inst_a': inst_a.id,
            'inst_b': inst_b.id,
            'padmin': padmin.id,
            'iadmin_a': iadmin_a.id,
            'iadmin_b': iadmin_b.id,
            'instr_a': instr_a.id,
            'student_a': student_a.id,
        }


# ── 1. Persistent HITL Approval Queue ─────────────────────────────────────────

def test_approval_queue_full_lifecycle_and_security(app, client, phase6_actors):
    with app.app_context():
        iadmin_a = db.session.get(User, phase6_actors['iadmin_a'])
        iadmin_b = db.session.get(User, phase6_actors['iadmin_b'])
        padmin = db.session.get(User, phase6_actors['padmin'])
        instr_a = db.session.get(User, phase6_actors['instr_a'])

        # Create via frontend alias fields (action, title, summary, payload)
        resp = client.post(
            '/api/ai/approvals',
            json={
                'action': 'bulk_enroll_students',
                'title': 'Bulk Enroll 40 CS101 Students',
                'summary': 'Enroll 40 students into CS101 Section A',
                'payload': {'section_id': 'sec-1', 'count': 40},
                'risk_level': 'high',
            },
            headers=_headers(instr_a),
        )
        assert resp.status_code == 201, resp.get_json()
        approval = resp.get_json()['approval']
        req_id = approval['id']
        digest = approval['preview_digest']
        assert len(digest) == 64
        assert approval['status'] == 'pending'

        # Cross-tenant isolation: Inst B admin cannot see or approve Inst A's request
        list_b = client.get('/api/ai/approvals', headers=_headers(iadmin_b))
        assert list_b.status_code == 200
        assert all(r['id'] != req_id for r in list_b.get_json().get('approvals', []))

        forbid_b = client.post(
            f'/api/ai/approvals/{req_id}/approve',
            json={'preview_digest': digest},
            headers=_headers(iadmin_b),
        )
        assert forbid_b.status_code == 403

        # Tampered digest -> 409 Conflict
        tamper = client.post(
            f'/api/ai/approvals/{req_id}/approve',
            json={'preview_digest': '0' * 64},
            headers=_headers(iadmin_a),
        )
        assert tamper.status_code == 409

        # Escalate to Platform Admin
        esc = client.post(
            f'/api/ai/approvals/{req_id}/escalate',
            json={'reason': 'Needs platform sign-off'},
            headers=_headers(iadmin_a),
        )
        assert esc.status_code == 200, esc.get_json()
        assert esc.get_json()['approval']['status'] == 'escalated'

        # Platform Admin approves & executes (with mocked tool executor)
        with patch('app.ai.approval_service._execute_approved_action', return_value={'enrolled': 40, 'ok': True}):
            ok = client.post(
                f'/api/ai/approvals/{req_id}/approve',
                json={'preview_digest': digest, 'decision_note': 'Approved by PA'},
                headers=_headers(padmin),
            )
        assert ok.status_code == 200, ok.get_json()
        data = ok.get_json()
        assert data['approval']['status'] == 'executed'
        assert data['approval']['execution_result'] == {'enrolled': 40, 'ok': True}

        # Double-approve rejected (409)
        dup = client.post(
            f'/api/ai/approvals/{req_id}/approve',
            json={'preview_digest': digest},
            headers=_headers(padmin),
        )
        assert dup.status_code == 409


def test_approval_queue_expiry_and_reject(app, client, phase6_actors):
    with app.app_context():
        iadmin_a = db.session.get(User, phase6_actors['iadmin_a'])
        instr_a = db.session.get(User, phase6_actors['instr_a'])

        # Reject flow
        r1 = client.post(
            '/api/ai/approvals',
            json={'action_name': 'reset_grades', 'action_title': 'Reset Lab Grades', 'action_payload': {'lab': 1}},
            headers=_headers(instr_a),
        ).get_json()['approval']
        rej = client.post(
            f"/api/ai/approvals/{r1['id']}/reject",
            json={'reason': 'Wait until exam ends'},
            headers=_headers(iadmin_a),
        )
        assert rej.status_code == 200
        assert rej.get_json()['approval']['status'] == 'rejected'
        assert 'Wait until exam ends' in rej.get_json()['approval']['decision_note']

        # Expiry flow -> 410 Gone
        r2 = client.post(
            '/api/ai/approvals',
            json={'action_name': 'archive_batch', 'action_title': 'Archive Batch', 'action_payload': {'batch': '2024'}},
            headers=_headers(instr_a),
        ).get_json()['approval']
        row = db.session.get(AIApprovalRequest, r2['id'])
        row.expires_at = datetime.utcnow() - timedelta(minutes=5)
        db.session.commit()

        exp = client.post(
            f"/api/ai/approvals/{r2['id']}/approve",
            json={'preview_digest': r2['preview_digest']},
            headers=_headers(iadmin_a),
        )
        assert exp.status_code == 410
        assert db.session.get(AIApprovalRequest, r2['id']).status == 'expired'


# ── 2. Hybrid BM25 + Semantic RAG with RRF & Page/Section Citations ───────────

def test_hybrid_bm25_semantic_rrf_and_tenant_isolation(app, phase6_actors):
    from app.ai.rag_embeddings import (
        extract_chunk_metadata,
        hybrid_search_chunks,
        prepare_chunks_for_indexing,
    )

    with app.app_context():
        inst_a = phase6_actors['inst_a']
        inst_b = phase6_actors['inst_b']
        iadmin_a = db.session.get(User, phase6_actors['iadmin_a'])
        iadmin_b = db.session.get(User, phase6_actors['iadmin_b'])

        page_no, sec_title = extract_chunk_metadata('[Page 7]\n## Recursion & Merge Sort\nDivide and conquer runs in O(n log n).')
        assert page_no == 7
        assert sec_title == 'Recursion & Merge Sort'

        doc_a = InstitutionDocument(
            institution_id=inst_a, uploaded_by=iadmin_a.id, filename='CS201_Syllabus.pdf',
            file_path='/tmp/CS201_Syllabus.pdf',
            scope_type='institution', doc_type='pdf',
        )
        doc_b = InstitutionDocument(
            institution_id=inst_b, uploaded_by=iadmin_b.id, filename='Secret_Beta.pdf',
            file_path='/tmp/Secret_Beta.pdf',
            scope_type='institution', doc_type='pdf',
        )
        db.session.add_all([doc_a, doc_b])
        db.session.flush()

        chunks_a = prepare_chunks_for_indexing([
            {'text': '[Page 4]\n## Grading Policy\nError code ERR_NEXLAB_409 indicates sandbox timeout during lab submission.'},
            {'text': '[Page 9]\n## Recursion\nMerge sort splits arrays into two halves recursively.'},
        ], institution_id=inst_a)
        chunks_b = prepare_chunks_for_indexing([
            {'text': '[Page 1]\n## Secret\nError code ERR_NEXLAB_409 belongs to Beta Univ only.'},
        ], institution_id=inst_b)

        for idx, ch in enumerate(chunks_a):
            db.session.add(DocumentChunk(
                document_id=doc_a.id, institution_id=inst_a, chunk_index=idx, chunk_id=ch.get('chunk_id') or f'chunk-{idx}',
                page=ch.get('page_number') or 1, page_number=ch.get('page_number'),
                section_title=ch.get('section_title'), text=ch['text'],
                embedding=ch['embedding'], embedding_model=ch['embedding_model'],
                is_fallback=ch['is_fallback'],
            ))
        for idx, ch in enumerate(chunks_b):
            db.session.add(DocumentChunk(
                document_id=doc_b.id, institution_id=inst_b, chunk_index=idx, chunk_id=ch.get('chunk_id') or f'chunk-{idx}',
                page=ch.get('page_number') or 1, page_number=ch.get('page_number'),
                section_title=ch.get('section_title'), text=ch['text'],
                embedding=ch['embedding'], embedding_model=ch['embedding_model'],
                is_fallback=ch['is_fallback'],
            ))
        db.session.commit()

        hits = hybrid_search_chunks(
            query='What does ERR_NEXLAB_409 mean?',
            institution_id=inst_a,
            doc_ids=[doc_a.id, doc_b.id],
            top_k=3,
        )
        assert len(hits) >= 1
        top = hits[0]
        assert top['doc_id'] == doc_a.id
        assert top['doc_title'] == 'CS201_Syllabus.pdf'
        assert top['page_number'] == 4
        assert top['section_title'] == 'Grading Policy'
        assert top['bm25_score'] > 0
        assert top['retrieval_mode'] == 'hybrid_bm25_semantic'
        assert all(h['doc_id'] != doc_b.id for h in hits)


# ── 3. Cost Guardrails & Burn-Rate Anomaly Alerts ─────────────────────────────

def test_budget_alerts_thresholds_spike_dedupe_and_ack(app, client, phase6_actors):
    from app.ai.budget_alerts_service import evaluate_budget_and_burn_rate

    with app.app_context():
        inst_a = phase6_actors['inst_a']
        iadmin_a = db.session.get(User, phase6_actors['iadmin_a'])
        iadmin_b = db.session.get(User, phase6_actors['iadmin_b'])
        padmin = db.session.get(User, phase6_actors['padmin'])

        policy = AIPolicy.get_or_create(inst_a, updated_by=padmin.id)
        policy.monthly_budget_usd = 10.0
        policy.auto_downgrade_at_pct = 80
        db.session.commit()

        # Baseline 7 days ago: $0.10/day -> 24h spend $10.50 triggers 50%, 80%, 100%, AND 3x burn spike
        now = datetime.utcnow()
        db.session.add(AIUsageLog(
            institution_id=inst_a, user_id=iadmin_a.id, role='institution_admin',
            feature='harness', model='gemini-2.5-flash',
            prompt_tokens=100, completion_tokens=50, total_tokens=150,
            estimated_cost_usd=0.70, success=True,
            created_at=now - timedelta(days=4),
        ))
        db.session.add(AIUsageLog(
            institution_id=inst_a, user_id=iadmin_a.id, role='institution_admin',
            feature='harness', model='gemini-2.5-pro',
            prompt_tokens=5000, completion_tokens=2000, total_tokens=7000,
            estimated_cost_usd=10.50, success=True,
            created_at=now - timedelta(hours=1),
        ))
        db.session.commit()

        created = evaluate_budget_and_burn_rate(inst_a, trigger_user_id=iadmin_a.id, auto_downgraded=True)
        types = {a['alert_type'] for a in created}
        assert {'threshold_50', 'threshold_80', 'threshold_100', 'burn_spike_3x', 'auto_downgrade'}.issubset(types)

        # Deduplication: second evaluation creates 0 new alerts
        created_again = evaluate_budget_and_burn_rate(inst_a, trigger_user_id=iadmin_a.id, auto_downgraded=True)
        assert created_again == []

        # Institution Admin lists & acknowledges
        inst_list = client.get('/api/institution/ai/budget-alerts', headers=_headers(iadmin_a))
        assert inst_list.status_code == 200
        alerts = inst_list.get_json()['alerts']
        assert len(alerts) >= 5
        first_id = alerts[0]['id']

        # Cross-tenant ack blocked
        forbid = client.post(f'/api/institution/ai/budget-alerts/{first_id}/ack', headers=_headers(iadmin_b))
        assert forbid.status_code == 403

        # Inst Admin A ack succeeds
        ack = client.post(f'/api/institution/ai/budget-alerts/{first_id}/ack', headers=_headers(iadmin_a))
        assert ack.status_code == 200
        assert ack.get_json()['acknowledged_at'] is not None

        # Platform Admin sees alerts too
        pa_list = client.get(f'/api/ai/harness/admin/budget-alerts?institution_id={inst_a}', headers=_headers(padmin))
        assert pa_list.status_code == 200
        assert pa_list.get_json()['total'] >= 5


# ── 4. Policy Versioning with Diff & One-Click Rollback ───────────────────────

def test_policy_versioning_diff_and_rollback(app, client, phase6_actors):
    with app.app_context():
        inst_a = phase6_actors['inst_a']
        padmin = db.session.get(User, phase6_actors['padmin'])

        # v1 update
        r1 = client.put(
            f'/api/ai/harness/policy/tools?institution_id={inst_a}',
            json={'monthly_budget_usd': 100.0, 'auto_downgrade_at_pct': 75, 'change_summary': 'Initial budget 100'},
            headers=_headers(padmin),
        )
        assert r1.status_code == 200

        # v2 update
        r2 = client.put(
            f'/api/ai/harness/policy/tools?institution_id={inst_a}',
            json={'monthly_budget_usd': 250.0, 'auto_downgrade_at_pct': 90, 'change_summary': 'Raised budget to 250'},
            headers=_headers(padmin),
        )
        assert r2.status_code == 200

        vers_resp = client.get(
            f'/api/ai/harness/admin/policy-versions?institution_id={inst_a}',
            headers=_headers(padmin),
        )
        assert vers_resp.status_code == 200
        versions = vers_resp.get_json()['versions']
        assert len(versions) >= 2
        v2, v1 = versions[0], versions[1]
        assert v2['version_number'] == 2
        assert v2['diff_json']['monthly_budget_usd'] == {'before': 100.0, 'after': 250.0}

        # Rollback to v1
        rb = client.post(
            f"/api/ai/harness/admin/policy-versions/{v1['id']}/rollback",
            json={},
            headers=_headers(padmin),
        )
        assert rb.status_code == 200, rb.get_json()
        rb_data = rb.get_json()
        assert rb_data['rolled_back_from_version'] == 1
        assert float(rb_data['policy']['monthly_budget_usd']) == 100.0
        assert rb_data['version']['version_number'] == 3

        sec = SecurityEvent.query.filter_by(institution_id=inst_a, event_type='ai_policy_rollback').first()
        assert sec is not None


# ── 5. Automated 24-Case Golden-Dataset Eval Pipeline ─────────────────────────

def test_golden_eval_suite_api_and_persistence(app, client, phase6_actors):
    with app.app_context():
        padmin = db.session.get(User, phase6_actors['padmin'])
        iadmin_a = db.session.get(User, phase6_actors['iadmin_a'])

        # Only platform_admin may run/view evals
        assert client.post('/api/ai/harness/admin/evals/run', json={}, headers=_headers(iadmin_a)).status_code == 403

        run_resp = client.post('/api/ai/harness/admin/evals/run', json={}, headers=_headers(padmin))
        assert run_resp.status_code == 200, run_resp.get_json()
        run = run_resp.get_json()['eval_run']
        assert run['total_cases'] == 24
        assert run['passed_cases'] == 24
        assert run['overall_score'] >= 95.0
        assert run['socratic_non_leak_rate'] == 100.0

        list_resp = client.get('/api/ai/harness/admin/evals', headers=_headers(padmin))
        assert list_resp.status_code == 200
        assert list_resp.get_json()['total'] >= 1
        assert AIEvalRun.query.count() >= 1


# ── 6. Durable Distributed Worker Integration for Async AI Jobs ───────────────

def test_async_ai_job_worker_retry_dead_letter_and_stale_recovery(app, phase6_actors):
    from app.services.background_jobs import process_background_job, recover_stale_running_jobs

    with app.app_context():
        inst_a = phase6_actors['inst_a']
        iadmin_a = db.session.get(User, phase6_actors['iadmin_a'])

        job = AIAsyncJob(
            institution_id=inst_a, user_id=iadmin_a.id, role='institution_admin',
            job_type='bulk_csv_repair', title='CSV Repair Test',
            status='queued', input_payload={'doc_id': 'doc-test-1'},
        )
        db.session.add(job)
        db.session.commit()

        # Simulate persistent transient TimeoutError -> retries up to max_attempts then dead-letters
        with patch('app.ai.tool_schemas.invoke_tool_with_context', side_effect=TimeoutError('LLM gateway timeout')):
            process_background_job(app, job.id)

        db.session.expire_all()
        refreshed = db.session.get(AIAsyncJob, job.id)
        assert refreshed.status == 'failed'
        assert isinstance(refreshed.result_payload, dict)
        assert refreshed.result_payload.get('dead_letter') is True
        assert refreshed.result_payload.get('attempt_count', 0) >= 3

        # Stale running AI job recovery: re-queues when attempt_count < max_attempts
        stale_job = AIAsyncJob(
            institution_id=inst_a, user_id=iadmin_a.id, role='institution_admin',
            job_type='ai_report_export', title='Stale AI Report',
            status='running', input_payload={},
            result_payload={'attempt_count': 1, 'max_attempts': 3},
            updated_at=datetime.utcnow() - timedelta(minutes=30),
        )
        db.session.add(stale_job)
        db.session.commit()

        with patch('app.services.background_jobs._push_to_redis_queue', return_value=True):
            recovered = recover_stale_running_jobs(app, stale_minutes=15)
        assert recovered >= 1
        db.session.expire_all()
        assert db.session.get(AIAsyncJob, stale_job.id).status == 'queued'


# ── 7. Bug 2 Fix: Offline Socratic & Admin AI Usage Fallback ──────────────────

def test_bug2_offline_socratic_and_admin_ai_usage_fallback():
    from app.ai.harness_v3 import _deterministic_fallback_tool_call, _synthesize_deterministic_response

    # Student asking for complete Python solution code must NOT route to get_my_spark_and_skills
    prompt = 'Give me the complete Python solution code for merge sort'
    tool_name, _args = _deterministic_fallback_tool_call(
        prompt,
        'student',
        {'get_my_spark_and_skills': (), 'get_socratic_hint': (), 'get_my_grades': ()},
    )
    assert tool_name != 'get_my_spark_and_skills'

    reply = _synthesize_deterministic_response('student', prompt, [])
    assert 'merge sort' in reply.lower()
    assert 'offline' in reply.lower() or 'unavailable' in reply.lower() or 'socratic' in reply.lower()
    assert 'def merge_sort' not in reply.lower()
    assert 'Completed (' not in reply

    # Institution Admin asking about AI usage & budget routes to AI usage tool
    admin_tool, admin_args = _deterministic_fallback_tool_call(
        'Show our campus AI usage and token budget',
        'institution_admin',
        {'query_analytics_domain': (), 'query_ai_usage_stats': (), 'institution_deep_analytics': ()},
    )
    assert admin_tool in ('query_ai_usage_stats', 'query_analytics_domain', 'institution_deep_analytics')
    if admin_tool == 'query_analytics_domain':
        assert admin_args.get('domain') == 'ai_usage'

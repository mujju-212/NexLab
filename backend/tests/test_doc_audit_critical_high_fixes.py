"""Regression tests for the 6 Critical & High bugs surfaced during the full-codebase audit."""
from __future__ import annotations

import importlib.util
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from app.extensions import db
from app.models.billing import Invoice, PlanChangeRequest
from app.models.institution import Institution
from app.models.plan_catalog import PlanTier
from app.models.user import User


REPO_ROOT = Path(__file__).resolve().parents[2]


def test_crit01_poll_vote_imports_and_reads_admission_dict(app):
    """CRIT-01: handle_poll_vote must import evaluate_student_session_admission and read its dict."""
    from app.sockets import events

    fake_poll = MagicMock()
    fake_poll.id = 'poll-1'
    fake_poll.session_id = 'sess-1'
    fake_poll.is_open = True
    fake_poll.options = ['A', 'B']
    fake_poll.responses = {}
    fake_poll.results.return_value = [1, 0]

    fake_sess = MagicMock()
    fake_sess.id = 'sess-1'

    with app.app_context():
        with patch.object(events, '_get_live_socket_user', return_value={'user_id': 'stu-1', 'role': 'student'}), \
             patch.object(events, '_get_session_or_none', return_value=fake_sess), \
             patch.object(events, '_is_enrolled_student', return_value=True), \
             patch('app.services.session_utils.evaluate_student_session_admission',
                   return_value={'allowed': True, 'was_removed': False, 'reason': None}) as mock_adm, \
             patch('app.models.enhancements.SessionPoll') as mock_poll_cls, \
             patch.object(events.db.session, 'commit'), \
             patch.object(events, 'emit') as mock_emit:
            mock_poll_cls.query.filter_by.return_value.first.return_value = fake_poll
            mock_poll_cls.query.filter_by.return_value.with_for_update.return_value.first.return_value = fake_poll

            events.handle_poll_vote({'poll_id': 'poll-1', 'option_idx': 0})

            mock_adm.assert_called_once_with(fake_sess, 'stu-1', mint_token=False)
            assert mock_emit.call_count == 2


def test_crit02_rls_migration_uses_rls_bypass_guc_and_real_table_names():
    """CRIT-02: migration d4e5f6a7b8c2 must check app.rls_bypass='on' and real AI table names."""
    mig_path = (
        REPO_ROOT
        / 'backend'
        / 'migrations'
        / 'versions'
        / 'd4e5f6a7b8c2_phase6_rls_hardening_and_child_tables.py'
    )
    src = mig_path.read_text(encoding='utf-8')
    assert 'app.bypass_rls' not in src
    assert src.count("current_setting('app.rls_bypass', true)), 'off') = 'on'") == 4

    spec = importlib.util.spec_from_file_location('mig_d4e5', mig_path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)

    tables = set(mod.DIRECT_TENANT_TABLES)
    for bad in ('ai_feature_config', 'ai_provider_config', 'ai_usage_logs', 'harness_runs'):
        assert bad not in tables
    for good in ('ai_feature_configs', 'ai_provider_configs', 'ai_usage_log', 'ai_harness_runs', 'ai_agent_run'):
        assert good in tables


def test_high01_instructor_cohort_leaderboard_no_name_error(app, client):
    """HIGH-01: instructor calling /api/analytics/leaderboard must not raise NameError."""
    from flask_jwt_extended import create_access_token

    with app.app_context():
        inst = Institution(name='Test Inst LB', code='TILB1', plan='pro')
        db.session.add(inst)
        db.session.flush()

        instr = User(
            full_name='Prof LB',
            email='prof.lb@example.com',
            role='instructor',
            institution_id=inst.id,
            is_active=True,
        )
        instr.password_hash = 'hashed_pw'
        db.session.add(instr)
        db.session.commit()

        token = create_access_token(
            identity=instr.id,
            additional_claims={'role': 'instructor', 'institution_id': inst.id},
        )

    resp = client.get(
        '/api/analytics/leaderboard?scope_level=institution',
        headers={'Authorization': f'Bearer {token}'},
    )
    assert resp.status_code == 200
    body = resp.get_json()
    assert 'leaderboard' in body


def test_high02_background_job_emits_to_underscore_user_room():
    """HIGH-02: background_jobs._emit_progress must emit to user_{uid} matching events.py."""
    from app.services import background_jobs

    fake_job = MagicMock()
    fake_job.user_id = 'user-abc-123'
    fake_job.to_dict.return_value = {'id': 'job-1', 'status': 'running'}

    with patch.object(background_jobs.socketio, 'emit') as mock_emit:
        background_jobs._emit_progress(fake_job)
        mock_emit.assert_called_once_with(
            'background:job_progress',
            {'id': 'job-1', 'status': 'running'},
            room='user_user-abc-123',
        )


def test_high03_checkout_gateway_failure_cancels_request_and_allows_retry(app, client, monkeypatch):
    """HIGH-03: failed gateway order creation must cancel PlanChangeRequest so retry does not 409."""
    from flask_jwt_extended import create_access_token

    monkeypatch.setenv('RAZORPAY_KEY_ID', 'rzp_test_key')
    monkeypatch.setenv('RAZORPAY_KEY_SECRET', 'rzp_test_secret')

    with app.app_context():
        inst = Institution(name='Retry Inst', code='RTRY1', plan='free')
        db.session.add(inst)
        db.session.flush()

        tier = PlanTier.query.filter_by(key='pro_retry_test').first()
        if not tier:
            tier = PlanTier(
                key='pro_retry_test',
                name='Pro Retry Test',
                price_monthly=1999,
                price_yearly=19990,
                currency='INR',
                is_active=True,
                is_public=True,
            )
            db.session.add(tier)

        admin = User(
            full_name='Inst Admin Retry',
            email='instadmin.retry@example.com',
            role='institution_admin',
            institution_id=inst.id,
            is_active=True,
        )
        admin.password_hash = 'hashed_pw'
        db.session.add(admin)
        db.session.commit()

        inst_id = inst.id
        token = create_access_token(
            identity=admin.id,
            additional_claims={'role': 'institution_admin', 'institution_id': inst.id},
        )

    headers = {'Authorization': f'Bearer {token}'}
    payload = {'plan_key': 'pro_retry_test', 'billing_cycle': 'monthly', 'provider': 'razorpay'}

    # First attempt fails at gateway -> 503 and PlanChangeRequest must be cancelled (not stuck pending)
    with patch('app.institution.quota._create_razorpay_order', side_effect=RuntimeError('Gateway timeout')):
        r1 = client.post('/api/institution/billing/checkout', json=payload, headers=headers)
    assert r1.status_code == 503

    with app.app_context():
        reqs = PlanChangeRequest.query.filter_by(institution_id=inst_id, requested_plan='pro_retry_test').all()
        assert len(reqs) == 1
        assert reqs[0].status == 'cancelled'
        invs = Invoice.query.filter_by(institution_id=inst_id).all()
        assert len(invs) == 1
        assert invs[0].status == 'failed'

    # Second attempt succeeds -> 201 (not 409 Conflict!)
    with patch('app.institution.quota._create_razorpay_order', return_value={'id': 'order_retry_ok_123'}):
        r2 = client.post('/api/institution/billing/checkout', json=payload, headers=headers)
    assert r2.status_code == 201
    assert r2.get_json()['order_id'] == 'order_retry_ok_123'


def test_high04_practice_create_redirect_uses_next_param():
    """HIGH-04: frontend/app/practice/create/page.tsx must use ?next= matching login/page.tsx."""
    create_page = (REPO_ROOT / 'frontend' / 'app' / 'practice' / 'create' / 'page.tsx').read_text(encoding='utf-8')
    assert '/login?redirect=' not in create_page
    assert create_page.count('/login?next=/practice/create') == 2


def test_med01_integrity_scoring_matches_per_experiment_and_ignores_cleared():
    """MED-01: compute_integrity_confidence & review queue both track per-experiment and skip cleared flags."""
    src = (REPO_ROOT / 'backend' / 'app' / 'analytics' / 'integrity.py').read_text(encoding='utf-8')
    assert src.count("prev_by_exp: dict[str, tuple[int, int]] = {}") == 2
    assert src.count("active_plag_flags = [pf for pf in plag_flags if pf.get('status') != 'cleared']") == 2


def test_med02_eval_harness_duration_ms_and_learner_context_boundary():
    """MED-02: eval_harness records non-zero duration_ms; learner_context has no [60, 65) gap."""
    from app.ai.eval_harness import run_golden_eval_suite

    res = run_golden_eval_suite(persist=False)
    assert isinstance(res.get('duration_ms'), int) and res['duration_ms'] >= 1

    lc_src = (REPO_ROOT / 'backend' / 'app' / 'ai' / 'learner_context.py').read_text(encoding='utf-8')
    assert "(t.get('strength') or 0) >= 65" in lc_src
    assert "(t.get('strength') or 0) < 65" in lc_src


def test_med03_all_sqlalchemy_models_exported_in_models_init():
    """MED-03: all 7 previously missing models are imported and all 10 are in models.__all__."""
    import app.models as models_pkg

    expected = [
        'AIUserMemory', 'AIAsyncJob', 'AILearnerMemory', 'PlanChangeRequest',
        'SessionFeedbackUpvote', 'ImpersonationSession', 'DataExportJob',
        'CourseNote', 'CourseDiscussion', 'CourseDiscussionUpvote',
    ]
    for name in expected:
        assert hasattr(models_pkg, name), f"{name} missing from app.models"
        assert name in models_pkg.__all__, f"{name} missing from app.models.__all__"


def test_med04_verdict_dynamic_memory_mb_and_playground_engine_preserved():
    """MED-04: verdict formats configured memory_mb and playground route preserves local engine."""
    from app.exec_engine.verdict import from_meta

    v = from_meta({'compile_exit': 0, 'run_exit': 137}, oom_killed=True, memory_mb=512)
    assert '512 MB' in v['note']

    routes_src = (REPO_ROOT / 'backend' / 'app' / 'execution' / 'routes.py').read_text(encoding='utf-8')
    assert "result.setdefault('engine', 'docker')" in routes_src


def test_med05_06_07_student_error_icon_dockerignore_and_readme():
    """MED-05/06/07: student error boundary, optimized icon, backend .dockerignore, and valid README links."""
    assert (REPO_ROOT / 'frontend' / 'app' / 'student' / 'error.tsx').is_file()
    assert (REPO_ROOT / 'backend' / '.dockerignore').is_file()
    assert (REPO_ROOT / 'frontend' / 'app' / 'icon.png').stat().st_size < 150_000

    readme = (REPO_ROOT / 'README.md').read_text(encoding='utf-8')
    assert 'docs/01-platform/01-overview.md' not in readme
    assert 'docs/user-manual/README.md' in readme

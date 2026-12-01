"""
Phase 2 Verification Suite:
  - Native tool calling + true SSE event stream (run_start, plan_update, tool_start, tool_result, token, done)
  - Schema validation & bounded LLM self-correction
  - High-impact confirmation gate pause -> HarnessRun persistence -> resume & cancel
  - Dynamic domain tool routing (no 18-tool blind truncation for Institution Admin)
"""
import json
import os
from unittest.mock import patch

import bcrypt
import pytest

os.environ['DOCKER_RUNNER_ENABLED'] = 'false'
os.environ['RUN_SCHEDULER'] = 'false'


@pytest.fixture()
def env_setup(monkeypatch):
    monkeypatch.setenv('DATABASE_URL', 'sqlite:///:memory:')
    monkeypatch.setenv('JWT_SECRET_KEY', 'test-secret-phase2')
    from app import create_app
    from app.extensions import db
    from app.models.institution import Institution
    from app.models.user import User
    from flask_jwt_extended import create_access_token
    import app.ai.harness_v3  # noqa: F401 — ensure module is bound on app.ai for unittest.mock.patch

    app = create_app('testing')
    app.config['TESTING'] = True
    with app.app_context():
        db.create_all()
        pw = bcrypt.hashpw(b'TestPass123!', bcrypt.gensalt()).decode()
        inst = Institution(name='Phase2 Univ', code='P2U', contact_email='admin@p2u.edu', plan='pro')
        db.session.add(inst)
        db.session.flush()
        inst_admin = User(email='admin@p2u.edu', full_name='Inst Admin', password_hash=pw, role='institution_admin', institution_id=inst.id)
        instructor = User(email='prof@p2u.edu', full_name='Dr Prof', password_hash=pw, role='instructor', institution_id=inst.id)
        db.session.add_all([inst_admin, instructor])
        db.session.commit()

        admin_tok = create_access_token(identity=inst_admin.id, additional_claims={'role': 'institution_admin', 'institution_id': inst.id})
        instr_tok = create_access_token(identity=instructor.id, additional_claims={'role': 'instructor', 'institution_id': inst.id})
        yield app, db, inst, inst_admin, instructor, admin_tok, instr_tok
        db.session.remove()
        db.drop_all()


def _parse_sse(raw_bytes: bytes) -> list[tuple[str, dict]]:
    text = raw_bytes.decode('utf-8')
    events = []
    for block in text.strip().split('\n\n'):
        ename = 'message'
        data_str = ''
        for line in block.splitlines():
            if line.startswith('event:'):
                ename = line[6:].strip()
            elif line.startswith('data:'):
                data_str += line[5:].strip()
        if data_str:
            events.append((ename, json.loads(data_str)))
    return events


def test_sse_streaming_native_tool_and_self_correction(env_setup):
    app, db, inst, inst_admin, instructor, admin_tok, instr_tok = env_setup
    from app.ai.providers.base import LLMResponse, LLMStreamChunk, LLMToolCall, LLMUsage, ProviderConfigSpec
    from app.models.ai_provider import HarnessRun

    calls_seen = []

    def fake_tool_fn(topic: str, count: int = 3):
        calls_seen.append((topic, count))
        return {'message': f'Fetched {count} items for {topic}', 'items': [1, 2, 3]}

    fake_role_tools = {
        'fetch_topic_summary': (fake_tool_fn, 'Fetch summary items for a required topic'),
    }

    turn_counter = {'n': 0}

    def fake_complete(feature, **kw):
        turn_counter['n'] += 1
        if turn_counter['n'] == 1:
            return LLMResponse(
                content='',
                tool_calls=[LLMToolCall(id='c1', name='fetch_topic_summary', arguments={'count': '5'})],
                provider='openai', model='gpt-4o-mini', usage=LLMUsage(20, 10, 30),
            )
        if turn_counter['n'] == 2:
            last_msg = kw['messages'][-1]
            assert 'Missing required parameter' in last_msg['content']
            return LLMResponse(
                content='',
                tool_calls=[LLMToolCall(id='c2', name='fetch_topic_summary', arguments={'topic': 'Graphs', 'count': '5'})],
                provider='openai', model='gpt-4o-mini', usage=LLMUsage(30, 12, 42),
            )
        return LLMResponse(content='', tool_calls=[], provider='openai', model='gpt-4o-mini', usage=LLMUsage(10, 5, 15))

    def fake_stream(feature, **kw):
        spec = ProviderConfigSpec(id='p1', name='OpenAI', provider_type='openai', api_key='sk-x', fast_model='gpt-4o-mini')

        def _gen():
            yield LLMStreamChunk(type='text', text='Here are ')
            yield LLMStreamChunk(type='text', text='5 Graph items.')
            yield LLMStreamChunk(type='done', usage=LLMUsage(40, 10, 50), finish_reason='stop')

        return spec, 'gpt-4o-mini', _gen()

    client = app.test_client()
    with patch('app.ai.role_tools.get_tools_for_role', return_value=fake_role_tools), \
         patch('app.ai.harness_v3.guarded_ai_complete', side_effect=fake_complete), \
         patch('app.ai.harness_v3.guarded_ai_stream', side_effect=fake_stream):
        resp = client.post(
            '/api/ai/harness/message',
            headers={'Authorization': f'Bearer {instr_tok}', 'Accept': 'text/event-stream'},
            json={'prompt': 'Summarize 5 items on Graphs', 'mode': 'agent', 'stream': True},
        )
        raw_stream = resp.data
    assert resp.status_code == 200
    assert 'text/event-stream' in resp.content_type
    events = _parse_sse(raw_stream)
    names = [e[0] for e in events]
    assert 'run_start' in names
    assert 'plan_update' in names
    assert 'tool_start' in names
    assert 'tool_result' in names
    assert names.count('token') >= 2
    assert names[-1] == 'done'

    assert calls_seen == [('Graphs', 5)]
    done_data = events[-1][1]
    assert done_data['assistant_message']['content'] == 'Here are 5 Graph items.'
    run_row = HarnessRun.query.get(done_data['run_id'])
    assert run_row is not None
    assert run_row.status == 'completed'
    assert run_row.provider_used == 'openai'


def test_confirmation_gate_pause_and_resume_and_cancel(env_setup):
    app, db, inst, inst_admin, instructor, admin_tok, instr_tok = env_setup
    from app.ai.providers.base import LLMResponse, LLMToolCall, LLMUsage
    from app.models.ai_provider import HarnessRun

    executed = []

    def fake_delete_entity(entity_id: str, archive_only: bool = True):
        executed.append((entity_id, archive_only))
        return {'message': f'Deleted/archived {entity_id} (archive_only={archive_only})'}

    fake_tools = {
        'autonomous_delete_or_archive': (fake_delete_entity, 'Delete or archive an entity after confirmation'),
    }

    def fake_complete(feature, **kw):
        return LLMResponse(
            content='',
            tool_calls=[LLMToolCall(id='c_hi', name='autonomous_delete_or_archive', arguments={'entity_id': 'exp-99', 'archive_only': True})],
            provider='anthropic', model='claude-3-5-sonnet-latest', usage=LLMUsage(25, 15, 40),
        )

    client = app.test_client()
    with patch('app.ai.role_tools.get_tools_for_role', return_value=fake_tools), \
         patch('app.ai.harness_v3.guarded_ai_complete', side_effect=fake_complete):
        r = client.post(
            '/api/ai/harness/message',
            headers={'Authorization': f'Bearer {instr_tok}'},
            json={'prompt': 'Delete or archive exp-99', 'mode': 'agent'},
        )
    assert r.status_code == 201
    body = r.get_json()
    assert body['pending_action'] is not None
    assert body['pending_action']['action'] == 'autonomous_delete_or_archive'
    assert executed == []

    run_id = body['run_id']
    run_row = HarnessRun.query.get(run_id)
    assert run_row.status == 'awaiting_confirmation'

    # Resume without preview_digest is rejected (409)
    with patch('app.ai.role_tools.get_tools_for_role', return_value=fake_tools):
        r_missing = client.post(
            f'/api/ai/harness/runs/{run_id}/resume',
            headers={'Authorization': f'Bearer {instr_tok}'},
            json={'args': {'archive_only': False}},
        )
    assert r_missing.status_code == 409

    # Resume with valid preview_digest and edited arg succeeds
    with patch('app.ai.role_tools.get_tools_for_role', return_value=fake_tools):
        r_res = client.post(
            f'/api/ai/harness/runs/{run_id}/resume',
            headers={'Authorization': f'Bearer {instr_tok}'},
            json={
                'args': {'archive_only': False},
                'preview_digest': body['pending_action']['preview_digest'],
            },
        )
    assert r_res.status_code == 200
    assert executed == [('exp-99', False)]
    run_row = HarnessRun.query.get(run_id)
    assert run_row.status == 'completed'

    # Second run -> test cancel path
    with patch('app.ai.role_tools.get_tools_for_role', return_value=fake_tools), \
         patch('app.ai.harness_v3.guarded_ai_complete', side_effect=fake_complete):
        r2 = client.post(
            '/api/ai/harness/message',
            headers={'Authorization': f'Bearer {instr_tok}'},
            json={'prompt': 'Delete or archive exp-99 again', 'mode': 'agent'},
        )
    assert r2.status_code == 201
    run_id_2 = r2.get_json()['run_id']
    r_can = client.post(
        f'/api/ai/harness/runs/{run_id_2}/cancel',
        headers={'Authorization': f'Bearer {instr_tok}'},
    )
    assert r_can.status_code == 200
    assert HarnessRun.query.get(run_id_2).status == 'cancelled'
    assert len(executed) == 1


def test_dynamic_tool_routing_no_18_tool_truncation():
    from app.ai.tool_schemas import select_tools_for_turn
    from app.ai.role_tools import get_tools_for_role

    admin_tools = get_tools_for_role('institution_admin')
    selected = select_tools_for_turn(
        role_tools=admin_tools,
        role_key='institution_admin',
        mode='agent',
        prompt='Show me institution analytics and schedule sessions',
        page_context={'route': '/institution/analytics'},
        max_tools=32,
    )
    assert len(selected) == min(len(admin_tools), 32)
    assert len(selected) > 18

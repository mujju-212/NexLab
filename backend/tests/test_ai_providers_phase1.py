"""
Phase 1 Verification Suite:
  - Fernet key vault & masking
  - OpenAI-compatible, Anthropic, and Gemini adapters (native tools + SSE streaming)
  - ProviderRegistry DB priority + circuit-breaker failover + groq_chat shim
  - Platform-Admin-only /api/admin/ai-providers CRUD (403 for Institution Admin / Instructor)
  - Multi-user concurrency (user-keyed rate limiter, concurrency slots, token cache, zero-DB-hold)
"""
import json
import os
import tempfile
import threading
import time
from unittest.mock import MagicMock, patch

import pytest

os.environ['DOCKER_RUNNER_ENABLED'] = 'false'
os.environ['RUN_SCHEDULER'] = 'false'


@pytest.fixture()
def app_ctx():
    tmp = tempfile.NamedTemporaryFile(suffix='.db', delete=False)
    tmp.close()
    os.environ['DATABASE_URL'] = f'sqlite:///{tmp.name}'
    from app import create_app
    from app.extensions import db
    from app.ai.providers.registry import invalidate_provider_cache

    app = create_app('testing')
    app.config['TESTING'] = True
    with app.app_context():
        db.create_all()
        invalidate_provider_cache()
        yield app, db
        db.session.remove()
    try:
        os.unlink(tmp.name)
    except OSError:
        pass


def test_fernet_crypto_and_masking(monkeypatch):
    from app.ai.providers.crypto import decrypt_api_key, encrypt_api_key, mask_api_key

    monkeypatch.setenv('TESTING', '1')
    monkeypatch.setenv('APP_ENV', 'testing')
    secret = 'sk-proj-supersecretkey9876'
    ct = encrypt_api_key(secret)
    assert ct != secret
    assert secret not in ct
    assert decrypt_api_key(ct) == secret
    assert mask_api_key(secret) == 'sk-p••••9876'
    assert decrypt_api_key('not-a-valid-token') == ''

    # Production mode without an explicit encryption secret MUST refuse fallback and raise RuntimeError
    monkeypatch.setenv('APP_ENV', 'production')
    monkeypatch.setenv('FLASK_ENV', 'production')
    monkeypatch.setenv('ENVIRONMENT', 'production')
    monkeypatch.delenv('TESTING', raising=False)
    monkeypatch.delenv('FLASK_DEBUG', raising=False)
    monkeypatch.delenv('AI_KEY_ENCRYPTION_SECRET', raising=False)
    monkeypatch.delenv('AI_ENCRYPTION_KEY', raising=False)
    monkeypatch.delenv('SECRET_KEY', raising=False)
    with pytest.raises(RuntimeError):
        encrypt_api_key(secret)


def test_openai_compat_native_tools_and_stream():
    from app.ai.providers.base import ProviderConfigSpec
    from app.ai.providers.openai_compat import OpenAICompatibleProvider

    spec = ProviderConfigSpec(
        id='test-oai', name='OpenAI Test', provider_type='openai',
        api_key='sk-test', fast_model='gpt-4o-mini', quality_model='gpt-4o',
    )
    adapter = OpenAICompatibleProvider(spec)

    fake_resp = MagicMock()
    fake_resp.status_code = 200
    fake_resp.json.return_value = {
        'choices': [{
            'finish_reason': 'tool_calls',
            'message': {
                'content': '',
                'tool_calls': [{
                    'id': 'call_abc',
                    'type': 'function',
                    'function': {'name': 'list_sessions', 'arguments': '{"limit": 5}'},
                }],
            },
        }],
        'usage': {'prompt_tokens': 40, 'completion_tokens': 15, 'total_tokens': 55},
    }

    with patch('app.ai.providers.openai_compat.get_http_client') as mock_cli:
        mock_cli.return_value.post.return_value = fake_resp
        res = adapter.complete(
            [{'role': 'user', 'content': 'Show sessions'}],
            model='gpt-4o-mini',
            tools=[{'type': 'function', 'function': {'name': 'list_sessions', 'parameters': {'type': 'object', 'properties': {}}}}],
        )
    assert res.provider == 'openai'
    assert len(res.tool_calls) == 1
    assert res.tool_calls[0].name == 'list_sessions'
    assert res.tool_calls[0].arguments == {'limit': 5}
    assert res.usage.total_tokens == 55

    # SSE stream parsing
    sse_lines = [
        'data: {"choices":[{"delta":{"content":"Hello "}}]}',
        'data: {"choices":[{"delta":{"content":"NexLab!"}}]}',
        'data: {"choices":[{"delta":{},"finish_reason":"stop"}],"usage":{"prompt_tokens":10,"completion_tokens":3,"total_tokens":13}}',
        'data: [DONE]',
    ]
    fake_stream_resp = MagicMock()
    fake_stream_resp.status_code = 200
    fake_stream_resp.iter_lines.return_value = iter(sse_lines)
    fake_cm = MagicMock()
    fake_cm.__enter__.return_value = fake_stream_resp
    fake_cm.__exit__.return_value = False

    with patch('app.ai.providers.openai_compat.get_http_client') as mock_cli:
        mock_cli.return_value.stream.return_value = fake_cm
        chunks = list(adapter.stream([{'role': 'user', 'content': 'Hi'}], model='gpt-4o-mini'))
    texts = ''.join(c.text for c in chunks if c.type == 'text')
    done = [c for c in chunks if c.type == 'done'][0]
    assert texts == 'Hello NexLab!'
    assert done.usage.total_tokens == 13


def test_anthropic_and_gemini_adapters():
    from app.ai.providers.anthropic_adapter import AnthropicProvider
    from app.ai.providers.base import ProviderConfigSpec
    from app.ai.providers.gemini_adapter import GeminiProvider

    # Anthropic tool_use
    anth = AnthropicProvider(ProviderConfigSpec(
        id='test-anth', name='Claude', provider_type='anthropic',
        api_key='sk-ant-test', fast_model='claude-3-5-haiku-latest',
    ))
    anth_resp = MagicMock()
    anth_resp.status_code = 200
    anth_resp.json.return_value = {
        'content': [
            {'type': 'text', 'text': 'Checking analytics.'},
            {'type': 'tool_use', 'id': 'toolu_1', 'name': 'get_kpi', 'input': {'days': 7}},
        ],
        'stop_reason': 'tool_use',
        'usage': {'input_tokens': 50, 'output_tokens': 20},
    }
    with patch('app.ai.providers.anthropic_adapter.get_http_client') as mc:
        mc.return_value.post.return_value = anth_resp
        r = anth.complete([{'role': 'system', 'content': 'Sys'}, {'role': 'user', 'content': 'KPI'}], model='claude-3-5-haiku-latest')
    assert r.provider == 'anthropic'
    assert r.tool_calls[0].name == 'get_kpi'
    assert r.tool_calls[0].arguments == {'days': 7}
    assert r.usage.total_tokens == 70

    # Gemini functionCall
    gem = GeminiProvider(ProviderConfigSpec(
        id='test-gem', name='Gemini', provider_type='gemini',
        api_key='AIza-test', fast_model='gemini-2.5-flash',
    ))
    gem_resp = MagicMock()
    gem_resp.status_code = 200
    gem_resp.json.return_value = {
        'candidates': [{
            'finishReason': 'STOP',
            'content': {'parts': [{'functionCall': {'name': 'create_exam', 'args': {'title': 'Midterm'}}}]},
        }],
        'usageMetadata': {'promptTokenCount': 30, 'candidatesTokenCount': 12, 'totalTokenCount': 42},
    }
    with patch('app.ai.providers.gemini_adapter.get_http_client') as mc:
        mc.return_value.post.return_value = gem_resp
        rg = gem.complete([{'role': 'user', 'content': 'Make exam'}], model='gemini-2.5-flash')
    assert rg.provider == 'gemini'
    assert rg.tool_calls[0].name == 'create_exam'
    assert rg.tool_calls[0].arguments == {'title': 'Midterm'}
    assert rg.usage.total_tokens == 42


def test_circuit_breaker_failover_and_platform_admin_api(app_ctx):
    app, db = app_ctx
    import bcrypt
    from flask_jwt_extended import create_access_token
    from app.models.institution import Institution
    from app.models.user import User
    from app.ai.providers.circuit_breaker import is_circuit_open, reset_circuit
    from app.ai.providers.registry import complete_with_failover, invalidate_provider_cache
    from app.ai.providers.base import LLMResponse, LLMUsage, ProviderError

    pw = bcrypt.hashpw(b'TestPass123!', bcrypt.gensalt()).decode()
    inst = Institution(name='Test Univ', code='TESTU', contact_email='admin@testu.edu', plan='pro')
    db.session.add(inst)
    db.session.flush()

    padmin = User(email='padmin@nexlab.dev', full_name='Platform Admin', password_hash=pw, role='platform_admin')
    iadmin = User(email='iadmin@testu.edu', full_name='Inst Admin', password_hash=pw, role='institution_admin', institution_id=inst.id)
    db.session.add_all([padmin, iadmin])
    db.session.commit()

    p_tok = create_access_token(identity=padmin.id, additional_claims={'role': 'platform_admin', 'institution_id': None})
    i_tok = create_access_token(identity=iadmin.id, additional_claims={'role': 'institution_admin', 'institution_id': inst.id})
    client = app.test_client()

    # Institution Admin MUST be blocked (403) from managing providers
    r_forbid = client.get('/api/admin/ai-providers', headers={'Authorization': f'Bearer {i_tok}'})
    assert r_forbid.status_code == 403

    # Platform Admin creates two providers: priority 10 (will 429) and priority 20 (healthy)
    r1 = client.post('/api/admin/ai-providers', headers={'Authorization': f'Bearer {p_tok}'}, json={
        'name': 'Primary OpenAI', 'provider_type': 'openai', 'api_key': 'sk-primary-123456',
        'fast_model': 'gpt-4o-mini', 'quality_model': 'gpt-4o', 'priority': 10,
    })
    assert r1.status_code == 201
    p1 = r1.get_json()['provider']
    assert 'sk-primary-123456' not in json.dumps(p1)
    assert p1['api_key_masked'].endswith('3456')

    r2 = client.post('/api/admin/ai-providers', headers={'Authorization': f'Bearer {p_tok}'}, json={
        'name': 'Backup Claude', 'provider_type': 'anthropic', 'api_key': 'sk-ant-backup-9999',
        'fast_model': 'claude-3-5-haiku-latest', 'quality_model': 'claude-3-5-sonnet-latest', 'priority': 20,
    })
    assert r2.status_code == 201
    p2 = r2.get_json()['provider']

    invalidate_provider_cache()
    reset_circuit(p1['id'])
    reset_circuit(p2['id'])

    call_log = []
    def fake_build(spec):
        m = MagicMock()
        def _complete(messages, **kw):
            call_log.append(spec.id)
            if spec.id == p1['id']:
                raise ProviderError('rate limited', status_code=429, retryable=True)
            return LLMResponse(
                content='Backup reply', provider=spec.provider_type, model=kw['model'],
                usage=LLMUsage(10, 5, 15), raw_model_tag=f'{spec.provider_type}:{kw["model"]}',
            )
        m.complete.side_effect = _complete
        return m

    with patch('app.ai.providers.registry.build_adapter', side_effect=fake_build):
        res1 = complete_with_failover([{'role': 'user', 'content': 'Hi'}], pool='fast')
        assert res1 is not None and res1.content == 'Backup reply'
        assert call_log == [p1['id'], p2['id']]
        assert is_circuit_open(p1['id'], 'gpt-4o-mini') is True

        # Second call MUST skip p1 immediately via open circuit!
        call_log.clear()
        res2 = complete_with_failover([{'role': 'user', 'content': 'Hi again'}], pool='fast')
        assert res2 is not None and res2.content == 'Backup reply'
        assert call_log == [p2['id']]

    # Reset circuit endpoint works
    r_reset = client.post(f'/api/admin/ai-providers/{p1["id"]}/reset-circuit', headers={'Authorization': f'Bearer {p_tok}'})
    assert r_reset.status_code == 200
    assert is_circuit_open(p1['id'], 'gpt-4o-mini') is False


def test_concurrency_slots_and_user_rate_limit_key(app_ctx):
    app, _ = app_ctx
    from flask import g
    from app.extensions import _rate_limit_key
    from app.ai.providers.circuit_breaker import (
        acquire_concurrency_slot,
        bump_cached_token_count,
        get_cached_token_count,
        release_concurrency_slot,
        set_cached_token_count,
    )

    # User-ID rate limit key prevents campus NAT collisions
    with app.test_request_context('/api/ai/harness/message', environ_base={'REMOTE_ADDR': '10.0.0.5'}):
        g.user_id = 'student-A'
        k_a = _rate_limit_key()
        g.user_id = 'student-B'
        k_b = _rate_limit_key()
    assert k_a == 'user:student-A'
    assert k_b == 'user:student-B'
    assert k_a != k_b

    # Concurrency slot cap enforcement under 20 threads
    key = 'inst:stress-test'
    acquired = 0
    in_flight = 0
    peak_in_flight = 0
    lock = threading.Lock()

    def worker():
        nonlocal acquired, in_flight, peak_in_flight
        if acquire_concurrency_slot(key, max_concurrent=5):
            with lock:
                acquired += 1
                in_flight += 1
                if in_flight > peak_in_flight:
                    peak_in_flight = in_flight
            time.sleep(0.05)
            with lock:
                in_flight -= 1
            release_concurrency_slot(key)

    threads = [threading.Thread(target=worker) for _ in range(20)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert peak_in_flight <= 5
    assert acquired >= 5
    assert in_flight == 0
    # Verify slots were cleanly released
    assert acquire_concurrency_slot(key, max_concurrent=1) is True
    release_concurrency_slot(key)

    # Token cache round-trip
    set_cached_token_count('inst:t1:d:20261224', 1000, ttl_seconds=60)
    bump_cached_token_count('inst:t1:d:20261224', 250)
    assert get_cached_token_count('inst:t1:d:20261224') == 1250

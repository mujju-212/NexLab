"""
Platform Admin API for managing LLM Provider configurations and encrypted API keys.
Institutions consume AI through their Platform Admin subscription/plan quotas;
only Platform Admins configure and prioritize upstream LLM providers here.
"""
from datetime import datetime
from flask import Blueprint, g, jsonify, request

from app.auth.utils import require_role
from app.extensions import db
from app.models.academic import AuditLog
from app.models.ai_provider import AIProviderConfig, SUPPORTED_PROVIDER_TYPES
from app.ai.providers.base import ProviderConfigSpec
from app.ai.providers.circuit_breaker import get_circuit_status, reset_circuit
from app.ai.providers.crypto import decrypt_api_key, encrypt_api_key, mask_api_key
from app.ai.providers.openai_compat import DEFAULT_BASE_URLS
from app.ai.providers.registry import (
    env_fallback_summary,
    invalidate_provider_cache,
    test_provider_spec,
)

admin_ai_providers_bp = Blueprint('admin_ai_providers', __name__)

PROVIDER_PRESETS = {
    'openai': {
        'label': 'OpenAI',
        'base_url': 'https://api.openai.com/v1',
        'fast_model': 'gpt-4o-mini',
        'quality_model': 'gpt-4o',
        'code_model': 'gpt-4o',
        'requires_key': True,
    },
    'anthropic': {
        'label': 'Anthropic (Claude)',
        'base_url': 'https://api.anthropic.com/v1',
        'fast_model': 'claude-3-5-haiku-latest',
        'quality_model': 'claude-3-5-sonnet-latest',
        'code_model': 'claude-3-5-sonnet-latest',
        'requires_key': True,
    },
    'gemini': {
        'label': 'Google Gemini',
        'base_url': 'https://generativelanguage.googleapis.com/v1beta/models',
        'fast_model': 'gemini-2.5-flash',
        'quality_model': 'gemini-2.5-pro',
        'code_model': 'gemini-2.5-pro',
        'requires_key': True,
    },
    'groq': {
        'label': 'Groq',
        'base_url': 'https://api.groq.com/openai/v1',
        'fast_model': 'qwen/qwen3.8-27b',
        'quality_model': 'openai/gpt-oss-120b',
        'code_model': 'openai/gpt-oss-120b',
        'requires_key': True,
    },
    'deepseek': {
        'label': 'DeepSeek',
        'base_url': 'https://api.deepseek.com/v1',
        'fast_model': 'deepseek-chat',
        'quality_model': 'deepseek-reasoner',
        'code_model': 'deepseek-chat',
        'requires_key': True,
    },
    'openrouter': {
        'label': 'OpenRouter',
        'base_url': 'https://openrouter.ai/api/v1',
        'fast_model': 'openai/gpt-4o-mini',
        'quality_model': 'anthropic/claude-3.5-sonnet',
        'code_model': 'anthropic/claude-3.5-sonnet',
        'requires_key': True,
    },
    'openai_compatible': {
        'label': 'Custom OpenAI-Compatible (Ollama / vLLM / Proxy)',
        'base_url': 'http://localhost:11434/v1',
        'fast_model': 'llama3.1:8b',
        'quality_model': 'qwen2.5-coder:32b',
        'code_model': 'qwen2.5-coder:32b',
        'requires_key': False,
    },
}


def _audit(action: str, target_id: str, detail: str, severity: str = 'medium'):
    db.session.add(AuditLog(
        institution_id=None,
        actor_id=getattr(g, 'user_id', None),
        action=action,
        target_type='ai_provider_config',
        target_id=target_id,
        detail=detail,
        module='AI Provider Management',
        severity=severity,
        ip_address=request.remote_addr or '',
    ))


@admin_ai_providers_bp.route('/ai-providers', methods=['GET'])
@require_role('platform_admin')
def list_ai_providers():
    rows = (
        AIProviderConfig.query
        .filter_by(scope='platform')
        .order_by(AIProviderConfig.priority.asc(), AIProviderConfig.created_at.asc())
        .all()
    )
    providers = [row.to_dict(circuit_state=get_circuit_status(row.id)) for row in rows]
    return jsonify({
        'providers': providers,
        'env_fallbacks': env_fallback_summary(),
        'presets': PROVIDER_PRESETS,
    }), 200


@admin_ai_providers_bp.route('/ai-providers', methods=['POST'])
@require_role('platform_admin')
def create_ai_provider():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({'error': 'Request body must be a JSON object.'}), 400

    provider_type = (data.get('provider_type') or '').strip().lower()
    if provider_type not in SUPPORTED_PROVIDER_TYPES:
        return jsonify({'error': f'Unsupported provider_type. Choose one of: {", ".join(SUPPORTED_PROVIDER_TYPES)}'}), 400

    preset = PROVIDER_PRESETS[provider_type]
    name = (data.get('name') or preset['label']).strip()[:120]
    api_key = (data.get('api_key') or '').strip()
    if preset['requires_key'] and not api_key:
        return jsonify({'error': f'api_key is required for {provider_type}.'}), 400

    base_url = (data.get('base_url') or preset['base_url'] or DEFAULT_BASE_URLS.get(provider_type, '')).strip()
    fast_model = (data.get('fast_model') or preset['fast_model']).strip()
    quality_model = (data.get('quality_model') or preset['quality_model']).strip()
    code_model = (data.get('code_model') or quality_model).strip()

    try:
        priority = max(1, min(999, int(data.get('priority', 100))))
    except (TypeError, ValueError):
        priority = 100
    try:
        timeout_seconds = max(5, min(180, int(data.get('timeout_seconds', 45))))
    except (TypeError, ValueError):
        timeout_seconds = 45

    extra_headers = data.get('extra_headers') if isinstance(data.get('extra_headers'), dict) else {}

    row = AIProviderConfig(
        name=name,
        provider_type=provider_type,
        scope='platform',
        institution_id=None,
        base_url=base_url,
        api_key_encrypted=encrypt_api_key(api_key) if api_key else None,
        api_key_hint=mask_api_key(api_key) if api_key else None,
        fast_model=fast_model,
        quality_model=quality_model,
        code_model=code_model,
        extra_headers=extra_headers,
        priority=priority,
        timeout_seconds=timeout_seconds,
        supports_tools=bool(data.get('supports_tools', True)),
        supports_streaming=bool(data.get('supports_streaming', True)),
        supports_json_mode=bool(data.get('supports_json_mode', True)),
        is_active=bool(data.get('is_active', True)),
        created_by=getattr(g, 'user_id', None),
    )
    db.session.add(row)
    db.session.flush()
    _audit('ai_provider_created', row.id, f'Added {provider_type} provider "{name}" (priority {priority})')
    db.session.commit()
    invalidate_provider_cache()

    return jsonify({'provider': row.to_dict(circuit_state=get_circuit_status(row.id))}), 201


@admin_ai_providers_bp.route('/ai-providers/<provider_id>', methods=['PATCH'])
@require_role('platform_admin')
def update_ai_provider(provider_id):
    row = AIProviderConfig.query.filter_by(id=provider_id, scope='platform').first()
    if not row:
        return jsonify({'error': 'AI provider configuration not found.'}), 404

    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({'error': 'Request body must be a JSON object.'}), 400

    if 'name' in data and isinstance(data['name'], str) and data['name'].strip():
        row.name = data['name'].strip()[:120]
    if 'base_url' in data and isinstance(data['base_url'], str):
        row.base_url = data['base_url'].strip()
    if 'fast_model' in data and isinstance(data['fast_model'], str) and data['fast_model'].strip():
        row.fast_model = data['fast_model'].strip()
    if 'quality_model' in data and isinstance(data['quality_model'], str) and data['quality_model'].strip():
        row.quality_model = data['quality_model'].strip()
    if 'code_model' in data and isinstance(data['code_model'], str):
        row.code_model = data['code_model'].strip() or row.quality_model
    if 'api_key' in data and isinstance(data['api_key'], str) and data['api_key'].strip():
        raw_key = data['api_key'].strip()
        row.api_key_encrypted = encrypt_api_key(raw_key)
        row.api_key_hint = mask_api_key(raw_key)
    if 'extra_headers' in data and isinstance(data['extra_headers'], dict):
        row.extra_headers = data['extra_headers']
    if 'priority' in data:
        try:
            row.priority = max(1, min(999, int(data['priority'])))
        except (TypeError, ValueError):
            pass
    if 'timeout_seconds' in data:
        try:
            row.timeout_seconds = max(5, min(180, int(data['timeout_seconds'])))
        except (TypeError, ValueError):
            pass
    for bfield in ('supports_tools', 'supports_streaming', 'supports_json_mode', 'is_active'):
        if bfield in data:
            setattr(row, bfield, bool(data[bfield]))

    _audit('ai_provider_updated', row.id, f'Updated {row.provider_type} provider "{row.name}"')
    db.session.commit()
    invalidate_provider_cache()
    reset_circuit(row.id)

    return jsonify({'provider': row.to_dict(circuit_state=get_circuit_status(row.id))}), 200


@admin_ai_providers_bp.route('/ai-providers/<provider_id>', methods=['DELETE'])
@require_role('platform_admin')
def delete_ai_provider(provider_id):
    row = AIProviderConfig.query.filter_by(id=provider_id, scope='platform').first()
    if not row:
        return jsonify({'error': 'AI provider configuration not found.'}), 404
    name = row.name
    ptype = row.provider_type
    db.session.delete(row)
    _audit('ai_provider_deleted', provider_id, f'Deleted {ptype} provider "{name}"', severity='high')
    db.session.commit()
    invalidate_provider_cache()
    reset_circuit(provider_id)
    return jsonify({'success': True, 'deleted_id': provider_id}), 200


@admin_ai_providers_bp.route('/ai-providers/<provider_id>/test', methods=['POST'])
@require_role('platform_admin')
def test_saved_ai_provider(provider_id):
    row = AIProviderConfig.query.filter_by(id=provider_id, scope='platform').first()
    if not row:
        return jsonify({'error': 'AI provider configuration not found.'}), 404

    spec = ProviderConfigSpec(
        id=row.id,
        name=row.name,
        provider_type=row.provider_type,
        api_key=decrypt_api_key(row.api_key_encrypted or ''),
        base_url=row.base_url or '',
        fast_model=row.fast_model,
        quality_model=row.quality_model,
        code_model=row.code_model or row.quality_model,
        extra_headers=row.extra_headers or {},
        priority=row.priority,
        timeout_seconds=min(row.timeout_seconds or 20, 20),
    )
    result = test_provider_spec(spec)
    row.last_tested_at = datetime.utcnow()
    row.last_test_status = 'ok' if result.get('ok') else 'error'
    row.last_test_error = None if result.get('ok') else result.get('error')
    row.last_test_latency_ms = result.get('latency_ms')
    db.session.commit()
    invalidate_provider_cache()

    return jsonify({
        'result': result,
        'provider': row.to_dict(circuit_state=get_circuit_status(row.id)),
    }), 200


@admin_ai_providers_bp.route('/ai-providers/test-draft', methods=['POST'])
@require_role('platform_admin')
def test_draft_ai_provider():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({'error': 'Request body must be a JSON object.'}), 400

    provider_type = (data.get('provider_type') or '').strip().lower()
    if provider_type not in SUPPORTED_PROVIDER_TYPES:
        return jsonify({'error': f'Unsupported provider_type: {provider_type}'}), 400

    preset = PROVIDER_PRESETS[provider_type]
    spec = ProviderConfigSpec(
        id='draft-test',
        name=(data.get('name') or preset['label']).strip(),
        provider_type=provider_type,
        api_key=(data.get('api_key') or '').strip(),
        base_url=(data.get('base_url') or preset['base_url']).strip(),
        fast_model=(data.get('fast_model') or preset['fast_model']).strip(),
        quality_model=(data.get('quality_model') or preset['quality_model']).strip(),
        extra_headers=data.get('extra_headers') if isinstance(data.get('extra_headers'), dict) else {},
        timeout_seconds=20,
    )
    result = test_provider_spec(spec)
    return jsonify({'result': result}), 200


@admin_ai_providers_bp.route('/ai-providers/<provider_id>/reset-circuit', methods=['POST'])
@require_role('platform_admin')
def reset_ai_provider_circuit(provider_id):
    reset_circuit(provider_id)
    return jsonify({
        'success': True,
        'circuit_state': get_circuit_status(provider_id),
    }), 200

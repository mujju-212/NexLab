"""
Symmetric Fernet encryption for stored LLM provider API keys.
Uses AI_KEY_ENCRYPTION_SECRET (or AI_ENCRYPTION_KEY) with salted PBKDF2HMAC
key derivation and optional MultiFernet rotation via AI_ENCRYPTION_PREVIOUS_KEYS.
In production / non-dev/test environments, raises RuntimeError if no strong
encryption key or SECRET_KEY is configured.
"""
import base64
import hashlib
import logging
import os

from cryptography.fernet import Fernet, InvalidToken, MultiFernet
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC

log = logging.getLogger(__name__)

_DEFAULT_FALLBACK_SECRET = 'nexlab-dev-ai-key-fallback-secret'
_WEAK_SECRETS = frozenset({'', _DEFAULT_FALLBACK_SECRET, 'dev-secret-key', 'change-me', 'secret'})
_DEFAULT_APP_SALT = b'nexlab-ai-provider-key-salt-v1'
_PBKDF2_ITERATIONS = 100_000


def _get_app_salt() -> bytes:
    env_salt = os.environ.get('AI_KEY_ENCRYPTION_SALT', '').strip()
    if env_salt:
        return env_salt.encode('utf-8')
    return _DEFAULT_APP_SALT


def _derive_fernet_key(secret: str) -> bytes:
    """Derive a 32-byte URL-safe base64 Fernet key using salted PBKDF2HMAC-SHA256."""
    kdf = PBKDF2HMAC(
        algorithm=hashes.SHA256(),
        length=32,
        salt=_get_app_salt(),
        iterations=_PBKDF2_ITERATIONS,
    )
    return base64.urlsafe_b64encode(kdf.derive(secret.encode('utf-8')))


def _derive_legacy_fernet_key(secret: str) -> bytes:
    """Legacy unsalted SHA-256 derivation kept strictly for decrypt-only migration."""
    digest = hashlib.sha256(secret.encode('utf-8')).digest()
    return base64.urlsafe_b64encode(digest)


def _is_dev_or_test_env() -> bool:
    """Return True only when the runtime is explicitly configured for dev or test."""
    for var in ('APP_ENV', 'FLASK_ENV', 'ENVIRONMENT'):
        val = os.environ.get(var, '').strip().lower()
        if val:
            if val in ('development', 'dev', 'test', 'testing', 'local'):
                return True
            if val in ('production', 'prod', 'staging'):
                return False

    try:
        from flask import current_app
        if current_app.config.get('TESTING') or current_app.config.get('DEBUG'):
            return True
    except Exception:
        pass

    if os.environ.get('TESTING', '').strip().lower() in ('1', 'true', 'yes'):
        return True
    if os.environ.get('FLASK_DEBUG', '').strip().lower() in ('1', 'true', 'yes'):
        return True

    return False


def _secret_to_fernet(raw_secret: str) -> Fernet:
    """Convert a raw Fernet key or arbitrary secret string into a Fernet instance."""
    candidate = raw_secret.strip()
    try:
        return Fernet(candidate.encode('utf-8'))
    except Exception:
        return Fernet(_derive_fernet_key(candidate))


def _resolve_primary_secret() -> tuple[str, bool]:
    """Return (secret, is_explicit_key). Raises RuntimeError in non-dev/test if missing/weak."""
    explicit = (
        os.environ.get('AI_KEY_ENCRYPTION_SECRET', '').strip()
        or os.environ.get('AI_ENCRYPTION_KEY', '').strip()
    )
    if explicit:
        return explicit, True

    secret = None
    try:
        from flask import current_app
        secret = current_app.config.get('SECRET_KEY')
    except Exception:
        secret = None
    secret = secret or os.environ.get('SECRET_KEY')
    secret_str = str(secret).strip() if secret else ''

    if secret_str and secret_str not in _WEAK_SECRETS:
        return secret_str, False

    if not _is_dev_or_test_env():
        raise RuntimeError(
            'Refusing to use fallback AI encryption key outside development/testing. '
            'Set AI_KEY_ENCRYPTION_SECRET (or AI_ENCRYPTION_KEY / strong SECRET_KEY).'
        )

    return _DEFAULT_FALLBACK_SECRET, False


def _get_fernet() -> MultiFernet:
    primary_secret, _is_explicit = _resolve_primary_secret()
    fernets: list[Fernet] = [_secret_to_fernet(primary_secret)]

    # Key rotation support: comma-separated previous keys (decrypt-only)
    prev_raw = os.environ.get('AI_ENCRYPTION_PREVIOUS_KEYS', '').strip()
    if prev_raw:
        for item in prev_raw.split(','):
            k = item.strip()
            if k:
                fernets.append(_secret_to_fernet(k))

    # Backward-compatible decrypt-only fallback for ciphertexts encrypted with legacy SHA-256
    try:
        legacy_f = Fernet(_derive_legacy_fernet_key(primary_secret))
        fernets.append(legacy_f)
    except Exception:
        pass

    return MultiFernet(fernets)


def encrypt_api_key(plaintext: str) -> str:
    if not plaintext:
        return ''
    token = _get_fernet().encrypt(plaintext.strip().encode('utf-8'))
    return token.decode('utf-8')


def decrypt_api_key(ciphertext: str) -> str:
    if not ciphertext:
        return ''
    try:
        return _get_fernet().decrypt(ciphertext.encode('utf-8')).decode('utf-8')
    except InvalidToken:
        log.error('[ai.crypto] Failed to decrypt API key: InvalidToken (key mismatch or corrupted ciphertext).')
        return ''
    except (ValueError, TypeError) as exc:
        log.error('[ai.crypto] Failed to decrypt API key: %s', exc)
        return ''


def mask_api_key(plaintext: str) -> str:
    s = (plaintext or '').strip()
    if not s:
        return ''
    if len(s) <= 8:
        return '•' * len(s)
    prefix = s[:4]
    suffix = s[-4:]
    return f'{prefix}••••{suffix}'


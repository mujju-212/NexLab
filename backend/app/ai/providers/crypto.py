"""
Symmetric Fernet encryption for stored LLM provider API keys.
Uses AI_KEY_ENCRYPTION_SECRET if set, otherwise deterministically derives a
32-byte Fernet key from Flask's SECRET_KEY so dev/test environments work
seamlessly without extra setup.
"""
import base64
import hashlib
import os
from cryptography.fernet import Fernet, InvalidToken


def _derive_fernet_key(secret: str) -> bytes:
    digest = hashlib.sha256(secret.encode('utf-8')).digest()
    return base64.urlsafe_b64encode(digest)


def _get_fernet() -> Fernet:
    explicit = os.environ.get('AI_KEY_ENCRYPTION_SECRET', '').strip()
    if explicit:
        try:
            return Fernet(explicit.encode('utf-8'))
        except Exception:
            return Fernet(_derive_fernet_key(explicit))

    secret = None
    try:
        from flask import current_app
        secret = current_app.config.get('SECRET_KEY')
    except Exception:
        secret = None
    secret = secret or os.environ.get('SECRET_KEY') or 'nexlab-dev-ai-key-fallback-secret'
    return Fernet(_derive_fernet_key(str(secret)))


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
    except (InvalidToken, ValueError, TypeError):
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

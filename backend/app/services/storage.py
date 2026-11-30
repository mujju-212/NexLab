"""
app/services/storage.py — pluggable file storage facade (local | cloudinary | gdrive).

Callers (certificates, exports, generated docs, uploads) use:

    from app.services.storage import store_bytes, store_file
    result = store_file('/path/cert.pdf', 'certificates/cert_123.pdf')
    # -> {'backend': 'gdrive', 'url': 'https://drive.google.com/...?', 'key': ...}

Selection: env STORAGE_BACKEND = local (default) | cloudinary | gdrive.
If the chosen cloud backend is unconfigured or errors, the local copy is
always written first and returned as a graceful fallback — nothing 500s.
"""
import datetime
import hashlib
import hmac
import json
import logging
import mimetypes
import os
import re
import time
from pathlib import Path
from urllib.parse import quote, urlparse

import requests

logger = logging.getLogger(__name__)

_CLOUD_NAME_RE = re.compile(r'^[a-zA-Z0-9_-]+$')

UPLOAD_ROOT = Path(os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'uploads')).resolve()

_gdrive_cache = {'access_token': None, 'expires_at': 0}


def _is_production() -> bool:
    return (os.environ.get('FLASK_ENV') or '').strip().lower() == 'production'


def _validate_s3_endpoint(endpoint: str) -> bool:
    parsed = urlparse(endpoint)
    if parsed.scheme == 'https' and parsed.hostname:
        return True
    if not _is_production() and parsed.scheme == 'http' and parsed.hostname in ('localhost', '127.0.0.1'):
        return True
    return False


# ── local (always runs — fallback + default) ────────────────────────────────

def _validate_storage_key(key: str) -> str:
    if not isinstance(key, str) or not key or '\x00' in key or '\\' in key:
        raise ValueError('invalid storage key')
    if key.startswith('/'):
        raise ValueError('storage key must be relative')
    parts = key.split('/')
    if any(part in ('', '.', '..') for part in parts):
        raise ValueError('storage key contains invalid path segment')
    return key


def _local_save(key: str, data: bytes) -> str:
    key = _validate_storage_key(key)
    path = (UPLOAD_ROOT / key).resolve()
    try:
        inside = os.path.commonpath((str(UPLOAD_ROOT), str(path))) == str(UPLOAD_ROOT)
    except ValueError:
        inside = False
    if not inside or path == UPLOAD_ROOT:
        raise ValueError('storage key escapes uploads root')
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return str(path)


# ── Cloudinary (signed REST upload — no SDK dependency) ─────────────────────

def _cloudinary_save(key: str, data: bytes, content_type: str) -> dict | None:
    cloud = (os.environ.get('CLOUDINARY_CLOUD_NAME') or '').strip()
    api_key = os.environ.get('CLOUDINARY_API_KEY', '')
    api_secret = os.environ.get('CLOUDINARY_API_SECRET', '')
    if not (cloud and api_key and api_secret):
        return None
    if not _CLOUD_NAME_RE.match(cloud):
        logger.warning('[storage] invalid CLOUDINARY_CLOUD_NAME format')
        return None
    key = _validate_storage_key(key)
    public_id = f"nexlab/{os.path.splitext(key)[0]}"
    timestamp = str(int(time.time()))
    # signature = sha1(sorted params + api_secret)
    to_sign = f"public_id={public_id}&timestamp={timestamp}{api_secret}"
    signature = hashlib.sha1(to_sign.encode()).hexdigest()
    try:
        resp = requests.post(
            f'https://api.cloudinary.com/v1_1/{cloud}/auto/upload',
            data={'public_id': public_id, 'timestamp': timestamp,
                  'api_key': api_key, 'signature': signature},
            files={'file': (os.path.basename(key), data, content_type)},
            timeout=60,
            allow_redirects=False,
        )
        if resp.status_code >= 300:
            logger.warning('[storage] cloudinary HTTP %s', resp.status_code)
            return None
        j = resp.json()
        return {'url': j.get('secure_url'), 'public_id': j.get('public_id')}
    except Exception as exc:
        logger.warning('[storage] cloudinary failed: %s', exc)
        return None


# ── Google Drive (OAuth2 refresh-token, drive.file scope) ───────────────────

def _gdrive_access_token() -> str | None:
    if _gdrive_cache['access_token'] and _gdrive_cache['expires_at'] > time.time() + 60:
        return _gdrive_cache['access_token']
    client_id = os.environ.get('GDRIVE_CLIENT_ID', '')
    client_secret = os.environ.get('GDRIVE_CLIENT_SECRET', '')
    refresh = os.environ.get('GDRIVE_REFRESH_TOKEN', '')
    if not (client_id and client_secret and refresh):
        return None
    try:
        resp = requests.post('https://oauth2.googleapis.com/token', data={
            'client_id': client_id, 'client_secret': client_secret,
            'refresh_token': refresh, 'grant_type': 'refresh_token',
        }, timeout=30, allow_redirects=False)
        if resp.status_code != 200:
            logger.warning('[storage] gdrive token HTTP %s', resp.status_code)
            return None
        tok = resp.json().get('access_token')
        _gdrive_cache['access_token'] = tok
        _gdrive_cache['expires_at'] = time.time() + 3500
        return tok
    except Exception as exc:
        logger.warning('[storage] gdrive token refresh failed: %s', exc)
        return None


def _gdrive_save(key: str, data: bytes, content_type: str) -> dict | None:
    token = _gdrive_access_token()
    if not token:
        return None
    folder_id = os.environ.get('GDRIVE_FOLDER_ID', '')   # optional parent folder
    try:
        meta = {'name': os.path.basename(key)}
        if folder_id:
            meta['parents'] = [folder_id]
        resp = requests.post(
            'https://www.googleapis.com/upload/drive/v3/files'
            '?uploadType=multipart&fields=id,webViewLink,size',
            headers={'Authorization': f'Bearer {token}'},
            files={'data': (None, json.dumps(meta), 'application/json; charset=UTF-8'),
                   'file': (os.path.basename(key), data, content_type)},
            timeout=120,
            allow_redirects=False,
        )
        if resp.status_code not in (200, 201):
            logger.warning('[storage] gdrive upload HTTP %s: %s',
                           resp.status_code, resp.text[:120])
            return None
        j = resp.json()
        return {'file_id': j.get('id'), 'url': j.get('webViewLink')}
    except Exception as exc:
        logger.warning('[storage] gdrive upload failed: %s', exc)
        return None


# ── facade ──────────────────────────────────────────────────────────────────



# ── S3 / Cloudflare R2 (pure AWS SigV4 REST — zero SDK dependency) ──────────

def _sigv4_sign(key: bytes, msg: str) -> bytes:
    return hmac.new(key, msg.encode('utf-8'), hashlib.sha256).digest()


def _sigv4_signing_key(secret_key: str, date_stamp: str, region: str, service: str = 's3') -> bytes:
    k_date = _sigv4_sign(('AWS4' + secret_key).encode('utf-8'), date_stamp)
    k_region = _sigv4_sign(k_date, region)
    k_service = _sigv4_sign(k_region, service)
    return _sigv4_sign(k_service, 'aws4_request')


def _s3_config() -> dict | None:
    bucket = (os.environ.get('S3_BUCKET') or '').strip()
    access_key = (os.environ.get('S3_ACCESS_KEY_ID') or '').strip()
    secret_key = (os.environ.get('S3_SECRET_ACCESS_KEY') or '').strip()
    if not (bucket and access_key and secret_key):
        return None
    if not re.compile(r'^[a-z0-9][a-z0-9.-]{1,61}[a-z0-9]$').match(bucket):
        logger.warning('[storage] rejected invalid S3_BUCKET name format')
        return None
    region = (os.environ.get('S3_REGION') or 'auto').strip()
    endpoint = (os.environ.get('S3_ENDPOINT_URL') or f'https://s3.{region}.amazonaws.com').rstrip('/')
    if not _validate_s3_endpoint(endpoint):
        logger.warning('[storage] rejected invalid S3_ENDPOINT_URL scheme/host')
        return None
    public_base = (os.environ.get('S3_PUBLIC_BASE_URL') or '').rstrip('/')
    return {
        'bucket': bucket,
        'access_key': access_key,
        'secret_key': secret_key,
        'region': region,
        'endpoint': endpoint,
        'public_base': public_base,
    }


def _s3_save(key: str, data: bytes, content_type: str) -> dict | None:
    cfg = _s3_config()
    if not cfg:
        return None
    clean_key = _validate_storage_key(key)
    encoded_key = quote(clean_key, safe='/')
    url = f"{cfg['endpoint']}/{cfg['bucket']}/{encoded_key}"
    parsed = urlparse(url)
    host = parsed.netloc
    canonical_uri = parsed.path

    now = datetime.datetime.utcnow()
    amz_date = now.strftime('%Y%m%dT%H%M%SZ')
    date_stamp = now.strftime('%Y%m%d')
    payload_hash = hashlib.sha256(data).hexdigest()

    canonical_headers = (
        f"content-type:{content_type}\n"
        f"host:{host}\n"
        f"x-amz-content-sha256:{payload_hash}\n"
        f"x-amz-date:{amz_date}\n"
    )
    signed_headers = 'content-type;host;x-amz-content-sha256;x-amz-date'
    canonical_request = '\n'.join([
        'PUT',
        canonical_uri,
        '',
        canonical_headers,
        signed_headers,
        payload_hash,
    ])
    credential_scope = f"{date_stamp}/{cfg['region']}/s3/aws4_request"
    string_to_sign = '\n'.join([
        'AWS4-HMAC-SHA256',
        amz_date,
        credential_scope,
        hashlib.sha256(canonical_request.encode('utf-8')).hexdigest(),
    ])
    signing_key = _sigv4_signing_key(cfg['secret_key'], date_stamp, cfg['region'], 's3')
    signature = hmac.new(signing_key, string_to_sign.encode('utf-8'), hashlib.sha256).hexdigest()
    auth_header = (
        f"AWS4-HMAC-SHA256 Credential={cfg['access_key']}/{credential_scope}, "
        f"SignedHeaders={signed_headers}, Signature={signature}"
    )

    try:
        resp = requests.put(
            url,
            data=data,
            headers={
                'Content-Type': content_type,
                'x-amz-content-sha256': payload_hash,
                'x-amz-date': amz_date,
                'Authorization': auth_header,
            },
            timeout=60,
            allow_redirects=False,
        )
        if resp.status_code >= 300:
            logger.warning('[storage] s3 HTTP %s', resp.status_code)
            return None
        public_url = f"{cfg['public_base']}/{encoded_key}" if cfg['public_base'] else url
        return {'url': public_url, 'bucket': cfg['bucket'], 'key': clean_key}
    except Exception as exc:
        logger.warning('[storage] s3 upload failed: %s', exc)
        return None


def get_s3_presigned_url(key: str, expires_in: int = 900) -> str | None:
    """Generate a time-limited SigV4 presigned GET URL for private S3/R2 objects."""
    cfg = _s3_config()
    if not cfg:
        return None
    clean_key = _validate_storage_key(key)
    encoded_key = quote(clean_key, safe='/')
    base_url = f"{cfg['endpoint']}/{cfg['bucket']}/{encoded_key}"
    parsed = urlparse(base_url)
    host = parsed.netloc
    canonical_uri = parsed.path

    now = datetime.datetime.utcnow()
    amz_date = now.strftime('%Y%m%dT%H%M%SZ')
    date_stamp = now.strftime('%Y%m%d')
    credential_scope = f"{date_stamp}/{cfg['region']}/s3/aws4_request"
    credential = quote(f"{cfg['access_key']}/{credential_scope}", safe='')
    ttl = max(60, min(int(expires_in), 604800))

    canonical_qs = (
        f"X-Amz-Algorithm=AWS4-HMAC-SHA256"
        f"&X-Amz-Credential={credential}"
        f"&X-Amz-Date={amz_date}"
        f"&X-Amz-Expires={ttl}"
        f"&X-Amz-SignedHeaders=host"
    )
    canonical_request = '\n'.join([
        'GET',
        canonical_uri,
        canonical_qs,
        f"host:{host}\n",
        'host',
        'UNSIGNED-PAYLOAD',
    ])
    string_to_sign = '\n'.join([
        'AWS4-HMAC-SHA256',
        amz_date,
        credential_scope,
        hashlib.sha256(canonical_request.encode('utf-8')).hexdigest(),
    ])
    signing_key = _sigv4_signing_key(cfg['secret_key'], date_stamp, cfg['region'], 's3')
    signature = hmac.new(signing_key, string_to_sign.encode('utf-8'), hashlib.sha256).hexdigest()
    return f"{base_url}?{canonical_qs}&X-Amz-Signature={signature}"


def store_bytes(key: str, data: bytes) -> dict:
    """Write `data` under `key` (e.g. 'certificates/x.pdf'). Local always wins
    as the durable copy; the configured cloud backend is best-effort on top."""
    key = key.replace('\\', '/').lstrip('/')
    ctype = mimetypes.guess_type(key)[0] or 'application/octet-stream'
    local_path = _local_save(key, data)

    backend = os.environ.get('STORAGE_BACKEND', 'local').lower()
    cloud = None
    if backend in ('s3', 'r2'):
        cloud = _s3_save(key, data, ctype)
    elif backend == 'cloudinary':
        cloud = _cloudinary_save(key, data, ctype)
    elif backend == 'gdrive':
        cloud = _gdrive_save(key, data, ctype)
    elif backend not in ('local', ''):
        logger.warning('[storage] unknown STORAGE_BACKEND %r — using local', backend)

    return {
        'backend': 'local' if not cloud else backend,
        'key': key,
        'local_path': local_path,
        'url': (cloud or {}).get('url') or f'/api/uploads/{key}',
        'cloud': cloud,
    }


def store_file(local_path: str, key: str = None) -> dict:
    """Upload an existing file (and keep/refresh the local copy)."""
    path = Path(local_path)
    data = path.read_bytes()
    return store_bytes(key or f"files/{path.name}", data)

"""Shared icon/avatar upload helper (Cloudinary or safe local storage facade)."""
import re

IMG_OK = {'png', 'jpg', 'jpeg', 'gif', 'webp'}
MAX_ICON_BYTES = 5 * 1024 * 1024
_PRESET_ICON_RE = re.compile(r'^[a-zA-Z0-9_-]{1,64}$')


def _matches_image_magic(data: bytes, ext: str) -> bool:
    if ext == 'png':
        return data.startswith(b'\x89PNG\r\n\x1a\n')
    if ext in ('jpg', 'jpeg'):
        return data.startswith(b'\xff\xd8\xff')
    if ext == 'gif':
        return data.startswith((b'GIF87a', b'GIF89a'))
    if ext == 'webp':
        return len(data) >= 12 and data[:4] == b'RIFF' and data[8:12] == b'WEBP'
    return False


def validate_subject_icon(value) -> str:
    """Validate a subject icon identifier or custom uploaded image URL.

    Allows:
    - Preset icon keys (e.g. 'datastruct', 'cybersecurity', 'electronics_vlsi')
    - Local uploaded asset paths ('/api/uploads/...') or bundled '/subjects/...'
    - HTTPS URLs (e.g. Cloudinary)
    Rejects unsafe schemes (javascript:, data:, vbscript:), path traversal, and overly long strings.
    """
    if value is None or value == '':
        return 'datastruct'
    if not isinstance(value, str):
        raise ValueError('icon must be a string.')
    v = value.strip()
    if not v:
        return 'datastruct'
    if len(v) > 512 or any(ord(ch) < 32 for ch in v):
        raise ValueError('Invalid subject icon value.')
    if _PRESET_ICON_RE.match(v):
        return v
    if '..' in v or '\\' in v:
        raise ValueError('Invalid subject icon path.')
    if v.startswith('/api/uploads/') or v.startswith('/subjects/'):
        return v
    if v.startswith('https://') and len(v) > 10:
        return v
    raise ValueError('Subject icon must be a valid preset key or uploaded image URL.')


def upload_icon_file(file_storage, prefix='icons'):
    """Validate + upload an image via the storage facade. Returns the URL."""
    from app.services.storage import store_bytes
    name = (file_storage.filename or '')
    ext = name.rsplit('.', 1)[-1].lower() if '.' in name else ''
    if ext not in IMG_OK:
        raise ValueError(f'Only {", ".join(sorted(IMG_OK))} images are allowed.')
    data = file_storage.read(MAX_ICON_BYTES + 1)
    if len(data) > MAX_ICON_BYTES:
        raise ValueError('Image must be 5 MB or smaller.')
    if not data or not _matches_image_magic(data, ext):
        raise ValueError('Invalid or corrupted image file.')
    import time as _t
    import uuid as _u
    key = f'{prefix}/{int(_t.time())}_{_u.uuid4().hex[:8]}.{ext}'
    res = store_bytes(key, data)
    if not res.get('url'):
        raise ValueError('Upload failed — try again.')
    return res['url']

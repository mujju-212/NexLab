"""
backend/app/exec_engine/reaper.py
Background thread that sweeps orphaned nexlab containers (§12 row 15).

Containers get the label nexlab.run=1 at create time. If the app dies between
create and the finally-rm, those containers linger. The reaper inspects container
state and creation age so live, actively running containers younger than
`ttl_sec` are NEVER killed.
"""
import subprocess
import threading
import logging
from datetime import datetime, timezone

log = logging.getLogger(__name__)

_reaper_thread: threading.Thread | None = None

_TERMINAL_STATES = {'exited', 'dead', 'created'}
_TERMINAL_GRACE_SEC = 30


def _parse_docker_timestamp(ts: str) -> datetime | None:
    """Parse Docker RFC3339Nano Created timestamp into timezone-aware UTC datetime."""
    if not ts:
        return None
    cleaned = ts.strip()
    if cleaned.endswith('Z'):
        cleaned = cleaned[:-1] + '+00:00'
    # Truncate nanoseconds (>6 fractional digits) so Python's fromisoformat parses cleanly
    if '.' in cleaned:
        head, tail = cleaned.split('.', 1)
        sign_idx = max(tail.find('+'), tail.find('-'))
        if sign_idx != -1:
            frac = tail[:sign_idx][:6]
            tz_part = tail[sign_idx:]
            cleaned = f'{head}.{frac}{tz_part}'
        else:
            cleaned = f'{head}.{tail[:6]}+00:00'
    try:
        dt = datetime.fromisoformat(cleaned)
        return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def _sweep(docker_bin: str, ttl_sec: int = 300, now: datetime | None = None):
    """Inspect nexlab.run=1 containers and remove only stale terminal or expired-TTL orphans."""
    try:
        r = subprocess.run(
            [docker_bin, 'ps', '-a', '-q', '--filter', 'label=nexlab.run=1'],
            capture_output=True, timeout=15,
        )
        ids = r.stdout.decode().split()
        if not ids:
            return

        insp = subprocess.run(
            [docker_bin, 'inspect', '--format', '{{.Id}} {{.State.Status}} {{.Created}}'] + ids,
            capture_output=True, timeout=15,
        )
        if insp.returncode != 0:
            log.warning("Reaper: docker inspect failed (rc=%s); skipping removal safely.", insp.returncode)
            return

        ref_now = now or datetime.now(timezone.utc)
        to_remove = []
        for line in insp.stdout.decode().splitlines():
            parts = line.strip().split()
            if len(parts) < 3:
                continue
            cid, status, created_raw = parts[0], parts[1].lower(), parts[2]
            created_dt = _parse_docker_timestamp(created_raw)
            if created_dt is None:
                continue
            age_sec = (ref_now - created_dt).total_seconds()
            if (status in _TERMINAL_STATES and age_sec >= _TERMINAL_GRACE_SEC) or age_sec > ttl_sec:
                to_remove.append(cid)

        if to_remove:
            log.warning("Reaper: removing %d stale/orphan container(s): %s", len(to_remove), to_remove)
            subprocess.run(
                [docker_bin, 'rm', '-f'] + to_remove,
                capture_output=True, timeout=30,
            )
            log.info("Reaper: removed %d stale/orphan container(s).", len(to_remove))
    except Exception as exc:
        log.error("Reaper sweep error: %s", exc)


def init_app(app):
    """Start the reaper background thread once per app instance."""
    global _reaper_thread
    if _reaper_thread is not None and _reaper_thread.is_alive():
        return   # already running

    interval   = app.config.get('EXEC_REAPER_INTERVAL_SEC', 300)
    ttl_sec    = app.config.get('EXEC_REAPER_TTL_SEC', 300)
    docker_bin = app.config.get('DOCKER_BIN', 'docker')

    def _loop():
        event = threading.Event()
        while not event.wait(timeout=interval):
            _sweep(docker_bin, ttl_sec=ttl_sec)

    _reaper_thread = threading.Thread(target=_loop, name='nexlab-reaper', daemon=True)
    _reaper_thread.start()
    log.info("Reaper started (interval=%ds, ttl=%ds, docker=%s).", interval, ttl_sec, docker_bin)

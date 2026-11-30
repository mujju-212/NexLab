"""
backend/app/exec_engine/runner.py
Container lifecycle using docker run with a bind-mounted work directory.

Approach: write all source files to a temp dir on the host, then bind-mount
that dir into the container as /work. This avoids `docker cp` entirely and
works correctly on Docker Desktop for Windows.

Every run is one throwaway container (--rm).
The reaper exists only for the edge case where the Python process is killed
between `docker run` starting and the container exiting.
"""
import base64
import json
import os
import re
import shlex
import subprocess
import tempfile
import threading
import logging
import uuid
from pathlib import Path

from app.exec_engine.sandbox import build_flags
from app.exec_engine.specs import get as get_spec
from app.exec_engine.verdict import from_meta, internal_error

log = logging.getLogger(__name__)

_MAX_EXTRA_FILES = 16
_MAX_EXTRA_FILE_BYTES = 256 * 1024
_SAFE_PKG_RE = re.compile(r'^[A-Za-z0-9][A-Za-z0-9._-]{0,63}(?:==[A-Za-z0-9._-]+)?$')

def _sanitize_packages(pkg_list):
    safe = []
    for p in (pkg_list or []):
        token = str(p or '').strip()
        if token and _SAFE_PKG_RE.match(token):
            safe.append(token)
    return safe[:12]

def _safe_read_work_file(tmpdir_path: Path, target: Path, binary: bool = False, max_bytes: int = 5 * 1024 * 1024):
    base = tmpdir_path.resolve()
    if not target.exists() or target.is_symlink():
        return b'' if binary else ''
    resolved = target.resolve()
    if resolved != base and base not in resolved.parents:
        return b'' if binary else ''
    if not resolved.is_file() or resolved.stat().st_size > max_bytes:
        return b'' if binary else ''
    return resolved.read_bytes() if binary else resolved.read_text(encoding='utf-8', errors='replace')


# Location of wrapper.sh (same package directory)
_WRAPPER_SH = Path(__file__).parent / 'wrapper.sh'

# Per-stream output cap (bytes) — read from config on first call
_OUTPUT_CAP_BYTES = None


def _get_output_cap() -> int:
    global _OUTPUT_CAP_BYTES
    if _OUTPUT_CAP_BYTES is None:
        try:
            from flask import current_app
            _OUTPUT_CAP_BYTES = current_app.config.get('EXEC_OUTPUT_CAP_KB', 256) * 1024
        except RuntimeError:
            _OUTPUT_CAP_BYTES = 256 * 1024
    return _OUTPUT_CAP_BYTES


import re

AUTO_PACKAGE_MAP = {
    r'\bmatplotlib\b': 'matplotlib',
    r'\bpandas\b': 'pandas',
    r'\bnumpy\b': 'numpy',
    r'\bscipy\b': 'scipy',
    r'\bseaborn\b': 'seaborn',
    r'\brequests\b': 'requests',
    r'\bsklearn\b': 'scikit-learn',
    r'\bsympy\b': 'sympy',
    r'\bbs4\b|\bbeautifulsoup4\b': 'beautifulsoup4',
    r'\bPIL\b': 'Pillow',
    r'\bcv2\b': 'opencv-python',
}

def detect_packages(code: str, language: str, explicit_packages: list | str | None = None) -> list[str]:
    pkgs = []
    if explicit_packages:
        if isinstance(explicit_packages, str):
            raw = [p.strip() for p in explicit_packages.replace(',', ' ').split() if p.strip()]
        elif isinstance(explicit_packages, list):
            raw = [str(p).strip() for p in explicit_packages if str(p).strip()]
        else:
            raw = []
        for p in raw:
            if p not in pkgs:
                pkgs.append(p)

    if language == 'python':
        for pattern, pkg in AUTO_PACKAGE_MAP.items():
            if pkg not in pkgs and re.search(pattern, code):
                pkgs.append(pkg)

    return pkgs


_MAX_IMAGES = 10
_ALLOWED_IMAGE_EXTS = ('.png', '.jpg', '.jpeg', '.webp')
_ENV_LIMIT_CACHE: dict[str, tuple[float, dict | None]] = {}
_ENV_LIMIT_CACHE_LOCK = threading.Lock()
_ENV_LIMIT_CACHE_TTL_SEC = 30.0


def invalidate_env_limit_cache(env_id: str | None = None) -> None:
    """Clear cached EnvironmentProfile runtime limits (single env_id or all)."""
    with _ENV_LIMIT_CACHE_LOCK:
        if env_id:
            suffix = f":{env_id}"
            for k in [k for k in _ENV_LIMIT_CACHE if k == str(env_id) or k.endswith(suffix)]:
                _ENV_LIMIT_CACHE.pop(k, None)
        else:
            _ENV_LIMIT_CACHE.clear()


def _get_env_limits(language: str, spec: dict, institution_id: str | None = None) -> dict:
    """Return cached EnvironmentProfile overrides for (institution_id, language/env_id) (30s TTL)."""
    import time as _time
    raw_key = str(language or spec.get('id') or '')
    inst_scope = str(institution_id) if institution_id else ''
    cache_key = f"{inst_scope}:{raw_key}"
    now = _time.monotonic()
    with _ENV_LIMIT_CACHE_LOCK:
        entry = _ENV_LIMIT_CACHE.get(cache_key)
        if entry and entry[0] > now:
            return entry[1] or {}

    limits: dict = {}
    try:
        from app.models.subject import EnvironmentProfile
        q = EnvironmentProfile.query.filter(
            (EnvironmentProfile.id == raw_key) | (EnvironmentProfile.name == raw_key)
        )
        if institution_id:
            q = q.filter(
                (EnvironmentProfile.institution_id == institution_id)
                | (EnvironmentProfile.institution_id.is_(None))
            ).order_by(EnvironmentProfile.institution_id.is_(None))
        else:
            q = q.filter(EnvironmentProfile.institution_id.is_(None))
        profile = q.first()
        if profile:
            if getattr(profile, 'memory_mb', None) is not None:
                limits['memory_mb'] = int(profile.memory_mb)
            if getattr(profile, 'cpu_limit', None) is not None:
                limits['cpu_limit'] = float(profile.cpu_limit)
            if getattr(profile, 'pids_limit', None) is not None:
                limits['pids_limit'] = int(profile.pids_limit)
            if getattr(profile, 'timeout_sec', None) is not None:
                limits['timeout_sec'] = int(profile.timeout_sec)
            if getattr(profile, 'compile_timeout_sec', None) is not None:
                limits['compile_timeout_sec'] = int(profile.compile_timeout_sec)
    except Exception:
        limits = {}

    with _ENV_LIMIT_CACHE_LOCK:
        _ENV_LIMIT_CACHE[cache_key] = (now + _ENV_LIMIT_CACHE_TTL_SEC, limits)
    return limits


def run(code: str, language: str, stdin: str = '', packages: list | str | None = None,
        extra_files: dict | None = None, institution_id: str | None = None) -> dict:
    """
    Execute `code` in the language's Docker container.

    Returns a result dict combining the verdict fields from verdict.from_meta()
    (status_id / status / success / is_compile_error / …) with the captured
    stdout, stderr, compile_output, time_ms, compile_ms, memory_kb, truncated,
    engine and image. This is the single result shape the whole app consumes.
    """
    spec = get_spec(language)
    if not spec:
        return internal_error(f"Unsupported language for Docker engine: {language}") | _empty_io()

    if spec['engine'] == 'browser':
        return internal_error("Browser languages are rendered client-side.") | _empty_io()

    if institution_id is None:
        try:
            from flask import g as _g
            institution_id = getattr(_g, 'institution_id', None)
        except RuntimeError:
            institution_id = None

    from app.exec_engine.availability import local_fallback_enabled
    try:
        from flask import current_app as _ca
        _docker_on = bool(_ca.config.get('DOCKER_RUNNER_ENABLED', False))
        _local_timeout = int(_ca.config.get('EXEC_RUN_TIMEOUT_SEC', 4))
    except RuntimeError:
        _docker_on = False
        _local_timeout = 4
    if not _docker_on and local_fallback_enabled():
        return _run_local_fallback(code, spec, stdin, _local_timeout, extra_files=extra_files)

    env_limits = _get_env_limits(language, spec, institution_id=institution_id)
    try:
        from flask import current_app
        cfg = current_app.config
        docker_bin      = cfg.get('DOCKER_BIN', 'docker')
        # Compile-heavy toolchains (kotlinc, dotnet build) need far more RAM to
        # COMPILE than to run — a spec can raise the whole-container cap via
        # 'memory_mb'. Simple/interpreted languages keep the tight default.
        memory_mb       = env_limits.get('memory_mb') or spec.get('memory_mb') or cfg.get('EXEC_MEMORY_MB', 256)
        compile_timeout = env_limits.get('compile_timeout_sec') or spec['compile_timeout'] or cfg.get('EXEC_COMPILE_TIMEOUT_SEC', 10)
        run_timeout     = env_limits.get('timeout_sec') or cfg.get('EXEC_RUN_TIMEOUT_SEC', 5)
        cpus            = env_limits.get('cpu_limit') or spec.get('cpu_limit', 1.0)
        pids_limit      = env_limits.get('pids_limit') or spec.get('pids_limit', 64)
    except RuntimeError:
        docker_bin      = 'docker'
        memory_mb       = env_limits.get('memory_mb') or spec.get('memory_mb') or 256
        compile_timeout = env_limits.get('compile_timeout_sec') or spec['compile_timeout'] or 10
        run_timeout     = env_limits.get('timeout_sec') or 5
        cpus            = env_limits.get('cpu_limit') or spec.get('cpu_limit', 1.0)
        pids_limit      = env_limits.get('pids_limit') or spec.get('pids_limit', 64)

    pkg_list = detect_packages(code, language, packages)
    compile_cmd = spec['compile_cmd'] or ''
    allow_network = False

    PREINSTALLED_PKGS = {'matplotlib', 'numpy', 'pandas', 'scipy', 'requests', 'pillow', 'w1thermsensor'}
    pkg_list = _sanitize_packages(pkg_list)
    # Runtime network package installs (pip/npm) are disabled to enforce --network none.
    # Only packages pre-baked into the immutable container image are available.
    allow_network = False

    # Hard deadline = compile + run + 3 s grace
    hard_deadline = compile_timeout + run_timeout + 3

    with tempfile.TemporaryDirectory(prefix='nexlab_run_') as tmpdir:
        tmpdir_path = Path(tmpdir)

        # Restrict host staging dir to owner-only (0o700); container uid is mapped safely below.
        try:
            os.chmod(tmpdir, 0o700)
        except OSError:
            pass

        container_id = None
        try:
            # Write extra dataset/workspace files (e.g. CSVs, JSON, helper scripts) into /work
            if extra_files and isinstance(extra_files, dict):
                base_dir = tmpdir_path.resolve()
                written_extra = 0
                for fname, content in extra_files.items():
                    if written_extra >= 32:
                        break
                    if not isinstance(fname, str) or not fname.strip() or fname in ('main', spec['filename']):
                        continue
                    if Path(fname).is_absolute() or '..' in Path(fname).parts:
                        raise _DockerError("Invalid extra_files path.")
                    extra_path = (base_dir / fname).resolve()
                    if extra_path == base_dir or base_dir not in extra_path.parents:
                        raise _DockerError("Invalid extra_files path.")
                    extra_path.parent.mkdir(parents=True, exist_ok=True)
                    raw = content if isinstance(content, bytes) else str(content or '').encode('utf-8')
                    if len(raw) > 2 * 1024 * 1024:
                        raise _DockerError("extra_files entry exceeds 2 MB limit.")
                    extra_path.write_bytes(raw)
                    written_extra += 1

            # Write source, stdin, wrapper into the temp dir
            code_to_write = code
            if language == 'python' and ('matplotlib' in code or 'matplotlib' in pkg_list):
                mpl_hook = (
                    "import matplotlib\n"
                    "matplotlib.use('Agg')\n"
                    "import matplotlib.pyplot as plt\n"
                    "_orig_show = plt.show\n"
                    "def _auto_show(*args, **kwargs):\n"
                    "    try:\n"
                    "        plt.savefig('matplotlib_auto_plot.png', bbox_inches='tight')\n"
                    "    except Exception:\n"
                    "        pass\n"
                    "    return _orig_show(*args, **kwargs)\n"
                    "plt.show = _auto_show\n"
                )
                code_to_write = mpl_hook + "\n" + code

            (tmpdir_path / spec['filename']).write_text(code_to_write, encoding='utf-8')
            (tmpdir_path / 'stdin.txt').write_text(stdin or '', encoding='utf-8')

            # wrapper.sh — normalise to Unix line endings
            wrapper_bytes = _WRAPPER_SH.read_bytes().replace(b'\r\n', b'\n')
            (tmpdir_path / 'wrapper.sh').write_bytes(wrapper_bytes)

            # Build env vars for the wrapper (COMPILE_CMD, RUN_CMD, timeouts)
            env = {}
            if language == 'python':
                env['MPLBACKEND'] = 'Agg'
            if compile_cmd:
                env['COMPILE_CMD'] = compile_cmd
            env['RUN_CMD'] = spec['run_cmd']
            # Per-phase timeouts enforced INSIDE the container by wrapper.sh's
            # `timeout` calls, so EXEC_RUN_TIMEOUT_SEC is a real wall-clock cap
            # (not just the host-side backstop). Values are whole seconds.
            env['RUN_TIMEOUT'] = str(run_timeout)
            env['COMPILE_TIMEOUT'] = str(compile_timeout)
            # Per-language env overrides (e.g. C# needs HOME=/tmp). Applied last so
            # a spec can override the sandbox default HOME=/work.
            env.update(spec.get('env_extra') or {})

            # Align container uid with 0o700 staging dir without ever running as root inside container.
            host_uid = os.getuid() if hasattr(os, 'getuid') else 65534
            host_gid = os.getgid() if hasattr(os, 'getgid') else 65534
            if host_uid == 0:
                container_user = '65534:65534'
                try:
                    os.chown(tmpdir, 65534, 65534)
                    for root_d, dirs, files in os.walk(tmpdir):
                        for dname in dirs:
                            os.chown(os.path.join(root_d, dname), 65534, 65534)
                        for fname_w in files:
                            os.chown(os.path.join(root_d, fname_w), 65534, 65534)
                except OSError:
                    pass
            else:
                container_user = f'{host_uid}:{host_gid}'

            # Get security flags. Network is unconditionally disabled (--network none).
            fsize_bytes = spec.get('fsize_bytes', 8388608)
            flags = build_flags(spec['image'], memory_mb, env,
                                 tmpfs=spec.get('tmpfs'),
                                 fsize_bytes=fsize_bytes,
                                 allow_network=False,
                                 cpus=cpus,
                                 pids_limit=pids_limit,
                                 user=container_user)

            # Bind-mount only the isolated per-run temp dir as /work (no shared /pip_cache).
            host_path = str(tmpdir_path).replace('\\', '/')
            volume_flag = ['-v', f'{host_path}:/work']

            # Unique container name so we can kill THIS run on host-deadline without
            # touching another student's container (the old label lookup grabbed the
            # first nexlab container, which under load could be someone else's).
            container_name = f"nexlab_{uuid.uuid4().hex[:16]}"

            # --rm means Docker removes the container on exit — cleaner than manual rm
            # We still label it nexlab.run=1 so the reaper catches any orphans
            run_flags = ['run', '--rm', '--name', container_name] + volume_flag + flags

            stdout_buf, stderr_buf, timed_out, container_id, docker_rc = _docker_run(
                docker_bin, run_flags, spec['image'], hard_deadline, container_name
            )

            # Timeout detection has two sources:
            #  1. wrapper.sh's own `timeout` fired and wrote /work/timeout.txt
            #     (the normal case — container exits cleanly, host never waits).
            #  2. the host `hard_deadline` backstop fired (`timed_out`), e.g. the
            #     container hung before wrapper could self-limit.
            # Either way we surface a timeout; timeout.txt also tells us the phase.
            timeout_phase = 'run'
            timeout_file = tmpdir_path / 'timeout.txt'
            container_timed_out = timeout_file.exists() and not timeout_file.is_symlink()
            if container_timed_out:
                timeout_phase = _safe_read_work_file(tmpdir_path, timeout_file, binary=False, max_bytes=64 * 1024).strip() or 'run'
            elif timed_out:
                phase_file = tmpdir_path / 'phase.txt'
                if phase_file.exists() and not phase_file.is_symlink():
                    timeout_phase = _safe_read_work_file(tmpdir_path, phase_file, binary=False, max_bytes=64 * 1024).strip() or 'run'

            effective_timeout = timed_out or container_timed_out

            # Read meta.json written by wrapper.sh
            meta = None
            meta_file = tmpdir_path / 'meta.json'
            if meta_file.exists() and not meta_file.is_symlink():
                try:
                    raw_meta = _safe_read_work_file(tmpdir_path, meta_file, binary=False, max_bytes=64 * 1024)
                    if raw_meta and raw_meta.strip():
                        parsed_meta = json.loads(raw_meta)
                        if isinstance(parsed_meta, dict) and parsed_meta:
                            meta = parsed_meta
                except Exception:
                    meta = None

            if not effective_timeout and meta is None:
                err_tail = _decode_truncate(stderr_buf, 512).strip()
                if docker_rc not in (0, None):
                    raise _DockerError(f"docker run failed (rc={docker_rc}): {err_tail or 'no metadata produced'}")
                raise _DockerError("Execution engine produced missing or corrupt meta.json.")

            meta_dict = meta or {}

            # OOMKilled — only inspectable if container still exists (--rm removes
            # it), so we can't `docker inspect`. wrapper.sh distinguishes OOM from
            # a real timeout by elapsed time, so a 137 run_exit WITHOUT timeout.txt
            # means the kernel OOM-killed the program. verdict.py maps that to a
            # clearer "memory limit exceeded" message instead of a bare exit code.
            oom_killed = False
            try:
                if not effective_timeout and int(meta_dict.get('run_exit', 0)) == 137:
                    oom_killed = True
            except (TypeError, ValueError):
                pass

            # Read compile output
            compile_out = _safe_read_work_file(tmpdir_path, tmpdir_path / 'compile.txt', binary=False, max_bytes=256 * 1024)

            verdict = from_meta(meta_dict, oom_killed=oom_killed,
                                 timed_out=effective_timeout, timeout_phase=timeout_phase,
                                 memory_mb=memory_mb)

            cap       = _get_output_cap()
            stdout    = _decode_truncate(stdout_buf, cap)
            stderr    = _decode_truncate(stderr_buf, cap)
            truncated = (len(stdout_buf) > cap or len(stderr_buf) > cap)

            # Collect any generated raster image files (reject SVG to avoid XSS data URIs; cap count)
            images = []
            try:
                for img_path in sorted(tmpdir_path.glob('*')):
                    if len(images) >= _MAX_IMAGES:
                        break
                    ext_lower = img_path.suffix.lower()
                    if not img_path.is_symlink() and img_path.is_file() and ext_lower in _ALLOWED_IMAGE_EXTS:
                        raw_img = _safe_read_work_file(tmpdir_path, img_path, binary=True, max_bytes=5 * 1024 * 1024)
                        if raw_img:
                            ext = ext_lower.lstrip('.')
                            mime = 'image/jpeg' if ext in ('jpg', 'jpeg') else f'image/{ext}'
                            b64 = base64.b64encode(raw_img).decode('ascii')
                            images.append(f"data:{mime};base64,{b64}")
            except Exception as exc:
                log.warning("Failed to collect generated images: %s", exc)

            return verdict | {
                'stdout':          stdout,
                'stderr':          stderr,
                'compile_output':  compile_out,
                'images':          images,
                'time_ms':         int(meta_dict.get('run_ms', 0) or 0),
                'compile_ms':      int(meta_dict.get('compile_ms', 0) or 0),
                'memory_kb':       _peak_kb(meta_dict.get('peak_bytes')),
                'truncated':       truncated,
                'engine':          'docker',
                'image':           spec['image'],
            }

        except _DockerError as exc:
            log.error("Docker engine error for %s: %s", language, exc)
            try:
                from app.services.incidents import report_incident
                report_incident(
                    source='docker_runner',
                    severity='high',
                    title=f'Docker runner error ({language})',
                    detail=str(exc),
                    fingerprint=f'docker_runner:error:{language}',
                    metadata={'language': language, 'image': spec.get('image')},
                )
            except Exception:
                pass
            return internal_error(str(exc)) | _empty_io()

        finally:
            # --rm containers clean themselves. If container_id is set, it was
            # a Popen that was killed (timeout) — try to force-remove it.
            if container_id:
                try:
                    subprocess.run([docker_bin, 'rm', '-f', container_id],
                                   capture_output=True, timeout=10)
                except Exception:
                    pass


# ── Internals ─────────────────────────────────────────────────────────────────

class _DockerError(RuntimeError):
    pass


def _docker(docker_bin: str, args: list[str], timeout: int) -> str:
    """Run a docker sub-command synchronously. Raises _DockerError on failure."""
    try:
        r = subprocess.run(
            [docker_bin] + args,
            capture_output=True,
            timeout=timeout,
        )
        if r.returncode != 0:
            raise _DockerError(
                f"docker {args[0]} failed (rc={r.returncode}): "
                f"{r.stderr.decode('utf-8', errors='replace').strip()}"
            )
        return r.stdout.decode('utf-8', errors='replace')
    except subprocess.TimeoutExpired:
        raise _DockerError(f"docker {args[0]} timed out after {timeout}s")
    except FileNotFoundError:
        raise _DockerError("Docker binary not found — is Docker Desktop running?")


def _docker_run(docker_bin: str, run_flags: list[str], image: str, deadline: int,
                container_name: str):
    """
    Launch `docker run ...` and stream stdout+stderr concurrently.
    Returns (stdout_bytes, stderr_bytes, timed_out, container_id_or_None, returncode).
    container_id is only returned if we killed the process (timeout case),
    so the caller can try to force-remove the container.
    """
    cmd = [docker_bin] + run_flags + [image, 'sh', '/work/wrapper.sh']
    try:
        proc = subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            stdin=subprocess.DEVNULL,
        )
    except FileNotFoundError:
        raise _DockerError("Docker binary not found — is Docker Desktop running?")

    stdout_chunks: list[bytes] = []
    stderr_chunks: list[bytes] = []

    def _read(pipe, buf):
        cap = _get_output_cap()
        total = 0
        for chunk in iter(lambda: pipe.read(4096), b''):
            total += len(chunk)
            if total <= cap + 4096:
                buf.append(chunk)
        pipe.close()

    t_out = threading.Thread(target=_read, args=(proc.stdout, stdout_chunks), daemon=True)
    t_err = threading.Thread(target=_read, args=(proc.stderr, stderr_chunks), daemon=True)
    t_out.start()
    t_err.start()

    timed_out = False
    container_id = None
    try:
        proc.wait(timeout=deadline)
    except subprocess.TimeoutExpired:
        # Host backstop fired (wrapper's internal `timeout` should normally
        # catch a runaway first). Kill THIS run's container by its exact name
        # — never a label lookup, which under load could hit another student's.
        timed_out = True
        try:
            subprocess.run([docker_bin, 'kill', container_name],
                           capture_output=True, timeout=5)
        except Exception:
            pass
        proc.kill()
        container_id = container_name

    t_out.join(timeout=5)
    t_err.join(timeout=5)

    return b''.join(stdout_chunks), b''.join(stderr_chunks), timed_out, container_id, proc.returncode


def _decode_truncate(raw: bytes, cap: int) -> str:
    text = raw[:cap].decode('utf-8', errors='replace')
    if len(raw) > cap:
        text += f"\n... output truncated at {cap // 1024} KB ..."
    return text


def _peak_kb(peak_bytes) -> int | None:
    if peak_bytes is None or peak_bytes == '':
        return None
    try:
        return int(peak_bytes) // 1024
    except (ValueError, TypeError):
        return None


def _empty_io() -> dict:
    return {
        'stdout': '', 'stderr': '', 'compile_output': '',
        'time_ms': 0, 'compile_ms': 0, 'memory_kb': None,
        'truncated': False, 'engine': 'docker', 'image': '',
    }


def _make_posix_rlimit_preexec(cpu_sec: int, mem_mb: int = 256, nofile: int = 64, fsize_bytes: int = 8 * 1024 * 1024, nproc: int = 32):
    """Return a POSIX preexec_fn applying conservative CPU, memory, FD, file-size, and process rlimits."""
    if os.name != 'posix':
        return None
    try:
        import resource
    except ImportError:
        return None

    def _apply_limits():
        mem_bytes = mem_mb * 1024 * 1024
        for lim_name, val in (
            ('RLIMIT_CPU', (cpu_sec, cpu_sec)),
            ('RLIMIT_NOFILE', (nofile, nofile)),
            ('RLIMIT_FSIZE', (fsize_bytes, fsize_bytes)),
            ('RLIMIT_NPROC', (nproc, nproc)),
        ):
            lim = getattr(resource, lim_name, None)
            if lim is not None:
                try:
                    resource.setrlimit(lim, val)
                except (ValueError, OSError):
                    pass
        mem_lim = getattr(resource, 'RLIMIT_AS', None) or getattr(resource, 'RLIMIT_DATA', None)
        if mem_lim is not None:
            try:
                resource.setrlimit(mem_lim, (mem_bytes, mem_bytes))
            except (ValueError, OSError):
                data_lim = getattr(resource, 'RLIMIT_DATA', None)
                if data_lim is not None:
                    try:
                        resource.setrlimit(data_lim, (mem_bytes, mem_bytes))
                    except (ValueError, OSError):
                        pass

    return _apply_limits


def _run_local_fallback(code: str, spec: dict, stdin: str, run_timeout: int, extra_files: dict | None = None) -> dict:
    """Bounded local subprocess execution used ONLY when NEXLAB_LOCAL_EXEC_FALLBACK=true and Docker is off."""
    import signal
    import time
    lang = spec['id']
    filename = spec.get('filename') or ('main.py' if lang == 'python' else 'main.js')
    cap = min(_get_output_cap(), 64 * 1024)
    bounded_timeout = max(1, min(int(run_timeout or 4), 6))

    with tempfile.TemporaryDirectory(prefix='nexlab_local_') as tmpdir:
        safe_env = {
            'PATH': os.environ.get('PATH', '/usr/local/bin:/usr/bin:/bin'),
            'HOME': tmpdir,
            'TMPDIR': tmpdir,
            'LANG': 'C.UTF-8',
            'LC_ALL': 'C.UTF-8',
            'PYTHONIOENCODING': 'utf-8',
        }
        src_path = Path(tmpdir) / filename
        src_path.write_text(code, encoding='utf-8')
        if extra_files and isinstance(extra_files, dict):
            _root_resolved = Path(tmpdir).resolve()
            _written = 0
            for fname, fcontent in extra_files.items():
                if _written >= _MAX_EXTRA_FILES:
                    break
                if (
                    not isinstance(fname, str)
                    or not fname
                    or '\x00' in fname
                    or '/' in fname
                    or '\\' in fname
                    or fname.startswith('.')
                    or '..' in fname
                ):
                    continue
                _target = (_root_resolved / fname).resolve()
                try:
                    _target.relative_to(_root_resolved)
                except ValueError:
                    continue
                if _target == _root_resolved:
                    continue
                _payload = str(fcontent or '')
                if len(_payload.encode('utf-8', errors='ignore')) > _MAX_EXTRA_FILE_BYTES:
                    continue
                _target.write_text(_payload, encoding='utf-8')
                _written += 1

        if lang == 'python':
            cmd = ['python3', '-I', str(src_path)]
        elif lang in ('javascript', 'node'):
            cmd = ['node', str(src_path)]
        else:
            return internal_error(f"Local fallback only supports Python and JavaScript (got {lang}).") | _empty_io()

        preexec = _make_posix_rlimit_preexec(
            cpu_sec=bounded_timeout + 1,
            mem_mb=512 if lang in ('javascript', 'node') else 256,
            nofile=64,
            fsize_bytes=8 * 1024 * 1024,
        )

        t0 = time.perf_counter()
        timed_out = False
        exit_code = 0
        stdout_b = b''
        stderr_b = b''
        try:
            proc = subprocess.Popen(
                cmd,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                cwd=tmpdir,
                env=safe_env,
                start_new_session=(os.name == 'posix'),
                preexec_fn=preexec,
            )
            try:
                out, err = proc.communicate(
                    input=(stdin or '').encode('utf-8'),
                    timeout=bounded_timeout,
                )
                exit_code = proc.returncode
                stdout_b = (out or b'')[:cap + 1]
                stderr_b = (err or b'')[:cap + 1]
            except subprocess.TimeoutExpired:
                timed_out = True
                exit_code = 124
                if os.name == 'posix':
                    try:
                        os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
                    except (ProcessLookupError, OSError):
                        pass
                else:
                    try:
                        proc.kill()
                    except OSError:
                        pass
                try:
                    out, err = proc.communicate(timeout=2)
                except Exception:
                    out, err = b'', b''
                stdout_b = (out or b'')[:cap + 1]
                stderr_b = ((err or b'') + b'\nTime Limit Exceeded')[:cap + 1]
        except FileNotFoundError:
            return internal_error(f"Runtime binary for {lang} not found on host.") | _empty_io()
        elapsed_ms = max(1, int((time.perf_counter() - t0) * 1000))

    meta = {
        'phase': 'run',
        'run_exit': exit_code,
        'compile_exit': 0,
        'timed_out': timed_out,
        'oom_killed': False,
        'time_ms': elapsed_ms,
        'compile_ms': 0,
    }
    verdict = from_meta(meta, timed_out=timed_out, timeout_phase='run')
    return verdict | {
        'stdout': _decode_truncate(stdout_b, cap),
        'stderr': _decode_truncate(stderr_b, cap),
        'compile_output': '',
        'time_ms': elapsed_ms,
        'compile_ms': 0,
        'memory_kb': 12800,
        'truncated': len(stdout_b) > cap or len(stderr_b) > cap,
        'engine': 'local',
        'image': 'host-local',
    }

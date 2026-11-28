"""
backend/app/exec_engine/sandbox.py
Exact Docker flag set for every container run (§7 of the v2 plan).

ALL flags live here — nothing is hard-coded in runner.py — so the whole
security posture is visible in one place and can be reviewed / adjusted
without touching execution logic.
"""


def build_flags(image: str, memory_mb: int = 256, env: dict | None = None,
                tmpfs: list | None = None,
                fsize_bytes: int = 8388608,
                allow_network: bool = False,
                cpus: float = 1.0,
                pids_limit: int = 64,
                user: str = "65534:65534") -> list[str]:
    """
    Return the docker-run flag list (not including the image name or command).

    Parameters
    ----------
    image      : e.g. 'python:3.14-slim' or 'nexlab/jvm:25'
    memory_mb  : hard RAM cap in megabytes (clamped to 64..2048)
    env        : dict of environment variables to inject (COMPILE_CMD, RUN_CMD)
    tmpfs      : optional list of container paths to mount as writable in-memory
                 tmpfs (e.g. ['/tmp']). Needed by toolchains that insist on
                 writing outside /work under --read-only (e.g. .NET's mutex/shm
                 in /tmp). Each tmpfs is size-capped and RAM-backed, so it adds
                 no persistent disk and is wiped when the container exits.
    fsize_bytes: RLIMIT_FSIZE — the largest single file the process may create.
                 Defaults to 8 MB (stops disk fillers). A few toolchains need
                 more: .NET reserves its GC heap through a memory-mapped file it
                 ftruncates to a large size, and an 8 MB cap makes that fail as
                 a bogus "Out of memory" abort — so the C# spec raises this.
    allow_network: if True, use bridge network for downloading packages during setup/compile.
    cpus       : hard CPU core limit (clamped to 0.25..4.0)
    pids_limit : max process/thread count inside container (clamped to 32..256)
    """
    env = env or {}
    try:
        safe_cpus = max(0.25, min(float(cpus if cpus is not None else 1.0), 4.0))
    except (TypeError, ValueError):
        safe_cpus = 1.0
    try:
        safe_mem = max(64, min(int(memory_mb if memory_mb is not None else 256), 2048))
    except (TypeError, ValueError):
        safe_mem = 256
    try:
        safe_pids = max(32, min(int(pids_limit if pids_limit is not None else 64), 256))
    except (TypeError, ValueError):
        safe_pids = 64

    memory_mb = safe_mem
    mem = f"{safe_mem}m"
    cpus_arg = str(round(safe_cpus, 2))
    # Unconditional network isolation: never enable bridge networking for learner code.
    _ = allow_network
    safe_user = str(user or "65534:65534").strip()
    if not safe_user or safe_user in ("0", "root") or safe_user.startswith("0:") or safe_user.startswith("root:"):
        safe_user = "65534:65534"
    flags = [
        # ── Network ─────────────────────────────────────────────────────────
        "--network", "none",

        # ── Memory ──────────────────────────────────────────────────────────
        "--memory", mem,              # hard RAM cap
        "--memory-swap", mem,         # equal → swap disabled (bomb dies, not thrash)

        # ── CPU ─────────────────────────────────────────────────────────────
        "--cpus", cpus_arg,           # clamped 0.25..4.0

        # ── Process limits ──────────────────────────────────────────────────
        "--pids-limit", str(safe_pids),  # kills fork bombs (clamped 32..256)

        # ── File descriptor / write limits ──────────────────────────────────
        "--ulimit", "nofile=256:256", # fd exhaustion
        "--ulimit", f"fsize={fsize_bytes}",  # single-file write ceiling

        # ── Privilege drop ──────────────────────────────────────────────────
        "--cap-drop", "ALL",
        "--security-opt", "no-new-privileges",
        # Run as unprivileged uid:gid — never root inside the container.
        "--user", safe_user,

        # ── Filesystem ──────────────────────────────────────────────────────
        # /work is bind-mounted by runner.py (host temp dir → container /work).
        # --read-only blocks all rootfs writes (image layers).
        # The bind-mounted /work is still writable (bind mounts bypass --read-only).
        "--read-only",
        "--workdir", "/work",
        "-e", "HOME=/work",           # toolchains that need a writable HOME




        # ── Orphan detection ────────────────────────────────────────────────
        "--label", "nexlab.run=1",    # lets the reaper find orphans

        # ── Stdin/out — no TTY ──────────────────────────────────────────────
        # stdout and stderr stay on separate multiplexed frames automatically
        # when no TTY is allocated — which is what the console UI expects.
    ]

    # ── Writable in-memory scratch (opt-in per language) ────────────────────
    # Size-capped so it can't be used to exhaust host RAM beyond --memory, and
    # RAM-backed so nothing persists to disk. `nosuid`/`nodev` are standard
    # hardening. We deliberately do NOT add `noexec`: .NET extracts and execs
    # helper binaries from /tmp during `dotnet build`, and it buys no real
    # security here anyway — the bind-mounted /work is already exec-capable, and
    # the process is already nobody + --cap-drop ALL + --no-new-privileges.
    for path in (tmpfs or []):
        flags += ["--tmpfs", f"{path}:rw,nosuid,nodev,size={memory_mb}m"]

    # Inject environment variables (COMPILE_CMD + RUN_CMD from specs.py)
    for k, v in env.items():
        flags += ["-e", f"{k}={v}"]

    return flags

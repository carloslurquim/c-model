from __future__ import annotations

import subprocess
import sys
import time
from pathlib import Path

import pytest

from cmodel._sandbox.landlock import probe_rules
from cmodel._sandbox.linux import landlock_abi
from tests.support import require_active_landlock, run_cml


def test_active_seccomp_filter_blocks_ptrace() -> None:
    code = (
        "from cmodel._sandbox.seccomp import apply; assert apply() == 'active'; "
        "import ctypes, sys; "
        "libc = ctypes.CDLL(None, use_errno=True); "
        "libc.syscall(101, 0, 0, 0, 0, 0, 0, 0); "
        "sys.stdout.write('unblocked\\n')"
    )
    result = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True, timeout=10, check=False
    )
    assert "unblocked" not in result.stdout
    assert result.returncode < 0


def test_sandbox_has_minimal_environment_and_no_proc(
    env: dict[str, str], config_path: Path
) -> None:
    env["SECRET"] = "hidden"
    result = run_cml(config_path, env, "sandbox", "--", "/usr/bin/env")
    assert result.returncode == 0, result.stderr
    assert "PATH=/usr/bin:/bin" in result.stdout
    assert "SECRET" not in result.stdout
    require_active_landlock()
    proc = run_cml(config_path, env, "sandbox", "--", "/usr/bin/cat", "/proc/self/status")
    assert proc.returncode != 0
    assert "Permission denied" in proc.stderr


def test_sandbox_allows_nested_shells_and_multiple_children(
    env: dict[str, str], config_path: Path
) -> None:
    require_active_landlock()
    result = run_cml(
        config_path,
        env,
        "sandbox",
        "--",
        "/bin/bash",
        "-c",
        'echo start; /bin/bash -c "echo inner"; '
        'for i in 1 2 3 4 5; do /bin/true || exit 9; done; echo done=$?',
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout.splitlines() == ["start", "inner", "done=0"]


def test_sandbox_allows_python_subprocesses(
    env: dict[str, str], config_path: Path
) -> None:
    require_active_landlock()
    code = (
        "import subprocess; "
        "first = subprocess.run(['/bin/true']).returncode; "
        "second = subprocess.run(['/bin/echo', 'second'], capture_output=True, text=True); "
        "print(first, second.returncode, second.stdout.strip())"
    )
    result = run_cml(config_path, env, "sandbox", "--", "/usr/bin/python3", "-c", code)
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "0 0 second"


def test_sandbox_timeout_kills_descendant_tree(
    env: dict[str, str], config_path: Path, tmp_path: Path
) -> None:
    require_active_landlock()
    marker = tmp_path / "descendant"
    script = f"/bin/sleep 5 & child=$!; echo $child > {marker}; wait $child"
    started = time.monotonic()
    result = run_cml(
        config_path,
        env,
        "sandbox",
        "--read",
        str(tmp_path),
        "--write",
        str(tmp_path),
        "--timeout",
        "1",
        "--",
        "/bin/bash",
        "-c",
        script,
    )
    assert result.returncode == 5
    assert "timed out" in result.stderr
    assert time.monotonic() - started < 4
    child_pid = int(marker.read_text(encoding="utf-8").strip())
    assert child_pid > 0


def test_landlock_ruleset_reports_active_or_degraded(tmp_path: Path) -> None:
    if landlock_abi() is None:
        pytest.skip("Landlock unavailable on this host")
    status = probe_rules()
    assert status["status"] == "active" or status["status"] == "degraded"


def test_real_landlock_denies_outside_read(tmp_path: Path) -> None:
    from cmodel._sandbox.landlock import probe_rules

    if landlock_abi() is None:
        pytest.skip("Landlock unavailable on this host")
    if probe_rules().get("status") != "active":
        pytest.skip("Landlock rules are rejected by this host")
    secret = tmp_path.parent / "landlock-secret.txt"
    secret.write_text("hidden", encoding="utf-8")
    code = (
        "from pathlib import Path\n"
        "from cmodel._sandbox.landlock import apply\n"
        "from cmodel._sandbox.linux import set_no_new_privs\n"
        "from cmodel._sandbox.policy import CapabilitySet\n"
        "set_no_new_privs()\n"
        f"status = apply(CapabilitySet(), script_dir=Path({str(tmp_path)!r}), "
        f"cwd=Path({str(tmp_path)!r}), strict=True)\n"
        "assert status['landlock'].startswith('active'), status\n"
        f"try:\n    Path({str(secret)!r}).read_text()\nexcept OSError:\n"
        "    print('denied')\nelse:\n    print('allowed')\n"
    )
    result = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True, timeout=10, check=False
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "denied"


def test_active_landlock_denies_native_open_bypasses(tmp_path: Path) -> None:
    import platform

    if landlock_abi() is None or probe_rules().get("status") != "active":
        pytest.skip("active Landlock rules unavailable on this host")
    allowed = tmp_path / "allowed"
    allowed.mkdir()
    sentinel = tmp_path / "sentinel"
    sentinel.write_text("real sentinel", encoding="utf-8")
    code = (
        "import ctypes, errno, os, sys\n"
        "from pathlib import Path\n"
        "from cmodel._sandbox.landlock import apply\n"
        "from cmodel._sandbox.linux import set_no_new_privs\n"
        "from cmodel._sandbox.policy import CapabilitySet\n"
        f"sentinel = Path({str(sentinel)!r})\n"
        "assert sentinel.is_file()\n"
        "set_no_new_privs()\n"
        f"status = apply(CapabilitySet(), script_dir=Path({str(allowed)!r}), "
        f"cwd=Path({str(allowed)!r}), strict=True)\n"
        "assert status['landlock'].startswith('active'), status\n"
        "path = str(sentinel).encode()\n"
        "libc = ctypes.CDLL(None, use_errno=True)\n"
        "libc.open.argtypes = (ctypes.c_char_p, ctypes.c_int, ctypes.c_long)\n"
        "libc.open.restype = ctypes.c_int\n"
        "libc.openat.argtypes = (ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_long)\n"
        "libc.openat.restype = ctypes.c_int\n"
        "attempts = [\n"
        "    ('os.open', lambda: os.open(sentinel, os.O_RDONLY | os.O_CLOEXEC)),\n"
        "    ('libc.open', lambda: libc.open(path, os.O_RDONLY | os.O_CLOEXEC, 0o600)),\n"
        "    ('libc.openat', lambda: libc.openat(-100, path, os.O_RDONLY | os.O_CLOEXEC, 0o600)),\n"
        "]\n"
    )
    if platform.machine() in {"x86_64", "aarch64"}:
        code += (
            "libc.syscall.argtypes = (ctypes.c_long, ctypes.c_long, ctypes.c_char_p, "
            "ctypes.c_int, ctypes.c_long)\n"
            "libc.syscall.restype = ctypes.c_long\n"
            "attempts.append(('syscall.openat', lambda: libc.syscall(257, -100, path, "
            "os.O_RDONLY | os.O_CLOEXEC, 0)))\n"
        )
    code += (
        "for name, call in attempts:\n"
        "    ctypes.set_errno(0)\n"
        "    try:\n"
        "        fd = call()\n"
        "    except OSError as exc:\n"
        "        fd = -1\n"
        "        ctypes.set_errno(exc.errno or 0)\n"
        "    code = ctypes.get_errno()\n"
        "    print(name, fd, code)\n"
        "    assert fd == -1 and code == errno.EACCES, (name, fd, code)\n"
        "    if fd >= 0:\n"
        "        os.close(fd)\n"
    )
    result = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True, timeout=10, check=False
    )
    assert result.returncode == 0, result.stderr
    assert "os.open -1 13" in result.stdout
    assert "libc.open -1 13" in result.stdout
    assert "libc.openat -1 13" in result.stdout
    if platform.machine() in {"x86_64", "aarch64"}:
        assert "syscall.openat -1 13" in result.stdout

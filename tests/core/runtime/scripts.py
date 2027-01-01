"""Python runner entry, import, capability, and archive boundaries."""

from __future__ import annotations

import json
import socket
from pathlib import Path

import pytest

from cmodel._sandbox.landlock import probe_rules
from cmodel._sandbox.linux import landlock_abi
from tests.support import run_cml

pytestmark = pytest.mark.skipif(
    __import__("cmodel._sandbox.landlock", fromlist=["probe_rules"]).probe_rules().get("status")
    != "active",
    reason="Python runner requires active Landlock; degraded hosts must fail closed",
)


def _landlock_network_active() -> bool:
    return (landlock_abi() or 0) >= 4 and probe_rules().get("status") == "active"


def test_python_runs_top_to_bottom_and_main(
    env: dict[str, str], config_path: Path, tmp_path: Path
) -> None:
    script = tmp_path / "script.py"
    script.write_text(
        'print("top")\nif __name__ == "__main__":\n    print("main")\n', encoding="utf-8"
    )
    result = run_cml(config_path, env, "run", str(script))
    assert result.returncode == 0, result.stderr
    assert result.stdout == "top\nmain\n"


def test_python_minimal_import_and_errors(
    env: dict[str, str], config_path: Path, tmp_path: Path
) -> None:
    minimal = tmp_path / "minimal.py"
    minimal.write_text('print("C-Model runner works")\n', encoding="utf-8")
    result = run_cml(config_path, env, "run", str(minimal))
    assert result.returncode == 0, result.stderr
    assert result.stdout == "C-Model runner works\n"

    imported = tmp_path / "imported.py"
    imported.write_text("import cmodel\nprint('import ok')\n", encoding="utf-8")
    imported_result = run_cml(config_path, env, "run", str(imported))
    assert imported_result.returncode == 0, imported_result.stderr
    assert imported_result.stdout == "import ok\n"

    syntax = tmp_path / "syntax.py"
    syntax.write_text("def broken(:\n", encoding="utf-8")
    syntax_result = run_cml(config_path, env, "run", str(syntax))
    assert syntax_result.returncode == 4
    assert "CM-E501" in syntax_result.stderr

    missing = tmp_path / "missing.py"
    missing_result = run_cml(config_path, env, "run", str(missing))
    assert missing_result.returncode == 4
    assert "CM-E501" in missing_result.stderr

    failure = tmp_path / "failure.py"
    failure.write_text('raise RuntimeError("boom")\n', encoding="utf-8")
    failure_result = run_cml(config_path, env, "run", str(failure))
    assert failure_result.returncode == 4
    assert "CM-E504" in failure_result.stderr

    json_failure = run_cml(config_path, env, "--json", "run", str(failure))
    assert json_failure.returncode == 4
    assert json_failure.stderr == ""
    payload = json.loads(json_failure.stdout)
    assert payload["ok"] is False
    assert payload["command"] == "run"
    assert payload["error"]["code"] == "CM-E504"


def test_runner_requires_cap_and_denies_imports(
    env: dict[str, str], config_path: Path, tmp_path: Path
) -> None:
    missing = tmp_path / "missing.py"
    missing.write_text("from cmodel import fs\nfs.exists('.')\n", encoding="utf-8")
    result = run_cml(config_path, env, "run", str(missing))
    assert result.returncode == 4
    assert "CM-E706" in result.stderr
    denied = tmp_path / "denied.py"
    denied.write_text("import requests\n", encoding="utf-8")
    result = run_cml(config_path, env, "run", str(denied))
    assert result.returncode == 3
    assert "CM-E707" in result.stderr


def test_runner_rejects_hostname_allowlist(
    env: dict[str, str], config_path: Path, tmp_path: Path
) -> None:
    script = tmp_path / "hostname.py"
    script.write_text(
        "from cmodel import cap\n"
        "@cap(net=['example.com'])\ndef main():\n    print('ran')\n"
        "main()\n",
        encoding="utf-8",
    )
    result = run_cml(config_path, env, "run", str(script))
    assert result.returncode == 1
    assert "CML-CFG-003" in result.stderr
    assert "ran" not in result.stdout


def test_runner_blocks_jobs_spawn(
    env: dict[str, str], config_path: Path, tmp_path: Path
) -> None:
    script = tmp_path / "jobs.py"
    script.write_text(
        "from cmodel import cap, jobs\n"
        "@cap(exec=True)\ndef main():\n    jobs.spawn('other.py')\n"
        "main()\n",
        encoding="utf-8",
    )
    result = run_cml(config_path, env, "run", str(script))
    assert result.returncode == 4
    assert "CM-E706" in result.stderr


def test_runner_denies_native_socket_connect(
    env: dict[str, str], config_path: Path, tmp_path: Path
) -> None:
    if not _landlock_network_active():
        pytest.skip("Landlock TCP denial requires active ABI 4 or newer")
    listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    listener.bind(("127.0.0.1", 0))
    listener.listen(1)
    port = listener.getsockname()[1]
    script = tmp_path / "connect.py"
    script.write_text(
        "import socket\nfrom cmodel import cap\n"
        "@cap(net=[])\ndef main():\n"
        f"    with socket.create_connection(('127.0.0.1', {port}), timeout=1):\n"
        "        print('CONNECTED')\nmain()\n",
        encoding="utf-8",
    )
    try:
        result = run_cml(config_path, env, "run", str(script))
    finally:
        listener.close()
    assert result.returncode != 0
    assert "CONNECTED" not in result.stdout
    assert "Permission denied" in result.stderr or "EACCES" in result.stderr


def test_runner_denies_native_socket_bind(
    env: dict[str, str], config_path: Path, tmp_path: Path
) -> None:
    if not _landlock_network_active():
        pytest.skip("Landlock TCP denial requires active ABI 4 or newer")
    script = tmp_path / "bind.py"
    script.write_text(
        "import socket\nfrom cmodel import cap\n"
        "@cap(net=[])\ndef main():\n"
        "    sock = socket.socket()\n"
        "    sock.bind(('127.0.0.1', 0))\n"
        "    print('BOUND')\nmain()\n",
        encoding="utf-8",
    )
    result = run_cml(config_path, env, "run", str(script))
    assert result.returncode != 0
    assert "BOUND" not in result.stdout
    assert "Permission denied" in result.stderr or "EACCES" in result.stderr


def test_cm_is_rejected_with_archive(
    env: dict[str, str], config_path: Path, tmp_path: Path
) -> None:
    script = tmp_path / "legacy.cm"
    script.write_text("flow main {}\n", encoding="utf-8")
    result = run_cml(config_path, env, "run", str(script))
    assert result.returncode == 1
    assert "CM-E708" in result.stderr
    assert "archived" in result.stderr


def test_runner_timeout_and_restricted_environment(
    env: dict[str, str], config_path: Path, tmp_path: Path
) -> None:
    script = tmp_path / "environment.py"
    script.write_text("import os\nprint(os.environ.get('SECRET', 'cleared'))\n", encoding="utf-8")
    env["SECRET"] = "not-visible"
    result = run_cml(config_path, env, "run", str(script))
    assert result.returncode == 0
    assert result.stdout == "cleared\n"
    slow = tmp_path / "slow.py"
    slow.write_text("import time\ntime.sleep(5)\n", encoding="utf-8")
    result = run_cml(config_path, env, "run", str(slow), "--timeout", "0.2")
    assert result.returncode == 5
    assert "CM-E602" in result.stderr


def test_runner_fails_closed_when_landlock_is_degraded(
    env: dict[str, str], config_path: Path, tmp_path: Path
) -> None:
    if (
        __import__("cmodel._sandbox.landlock", fromlist=["probe_rules"]).probe_rules().get("status")
        == "active"
    ):
        pytest.skip("degraded-only assertion")
    script = tmp_path / "bypass.py"
    script.write_text(
        "from cmodel import cap\n"
        "@cap(fs_read=[])\ndef main():\n"
        "    import pathlib\n"
        "    print(pathlib.Path('/etc/hostname').read_text())\n"
        "main()\n",
        encoding="utf-8",
    )
    result = run_cml(config_path, env, "run", str(script))
    assert result.returncode == 3
    assert "CM-E702" in result.stderr
    assert "kali" not in result.stdout


def test_manifest_allows_only_static_declared_resources(tmp_path: Path) -> None:
    import pytest

    from cmodel._sandbox.manifest import manifest
    from cmodel.errors import CmError, CmlError

    source = "from cmodel import cap\n@cap(fs_read=['data'], fs_write=['out'])\ndef run(): pass\n"
    policy = manifest(source, tmp_path / "script.py")
    assert policy.fs_read == ("data",)
    assert policy.fs_write == ("out",)
    denied = "from cmodel import cap\n@cap(net=['example.com'])\ndef run(): pass\n"
    with pytest.raises(CmlError) as hostname:
        manifest(denied, tmp_path / "hostname.py")
    assert hostname.value.code == "CML-CFG-003"
    empty = "from cmodel import cap\n@cap(net=[])\ndef run(): pass\n"
    assert manifest(empty, tmp_path / "empty.py").net == ()
    with pytest.raises(CmError):
        manifest(
            "from cmodel import cap\n@cap(fs_read=[input()])\ndef run(): pass\n",
            tmp_path / "bad.py",
        )


def test_positive_manifest_access_with_active_enforcement(tmp_path: Path) -> None:
    from cmodel._sandbox.manifest import manifest
    from cmodel._sandbox.policy import authorize_fs_read, authorize_fs_write

    root = tmp_path / "data"
    root.mkdir()
    source = "from cmodel import cap\n@cap(fs_read=['data'], fs_write=['data'])\ndef run(): pass\n"
    policy = manifest(source, tmp_path / "script.py")
    assert authorize_fs_read(policy, "data/report.txt", tmp_path) == root / "report.txt"
    assert authorize_fs_write(policy, "data/report.txt", tmp_path) == root / "report.txt"


def test_manifest_resolves_cap_aliases(tmp_path: Path) -> None:
    from cmodel._sandbox.manifest import manifest

    source = "from cmodel import cap as scoped\n@scoped(fs_read=['data'])\ndef run(): pass\n"
    assert manifest(source, tmp_path / "alias.py").fs_read == ("data",)

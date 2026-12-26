"""Python runner entry, import, capability, and archive boundaries."""

from __future__ import annotations

from pathlib import Path

import pytest

from .conftest import run_cml

pytestmark = pytest.mark.skipif(
    __import__("cmodel._sandbox.landlock", fromlist=["probe_rules"]).probe_rules().get("status")
    != "active",
    reason="Python runner requires active Landlock; degraded hosts must fail closed",
)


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


def test_runner_denies_resources_before_io(
    env: dict[str, str], config_path: Path, tmp_path: Path
) -> None:
    script = tmp_path / "caps.py"
    script.write_text(
        "from cmodel import cap, fs, net, sys\n"
        "@cap(fs_read=[])\ndef read():\n    fs.read_text('secret')\n"
        "@cap(net=[])\ndef fetch():\n    net.get('http://127.0.0.1:1')\n"
        "@cap(exec=False)\ndef execute():\n    sys.exec(['/bin/true'])\n"
        "read()\n",
        encoding="utf-8",
    )
    result = run_cml(config_path, env, "run", str(script))
    assert result.returncode == 6
    assert "CM-E401" in result.stderr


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
    from cmodel.errors import CmError

    source = "from cmodel import cap\n@cap(fs_read=['data'], fs_write=['out'])\ndef run(): pass\n"
    policy = manifest(source, tmp_path / "script.py")
    assert policy.fs_read == ("data",)
    assert policy.fs_write == ("out",)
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

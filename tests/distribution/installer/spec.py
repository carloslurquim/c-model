"""Installer behavior with an isolated release fixture."""

from __future__ import annotations

import hashlib
import http.server
import subprocess
import threading
from pathlib import Path

from tests.support import ROOT

INSTALLER = ROOT / "install.sh"


def _handler(directory: Path) -> type[http.server.SimpleHTTPRequestHandler]:
    class Handler(http.server.SimpleHTTPRequestHandler):
        def __init__(self, *args: object, **kwargs: object) -> None:
            super().__init__(*args, directory=str(directory), **kwargs)

        def log_message(self, format: str, *args: object) -> None:
            return

    return Handler


def _fixture(
    tmp_path: Path, *, mismatch: bool = False, version: str = "0.3.2"
) -> tuple[str, Path]:
    release = tmp_path / "release"
    release.mkdir()
    bundle = release / "cml"
    bundle.mkdir()
    executable = bundle / "cml"
    executable.write_text(f'#!/bin/sh\nprintf "cml {version} (C-Model)\\n"\n', encoding="utf-8")
    executable.chmod(0o755)
    archive = tmp_path / f"cml-linux-x86_64-{version}.zip"
    subprocess.run(
        ["zip", "-q", "-r", str(archive), "cml"], cwd=release, check=True
    )
    target = release / archive.name
    target.write_bytes(archive.read_bytes())
    digest = hashlib.sha256(target.read_bytes()).hexdigest()
    if mismatch:
        digest = "0" * 64
    (release / "SHA256SUMS").write_text(f"{digest}  dist/{archive.name}\n", encoding="utf-8")
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _handler(release))
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return f"http://127.0.0.1:{server.server_port}", server


def _install(tmp_path: Path, *options: str) -> subprocess.CompletedProcess[str]:
    home = tmp_path / "home"
    home.mkdir(exist_ok=True)
    env = {
        "PATH": "/usr/bin:/bin",
        "HOME": str(home),
        "SHELL": "/usr/bin/bash",
        "TERM": "dumb",
    }
    return subprocess.run(
        ["sh", str(INSTALLER), *options],
        env=env,
        cwd=tmp_path,
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )


def test_installer_verifies_and_installs(tmp_path: Path) -> None:
    base, server = _fixture(tmp_path)
    try:
        result = _install(
            tmp_path,
            "--release-url",
            base,
            "--version",
            "0.3.2",
            "--prefix",
            str(tmp_path / "prefix"),
            "--yes",
        )
        assert result.returncode == 0, result.stderr
        wrapper = tmp_path / "prefix" / "bin" / "cml"
        assert wrapper.exists()
        assert "Checksum verified" in result.stdout
        assert subprocess.run([str(wrapper), "--version"], capture_output=True).returncode == 0
        repeated = _install(
            tmp_path,
            "--release-url",
            base,
            "--version",
            "0.3.2",
            "--prefix",
            str(tmp_path / "prefix"),
            "--yes",
            "--no-path",
        )
        assert repeated.returncode == 0, repeated.stderr
        rc = tmp_path / "home" / ".bashrc"
        assert rc.read_text(encoding="utf-8").count("C-Model managed PATH") == 1
    finally:
        server.shutdown()
        server.server_close()


def test_installer_rejects_checksum_mismatch(tmp_path: Path) -> None:
    base, server = _fixture(tmp_path, mismatch=True)
    try:
        result = _install(
            tmp_path,
            "--release-url",
            base,
            "--version",
            "0.3.2",
            "--prefix",
            str(tmp_path / "prefix"),
            "--no-path",
        )
        assert result.returncode != 0
        assert "checksum mismatch" in result.stderr
        assert not (tmp_path / "prefix" / "bin" / "cml").exists()
    finally:
        server.shutdown()
        server.server_close()


def test_installer_help_and_unsupported_platform(tmp_path: Path) -> None:
    help_result = subprocess.run(["sh", str(INSTALLER), "--help"], capture_output=True, text=True)
    assert help_result.returncode == 0
    assert "--no-path" in help_result.stdout
    script = INSTALLER.read_text(encoding="utf-8").replace(
        "machine=$(uname -m)", "machine=unsupported"
    )
    fake = tmp_path / "install.sh"
    fake.write_text(script, encoding="utf-8")
    env = {"PATH": "/usr/bin:/bin", "HOME": str(tmp_path), "TERM": "dumb"}
    result = subprocess.run(
        ["sh", str(fake), "--no-path"], env=env, capture_output=True, text=True, check=False
    )
    assert result.returncode != 0
    assert "unsupported platform" in result.stderr


def test_installer_accepts_v_prefixed_version(tmp_path: Path) -> None:
    base, server = _fixture(tmp_path)
    try:
        result = _install(
            tmp_path,
            "--release-url",
            base,
            "--version",
            "v0.3.2",
            "--prefix",
            str(tmp_path / "prefix"),
            "--no-path",
        )
        assert result.returncode == 0, result.stderr
        assert "Release selected: v0.3.2" in result.stdout
    finally:
        server.shutdown()
        server.server_close()


def test_installer_builds_github_url_from_v_prefixed_version(tmp_path: Path) -> None:
    base, server = _fixture(tmp_path, version="0.3.3")
    archive = tmp_path / "cml-linux-x86_64-0.3.3.zip"
    sums = tmp_path / "release" / "SHA256SUMS"
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    curl = bin_dir / "curl"
    log = tmp_path / "curl.log"
    curl.write_text(
        "#!/bin/sh\n"
        'target=""\n'
        'url=""\n'
        'while [ "$#" -gt 0 ]; do\n'
        '    case "$1" in\n'
        '        --output) target=$2; shift ;;\n'
        '        --fail|--location|--silent|--show-error|--retry) shift 2 || shift ;;\n'
        '        *) url=$1 ;;\n'
        '    esac\n'
        '    shift\n'
        'done\n'
        'printf "%s\\n" "$url" >> "$CURL_LOG"\n'
        'case "$url" in\n'
        '    */releases/latest) printf \'{"tag_name":"v0.3.3"}\\n\' > "$target" ;;\n'
        f'    */{archive.name}) cp "{archive}" "$target" ;;\n'
        f'    */SHA256SUMS) cp "{sums}" "$target" ;;\n'
        '    *) exit 1 ;;\n'
        'esac\n',
        encoding="utf-8",
    )
    curl.chmod(0o755)
    home = tmp_path / "home"
    home.mkdir()
    env = {
        "PATH": f"{bin_dir}:/usr/bin:/bin",
        "HOME": str(home),
        "SHELL": "/usr/bin/bash",
        "TERM": "dumb",
        "CURL_LOG": str(log),
    }
    try:
        result = subprocess.run(
            [
                "sh", str(INSTALLER), "--version", "v0.3.3",
                "--prefix", str(tmp_path / "prefix"), "--no-path",
            ],
            env=env,
            cwd=tmp_path,
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )
        assert result.returncode == 0, result.stderr
        urls = log.read_text(encoding="utf-8").splitlines()
        assert (
            "https://github.com/carloslurquim/c-model/releases/download/v0.3.3/cml-linux-x86_64-0.3.3.zip"
            in urls
        )
        assert "Release selected: v0.3.3" in result.stdout
    finally:
        server.shutdown()
        server.server_close()


def test_installer_rejects_invalid_versions(tmp_path: Path) -> None:
    for version in ("vv0.3.2", "../0.3.2", "v"):
        result = _install(tmp_path, "--version", version, "--no-path")
        assert result.returncode != 0
        assert "invalid release version" in result.stderr


def test_release_workflow_publishes_installer() -> None:
    workflow = (ROOT / ".github" / "workflows" / "release.yml").read_text(encoding="utf-8")
    assert "install.sh" in workflow.split("gh release create", 1)[1]


def test_release_workflow_uploads_package_distributions() -> None:
    workflow = (ROOT / ".github" / "workflows" / "release.yml").read_text(encoding="utf-8")
    upload = workflow.split("Upload release assets", 1)[1].split("Download release assets", 1)[0]
    assert "dist/cmodel_kit-*.tar.gz" in upload
    assert "dist/cmodel_kit-*.whl" in upload

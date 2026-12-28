"""Config precedence, paths, validation, and error codes."""

from __future__ import annotations

import argparse
from pathlib import Path

import pytest

from cmodel.config import load_config, resolve_config_paths, strict_sandbox
from cmodel.errors import ConfigError


def config_path(tmp_path: Path) -> Path:
    """Return an isolated config file path."""
    return tmp_path / "config" / "cml" / "cml.toml"


def test_default_config_is_written(tmp_path: Path) -> None:
    path = config_path(tmp_path)
    config = load_config(path, {"HOME": str(tmp_path)})
    assert path.exists()
    assert config.core.model == "qwen3:1.7b"
    assert config.limits.max_steps == 2_000_000
    assert config.experiments.agent_loop is False


def test_toml_and_environment_take_precedence(tmp_path: Path) -> None:
    path = config_path(tmp_path)
    path.parent.mkdir(parents=True)
    path.write_text('[core]\nmodel = "from-toml"\nnum_predict = 10\n', encoding="utf-8")
    config = load_config(path, {"HOME": str(tmp_path), "CML_CORE_MODEL": "from-env"})
    assert config.core.model == "from-env"
    assert config.core.num_predict == 10
    assert config.core.think is False


def test_configured_paths_are_resolved(tmp_path: Path) -> None:
    path = config_path(tmp_path)
    path.parent.mkdir(parents=True)
    path.write_text('[paths]\nscripts = "' + str(tmp_path / "work") + '"\n', encoding="utf-8")
    config = load_config(path, {"HOME": str(tmp_path)})
    paths = resolve_config_paths(config, {"HOME": str(tmp_path)})
    assert paths.scripts_dir == tmp_path / "work"


def test_invalid_config_reports_typed_errors(tmp_path: Path) -> None:
    unknown = config_path(tmp_path)
    unknown.parent.mkdir(parents=True)
    unknown.write_text('[core]\nmodle = "x"\n', encoding="utf-8")
    with pytest.raises(ConfigError) as raised:
        load_config(unknown, {"HOME": str(tmp_path)})
    assert raised.value.code == "CML-CFG-001"
    assert "model" in str(raised.value.note)

    out_of_range = config_path(tmp_path)
    out_of_range.write_text("[core]\ntemperature = 5.0\n", encoding="utf-8")
    with pytest.raises(ConfigError) as raised:
        load_config(out_of_range, {"HOME": str(tmp_path)})
    assert raised.value.code == "CML-CFG-003"

    env_home = tmp_path / "env-home"
    env_home.mkdir()
    with pytest.raises(ConfigError) as raised:
        load_config(
            config_path(env_home),
            {"HOME": str(env_home), "CML_CORE_THINK": "maybe"},
        )
    assert raised.value.code == "CML-CFG-002"


def test_strict_sandbox_precedence(tmp_path: Path) -> None:
    path = config_path(tmp_path)
    path.parent.mkdir(parents=True)
    path.write_text("[sandbox]\nstrict = true\n", encoding="utf-8")
    config = load_config(path, {"HOME": str(tmp_path)})
    args = argparse.Namespace()
    assert strict_sandbox(args, config, {}) is True
    assert strict_sandbox(args, config, {"CML_SANDBOX_STRICT": "false"}) is False
    args.strict_sandbox = True
    assert strict_sandbox(args, config, {"CML_SANDBOX_STRICT": "false"}) is True


def test_cmodel_environment_precedence_and_validated_atomic_set(tmp_path: Path) -> None:
    import pytest

    from cmodel.config import get, load_config, set
    from cmodel.errors import ConfigError

    target = tmp_path / "cml" / "cml.toml"
    target.parent.mkdir()
    target.write_text('# retained\n[core]\nmodel = "base"\n', encoding="utf-8")
    config = load_config(
        target, {"CML_CORE_MODEL": "legacy", "CMODEL_CORE_MODEL": "current"}, create=False
    )
    assert config.core.model == "current"
    import os
    from unittest.mock import patch

    with patch.dict(os.environ, {"XDG_CONFIG_HOME": str(tmp_path), "HOME": str(tmp_path)}):
        set("core.num_predict", 42)
        assert get("core.num_predict") == 42
        assert "# retained" in target.read_text(encoding="utf-8")
        assert target.stat().st_mode & 0o077 == 0
        with pytest.raises(ConfigError):
            set("core.num_predict", 0)
        with pytest.raises(ConfigError):
            set("core.unknown", True)

# Getting started

This guide installs C-Model and covers the first commands. The
[documentation index](README.md) lists the full set of guides.

## Install

Download the Linux CLI from
[GitHub Releases](https://github.com/carloslurquim/c-model/releases/latest):

```sh
unzip cml-linux-x86_64-<version>.zip
cd cml
./cml --version
```

For source work, install Python 3.12 and [uv](https://docs.astral.sh/uv/):

```sh
uv sync
uv run cml --version
```

Install the library and `cml` CLI from PyPI with `pip install cmodel-kit`.
The import remains `cmodel` and the command remains `cml`. To install from a
checkout, run `uv pip install .`.

## Initial setup

Ollama is needed for model commands. Install it separately, then pull the
default model:

```sh
cml pull qwen3:1.7b
cml doctor
```

`cml doctor` reports Ollama reachability and sandbox status. Inspect
configuration with `cml config path` and `cml config show`.

## First commands

These commands do not require Ollama:

```sh
cml --version
cml --help
cml status
cml doctor
cml config path
cml config show
cml version
```

Ask a question, run a Python script, or schedule it:

```sh
cml ask "Explain Landlock in one paragraph"
cml run examples/system_report.py
cml schedule add examples/system_report.py --every 1m
```

Use the library in a trusted Python application:

```python
from cmodel import cap, fs

@cap(fs_read=["."])
def read_report() -> str:
    return fs.read_text("out/report.txt")
```

Library mode is not isolated. Use `cml run` for kernel-enforced script execution.

Next: [CLI](cli.md), [Configuration](config.md), and
[Python scripting](python-scripting.md).

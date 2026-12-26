# Getting started

Install from the release zip:

```sh
unzip cml-linux-x86_64-0.3.0.zip
cd cml
./cml --version
```

Run from a source checkout with Python 3.14 and [uv](https://docs.astral.sh/uv/):

```sh
uv sync
uv run cml --version
```

Run the minimal commands without Ollama or a terminal UI:

```sh
cml --help
cml status
cml doctor
cml config path
cml config show
```

Then ask a model, run a script, or print the CLI welcome screen:

```sh
cml ask "Explain Landlock in one paragraph"
cml run examples/system_report.py
cml                                  # print welcome, status, and commands
```

Use the library in a Python application:

```python
from cmodel import cap, fs

@cap(fs_read=["."])
def read_report() -> str:
    return fs.read_text("out/report.txt")
```

See [Python scripting](python-scripting.md) for runner capability rules.

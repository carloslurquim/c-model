# Getting started

Install from the release zip:

```sh
unzip cml-linux-x86_64-0.2.0.zip
cd cml
./cml --version
```

Install from source with Python 3.14 and `uv`:

```sh
uv add c-model
cml --version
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
cml run examples/system_report.cm
cml                                  # print welcome, status, and commands
```

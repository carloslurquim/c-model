# Contributing

Thanks for helping. Bug reports, tests, documentation, and code are welcome.

## Development setup

Requirements: Linux, Python 3.12 or newer, and [uv](https://docs.astral.sh/uv/).

```sh
git clone https://github.com/carloslurquim/c-model.git
cd c-model
uv sync --locked --all-groups
```

## Validation

```sh
uv run ruff check .
uv run mypy --strict
uv run pytest -q
uv build --wheel
```

CI runs the full Linux, bundle, sandbox, and release checks described in
[Development](docs/development.md).

## Contributions

- Open an issue before large changes so the design is agreed first.
- Branch from `main` with a short name such as `fix/cli-output`.
- Use [Conventional Commits](https://www.conventionalcommits.org/) such as
  `fix(caps): narrow module-level declarations at call time`.
- Add or update tests for behavior changes.
- Update documentation and `CHANGELOG.md` under `Unreleased` when users notice.
- Open a pull request using the repository template and link the issue.

Use [issue forms](https://github.com/carloslurquim/c-model/issues/new/choose)
for bugs and features. For security problems, follow
[SECURITY.md](SECURITY.md) and do not open a public issue.

By participating you agree to the [Code of Conduct](CODE_OF_CONDUCT.md).
Contributions are accepted under the project's MIT license.

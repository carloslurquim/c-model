# Documentation index

The Markdown files in this repository are the authoritative C-Model documentation.
Start with the guides below and use the technical references when you need exact
behavior, limits, or error codes.

## Getting started

1. [Installation and first commands](getting-started.md)
2. [CLI reference](cli.md)

## User guides

- [Configuration](config.md): TOML, environment variables, and precedence.
- [Python scripting](python-scripting.md): `cmodel` library and `cml run`.
- [Scheduler](scheduler.md): recurring Python script units.
- [API](api.md): experimental loopback server and known limitations.

## Technical reference

- [Security and sandbox architecture](security.md): capabilities, Landlock, and error codes.
- [Performance](performance.md): budgets, synthetic profile, and estimators.
- [Experimental and Beta](experimental/README.md): opt-in features and limits.
- [Troubleshooting](troubleshooting.md): common setup and runtime failures.

## Development

- [Development environment](development.md): dependencies, tests, and build process.
- [Code review bot](code-review.md): free automated pull request checks.
- [Contribution guidelines](development.md#contribution-guidelines).

Project status and release history are in the root [CHANGELOG](../CHANGELOG.md).

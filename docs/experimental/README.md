# Experimental and Beta

C-Model ships experimental features behind explicit flags and Beta APIs that
may change without notice. Stable commands are documented in the
[CLI reference](../cli.md).

- [Beta diagnostics](beta.md): `cml beta inspect`, enabled by `[experiments] beta = true`.
- [Experimental TUI](tui.md): parked outside the wheel and release bundle.
- [Synthetic reference profile](reference_profile.json): input for `scripts/estimate_perf.py`.

Enable flags with `cml experiments enable NAME` or `[experiments] NAME = true`
in the file printed by `cml config path`.

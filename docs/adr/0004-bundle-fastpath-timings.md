# ADR 0004: bundle fast-path timings draft

Status: draft, input for M6.

## Decision

Keep the source-tree budgets (`--version` 30 ms, `--help` 60 ms) for dev and
CI. Record separate PyInstaller onedir timings for the built binary and decide
in M6 whether to add a bundle-specific gate.

## Reason

The M1 throwaway bundle smoke produced median timings over 9 runs after 2
warmups on this machine:

```text
--version 220.9 ms (source 11.0 ms)
--help    298.0 ms (source 45.9 ms)
```

A refreshed build after the static top-level help path recorded:

```text
--version 130.3 ms (source 22.8 ms)
--help    123.2 ms (source 20.9 ms)
```

PyInstaller bootloader extraction dominates these numbers. They are not
source import costs and do not invalidate the M0 source gates.

## Consequences

M6 must measure the real `dist/cml/cml` binary. If the 30/60 ms budgets remain
unchanged for the bundle, they should be treated as unmet unless a
single-file/launcher strategy is adopted. No budget is relaxed here.

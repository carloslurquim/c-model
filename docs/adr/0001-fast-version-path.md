# ADR 0001: fast version path

Status: accepted for M0.

## Decision

`cml --version` is handled in `cml.__main__` before argparse is imported.
The version string has one source: `cml.__version__`.

## Reason

The 30 ms budget leaves no room for argparse or command imports when the
interpreter starts. The ASCII fallback replaces the em dashes with hyphens.

## Consequences

The version string is formatted in two places: the fast path and the argparse
action. Both read the same version constant.

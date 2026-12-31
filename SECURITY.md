# Security policy

C-Model accepts vulnerability reports for the stable CLI, Python package,
sandbox runtime, scheduler, and packaging scripts. Experimental integrations
are in scope only for issues that affect shared core code.

## Supported versions

| Version | Supported |
| ------- | --------- |
| 0.3.x   | yes       |
| < 0.3   | no        |

## Report a vulnerability

Do not open a public issue for an undisclosed vulnerability. Use GitHub's
private vulnerability reporting for `carloslurquim/c-model`, or contact the
maintainer privately through the profile linked in `pyproject.toml`. Include:

- affected version and Linux distribution;
- reproduction steps and expected impact;
- relevant logs, sanitized of tokens and private data.

You should receive an acknowledgement within seven days. The maintainer will
confirm the issue, prepare a fix, and coordinate disclosure before publishing
a release. Do not test vulnerabilities against systems you do not own.

See [Security model](docs/security.md) for trust boundaries and enforcement
states.

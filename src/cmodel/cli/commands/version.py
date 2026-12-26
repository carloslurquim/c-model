"""Command implementation for `cml version`."""

from __future__ import annotations

import sys
from argparse import Namespace

from ... import __version__
from ...version import github_version, release_version
from ..banner import print_banner


def run(args: Namespace) -> int:
    """Print the version, with an optional GitHub release check."""
    print_banner()
    sys.stdout.write(f"cml {__version__} (C-Model) - MIT - Carlos Lurqui\n")
    sys.stdout.write(f"package: {release_version()}\n")
    if getattr(args, "check_github", False):
        latest = github_version()
        sys.stdout.write(f"github: {latest if latest else 'unavailable'}\n")
    return 0

#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p dist/bundle-smoke qa
entry=$(mktemp /tmp/cml-bundle-entry-XXXX.py)
printf '%s\n' 'from cml.__main__ import main' 'main()' > "$entry"
uv run pyinstaller --noconfirm --onedir --name cml \
  --distpath dist/bundle-smoke --workpath /tmp/cml-bundle-work \
  --specpath scripts --paths src \
  --hidden-import cml.cli.parser --hidden-import cml.cli.dispatch \
  --hidden-import cml.config --hidden-import cml.app \
  --hidden-import cml.errors --hidden-import cml.paths \
  --hidden-import cml.logging "$entry"
uv run python - <<'PY' | tee qa/bundle-fastpath.txt
import os
import statistics
import subprocess
import time
from pathlib import Path

binary = Path("dist/bundle-smoke/cml/cml")
for flag, budget in (("--version", 30.0), ("--help", 60.0)):
    for _ in range(2):
        subprocess.run([binary, flag], stdout=subprocess.DEVNULL, check=True)
    samples = []
    for _ in range(9):
        started = time.perf_counter()
        subprocess.run([binary, flag], stdout=subprocess.DEVNULL, check=True)
        samples.append((time.perf_counter() - started) * 1000)
    actual = statistics.median(samples)
    print(f"{flag:<12} budget={budget:.1f}ms actual={actual:.1f}ms")
PY

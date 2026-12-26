#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."

home=$(mktemp -d /tmp/cml-smoke-home-XXXXXX)
export HOME="$home"
export XDG_CONFIG_HOME="$home/config"
export XDG_DATA_HOME="$home/data"
export XDG_CACHE_HOME="$home/cache"
mkdir -p "$home/examples"
cp examples/system_report.py "$home/examples/"

binary=dist/cml/cml
"$binary" --version
"$binary" --help >/dev/null
"$binary" status
CMODEL_PATHS_STATE="$home/examples/state.db" "$binary" run "$home/examples/system_report.py"
"$binary" doctor --json || test $? -eq 3

if command -v docker >/dev/null 2>&1; then
  # shortcut: docker smoke is best-effort until a clean image is preloaded
  timeout 5 docker run --rm -v "$PWD":/work -w /work debian:bookworm-slim \
    bash -c './dist/cml/cml --version && ./dist/cml/cml status' || true
fi

clean=$(mktemp -d /tmp/cml-clean-XXXXXX)
cp -a dist/cml "$clean/cml"
mkdir -p "$clean/examples"
cp examples/system_report.py "$clean/examples/"
cat > "$clean/examples/denied.py" <<'PY'
from cmodel import cap, fs
@cap(fs_read=[])
def main():
    fs.read_text("./secret.txt")
main()
PY
env -i PATH=/usr/bin:/bin HOME="$clean" LANG=C "$clean/cml/cml" --version
env -i PATH=/usr/bin:/bin HOME="$clean" LANG=C "$clean/cml/cml" status
env -i PATH=/usr/bin:/bin HOME="$clean" LANG=C \
  CMODEL_PATHS_STATE="$clean/examples/state.db" \
  "$clean/cml/cml" run "$clean/examples/system_report.py"
set +e
env -i PATH=/usr/bin:/bin HOME="$clean" LANG=C \
  "$clean/cml/cml" run "$clean/examples/denied.py" >"$clean/denied.out" 2>&1
denied_rc=$?
set -e
grep -q 'CM-E401' "$clean/denied.out"
echo "scrubbed denied-capability exit: $denied_rc"
ldd "$clean/cml/cml-bin" >"$clean/ldd.out" 2>&1 || true
grep -q 'not found' "$clean/ldd.out" && exit 1
echo "scrubbed-host smoke: PASS"

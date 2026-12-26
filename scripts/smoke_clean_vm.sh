#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."

binary=dist/cml/cml
"$binary" --version
"$binary" --help >/dev/null
"$binary" status
"$binary" run examples/system_report.cm
"$binary" doctor --json || test $? -eq 3

if command -v docker >/dev/null 2>&1; then
  # shortcut: docker smoke is best-effort until a clean image is preloaded
  timeout 5 docker run --rm -v "$PWD":/work -w /work debian:bookworm-slim \
    bash -c './dist/cml/cml --version && ./dist/cml/cml status' || true
fi

clean=$(mktemp -d /tmp/cml-clean-XXXXXX)
cp -a dist/cml "$clean/cml"
mkdir -p "$clean/examples"
cp examples/system_report.cm "$clean/examples/"
cat > "$clean/examples/denied.cm" <<'CM'
@cap(net=false)
flow main {
  let value: any = fs.read_text("./secret.txt")
}
CM
env -i PATH=/usr/bin:/bin HOME="$clean" LANG=C "$clean/cml/cml" --version
env -i PATH=/usr/bin:/bin HOME="$clean" LANG=C "$clean/cml/cml" status
env -i PATH=/usr/bin:/bin HOME="$clean" LANG=C \
  "$clean/cml/cml" run "$clean/examples/system_report.cm"
set +e
env -i PATH=/usr/bin:/bin HOME="$clean" LANG=C \
  "$clean/cml/cml" run "$clean/examples/denied.cm" >"$clean/denied.out" 2>&1
denied_rc=$?
set -e
grep -q 'CM-E401' "$clean/denied.out"
echo "scrubbed denied-capability exit: $denied_rc"
ldd "$clean/cml/cml-bin" >"$clean/ldd.out" 2>&1 || true
grep -q 'not found' "$clean/ldd.out" && exit 1
echo "scrubbed-host smoke: PASS"

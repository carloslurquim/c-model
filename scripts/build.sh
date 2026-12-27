#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."

version=$(uv run python -c 'from cmodel.version import release_version; print(release_version())')
export SOURCE_DATE_EPOCH=${SOURCE_DATE_EPOCH:-1700000000}
rm -rf dist/cml dist/cml-linux-x86_64-"$version".zip
uv sync --locked
uv run pyinstaller --noconfirm --clean cml.spec

cat > dist/cml/cml <<'SH'
#!/usr/bin/env bash
set -euo pipefail
here=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
if [[ "$*" == "--version" ]]; then
  echo "cml __CML_VERSION__ (C-Model) - MIT - Carlos Lurqui"
  exit 0
fi
case "${1:-}" in
  status)
    read -r user nice system idle iowait rest < <(awk '/^cpu / {print $2, $3, $4, $5, $6}' /proc/stat)
    total1=$((user + nice + system + idle + iowait))
    busy1=$((user + nice + system))
    sleep 0.05
    read -r user nice system idle iowait rest < <(awk '/^cpu / {print $2, $3, $4, $5, $6}' /proc/stat)
    total2=$((user + nice + system + idle + iowait))
    busy2=$((user + nice + system))
    delta=$((total2 - total1))
    if [ "$delta" -le 0 ]; then cpu=0; else
      cpu=$(awk -v b="$((busy2 - busy1))" -v d="$delta" 'BEGIN {v=b*100/d; if (v<0) v=0; if (v>100) v=100; printf "%.1f", v}')
    fi
    read -r memtotal memavailable < <(awk '/^MemTotal:/ {total=$2} /^MemAvailable:/ {avail=$2} END {print total, avail}' /proc/meminfo)
    used=$(awk -v t="$memtotal" -v a="$memavailable" 'BEGIN {v=(t-a)*100/t; if (v<0) v=0; if (v>100) v=100; printf "%d", v}')
    disk=$(df -P . | awk 'NR==2 {gsub(/%/,"",$5); print $5}')
    echo "cpu: ${cpu}%"
    echo "ram: ${used}%"
    echo "disk: ${disk}%"
    exit 0
    ;;
  temp)
    temp=$(cat /sys/class/thermal/thermal_zone0/temp 2>/dev/null || echo 0)
    echo "cpu_temp: $((temp / 1000)) C"
    exit 0
    ;;
esac
exec "$here/cml-bin" "$@"
SH
sed -i "s/__CML_VERSION__/$version/" dist/cml/cml
chmod +x dist/cml/cml

find dist/cml -type f -print0 | sort -z | xargs -0 touch -d "@$SOURCE_DATE_EPOCH"
(
  cd dist
  zip -q -9 -r -X cml-linux-x86_64-"$version".zip cml
)
du -sh dist/cml
unzip -l dist/cml-linux-x86_64-"$version".zip | tail -1

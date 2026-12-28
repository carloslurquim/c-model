#!/usr/bin/env sh
# Install C-Model from a checksum-verified GitHub release archive.

set -eu

REPO="carloslurquim/c-model"
API_URL="https://api.github.com/repos/${REPO}/releases/latest"
RELEASE_URL=""
VERSION=""
YES=0
NO_PATH=0
PREFIX=""
SHELL_NAME=""

log() {
    label=$1
    shift
    printf '[%s] %s\n' "$label" "$*"
}

if [ -z "${NO_COLOR:-}" ] && [ -t 1 ] && [ "${TERM:-dumb}" != "dumb" ]; then
    GREEN=$(printf '\033[32m')
    RED=$(printf '\033[31m')
    YELLOW=$(printf '\033[33m')
    BLUE=$(printf '\033[36m')
    RESET=$(printf '\033[0m')
else
    GREEN='' RED='' YELLOW='' BLUE='' RESET=''
fi

info() { log "${BLUE}INFO${RESET}" "$@"; }
ok() { log "${GREEN}OK${RESET}" "$@"; }
warn() { log "${YELLOW}WARN${RESET}" "$@"; }
fail() { log "${RED}ERROR${RESET}" "$@" >&2; exit 1; }

usage() {
    cat <<'EOF'
Usage: install.sh [options]

Options:
  --yes             Do not prompt about PATH changes
  --no-path         Do not modify shell configuration
  --prefix DIR      Install root (default: $HOME/.local)
  --version VER     Install a specific release version
  --release-url URL Use a release directory for testing
  --shell NAME      Shell to configure: bash or zsh
  -h, --help        Show this help
EOF
}

while [ "$#" -gt 0 ]; do
    case "$1" in
        --yes) YES=1 ;;
        --no-path) NO_PATH=1 ;;
        --version) [ "$#" -ge 2 ] || fail "--version requires a value"; VERSION=$2; shift; VERSION_SET=1 ;;
        --prefix) [ "$#" -ge 2 ] || fail "--prefix requires a value"; PREFIX=$2; shift ;;
        --release-url) [ "$#" -ge 2 ] || fail "--release-url requires a value"; RELEASE_URL=$2; shift ;;
        --shell) [ "$#" -ge 2 ] || fail "--shell requires a value"; SHELL_NAME=$2; shift ;;
        -h|--help) usage; exit 0 ;;
        *) fail "unknown option: $1" ;;
    esac
    shift
done

case "$VERSION" in
    v*) VERSION=${VERSION#v} ;;
esac
if [ "${VERSION_SET:-0}" -eq 1 ]; then
    case "$VERSION" in
        ''|v*|*[!A-Za-z0-9._-]*) fail "invalid release version: $VERSION" ;;
    esac
fi
info "Detecting platform..."
os=$(uname -s)
machine=$(uname -m)
case "$os:$machine" in
    Linux:x86_64|Linux:amd64) platform="linux/x86_64" ;;
    *) fail "unsupported platform: $os/$machine (supported: linux/x86_64)" ;;
esac
ok "Platform detected: $platform"

for tool in curl unzip sha256sum; do
    command -v "$tool" >/dev/null 2>&1 || fail "required tool not found: $tool"
done

download() {
    url=$1
    target=$2
    curl --fail --location --silent --show-error --retry 3 --output "$target" "$url" || {
        rm -f "$target"
        fail "download failed: $url"
    }
}

temp_dir=$(mktemp -d)
trap 'rm -rf "$temp_dir"' EXIT HUP INT TERM

if [ -n "$RELEASE_URL" ]; then
    [ -n "$VERSION" ] || fail "--version is required with --release-url"
    base=${RELEASE_URL%/}
    info "Using release source: $base"
else
    info "Resolving stable release..."
    download "$API_URL" "$temp_dir/release.json"
    if [ -z "$VERSION" ]; then
        VERSION=$(sed -n 's/.*"tag_name"[[:space:]]*:[[:space:]]*"v\{0,1\}\([^"]*\)".*/\1/p' \
            "$temp_dir/release.json" | head -n 1)
    fi
    [ -n "$VERSION" ] || fail "could not resolve a stable release"
    case "$VERSION" in
        v*|*[!A-Za-z0-9._-]*) fail "invalid release version: $VERSION" ;;
    esac
    base="https://github.com/${REPO}/releases/download/v${VERSION}"
fi
archive="cml-linux-x86_64-${VERSION}.zip"
ok "Release selected: v${VERSION}"
info "Downloading C-Model..."
download "$base/$archive" "$temp_dir/$archive"
download "$base/SHA256SUMS" "$temp_dir/SHA256SUMS"
ok "Download completed"

info "Verifying SHA-256..."
expected=$(awk -v name="$archive" '{ path = $2; sub(/^.*\//, "", path) } path == name { print $1; exit }' \
    "$temp_dir/SHA256SUMS")
[ -n "$expected" ] || fail "no SHA-256 entry for $archive"
actual=$(sha256sum "$temp_dir/$archive" | awk '{print $1}')
[ "$expected" = "$actual" ] || fail "checksum mismatch for $archive"
ok "Checksum verified"

prefix=${PREFIX:-"$HOME/.local"}
bin_dir="$prefix/bin"
lib_dir="$prefix/lib/cmodel"
target="$lib_dir/v${VERSION}"
wrapper="$bin_dir/cml"
info "Installing C-Model..."
rm -rf "$temp_dir/extract"
mkdir -p "$temp_dir/extract"
unzip -q "$temp_dir/$archive" -d "$temp_dir/extract" || fail "invalid archive: $archive"
[ -x "$temp_dir/extract/cml/cml" ] || fail "archive has no cml executable"

if [ -e "$wrapper" ] && ! grep -q 'C-Model managed installer' "$wrapper" 2>/dev/null; then
    fail "refusing to replace unmanaged file: $wrapper"
fi

mkdir -p "$bin_dir" "$lib_dir"
rm -rf "$target.tmp"
mkdir -p "$target.tmp"
mv "$temp_dir/extract/cml" "$target.tmp/cml"
rm -rf "$target"
mv "$target.tmp" "$target"

cat > "$temp_dir/wrapper" <<EOF
#!/bin/sh
# C-Model managed installer
exec "$target/cml/cml" "\$@"
EOF
chmod 755 "$temp_dir/wrapper"
mv "$temp_dir/wrapper" "$wrapper"
chmod 755 "$wrapper"
ok "Installation completed"

"$wrapper" --version >/dev/null || fail "installed executable failed its version check"

if [ "$NO_PATH" -eq 0 ]; then
    case ":$PATH:" in
        *":$bin_dir:"*) ;;
        *)
            if [ -z "$SHELL_NAME" ]; then
                SHELL_NAME=$(basename "${SHELL:-sh}")
            fi
            case "$SHELL_NAME" in
                bash) rc="$HOME/.bashrc" ;;
                zsh) rc="$HOME/.zshrc" ;;
                *) warn "unsupported shell ($SHELL_NAME); add $bin_dir to PATH manually" ;;
            esac
            if [ -n "${rc:-}" ]; then
                if [ "$YES" -eq 1 ]; then
                    answer=y
                else
                    printf 'Add %s to your PATH? [Y/n] ' "$bin_dir"
                    read -r answer || answer=y
                fi
                case "$answer" in
                    n|N|no|NO)
                        warn "PATH unchanged" ;;
                    *)
                        touch "$rc"
                        if ! grep -q 'C-Model managed PATH' "$rc"; then
                            {
                                printf '\n# C-Model managed PATH\n'
                                printf '%s\n' \
                                    "case \":\$PATH:\" in *\":$bin_dir:\"*) ;; *) PATH=\"$bin_dir:\$PATH\" ;; esac"
                                printf 'export PATH\n'
                            } >> "$rc"
                        fi
                        ok "PATH configured in $rc" ;;
                esac
            fi
            ;;
    esac
fi

log "${GREEN}OK${RESET}" "C-Model v${VERSION} is installed at $wrapper"
printf '\nExamples:\n  cml --version\n  cml --help\n  cml status\n'

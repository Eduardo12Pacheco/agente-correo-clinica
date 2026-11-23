#!/usr/bin/env bash
# Install clinic-mail from a GitHub release into the user's home directory (S70).
#
# Usage:
#   install.sh [--version VERSION] [--base-url URL] [--check] [--uninstall] [--yes]
#
# The installer never uses sudo. It downloads the matching PyInstaller onedir
# archive, verifies its SHA-256 against SHA256SUMS, installs it under
# ${XDG_DATA_HOME:-$HOME/.local/share}/agente-correo-clinica/<version> and
# exposes ~/.local/bin/clinic-mail. Re-running the same version is a no-op.
set -euo pipefail

REPO="Eduardo12Pacheco/agente-correo-clinica"
APP="agente-correo-clinica"
BIN="clinic-mail"
DEFAULT_BASE="https://github.com/${REPO}/releases/download"

VERSION=""
BASE_URL=""
CHECK_ONLY=false
UNINSTALL=false

DATA_HOME="${XDG_DATA_HOME:-$HOME/.local/share}"
INSTALL_ROOT="$DATA_HOME/$APP"
BIN_DIR="$HOME/.local/bin"
LAUNCHER="$BIN_DIR/$BIN"

usage() {
    cat <<'EOF'
Install clinic-mail from a GitHub release.

Options:
  --version VERSION   Release version to install (default: latest).
  --base-url URL      Release asset base URL (default: the GitHub release).
  --check             Check prerequisites and platform support only.
  --uninstall         Remove the launcher and every installed version.
  --yes, -y           Do not prompt (the installer is non-interactive anyway).
  --help, -h          Show this help.

Exit codes: 0 ok, 1 installation failure, 2 usage or unsupported platform.
EOF
}

info() { printf '%s\n' "$*"; }
warn() { printf 'warning: %s\n' "$*" >&2; }
die() {
    printf 'error: %s\n' "$*" >&2
    exit 1
}

while [ "$#" -gt 0 ]; do
    case "$1" in
        --version)
            [ "$#" -ge 2 ] || die "--version needs a value"
            VERSION="$2"
            shift 2
            ;;
        --base-url)
            [ "$#" -ge 2 ] || die "--base-url needs a value"
            BASE_URL="${2%/}"
            shift 2
            ;;
        --check) CHECK_ONLY=true; shift ;;
        --uninstall) UNINSTALL=true; shift ;;
        --yes | -y) shift ;;
        --help | -h) usage; exit 0 ;;
        *)
            printf 'error: unknown option: %s\n' "$1" >&2
            usage >&2
            exit 2
            ;;
    esac
done

detect_platform() {
    case "$(uname -s)" in
        Linux) OS="linux" ;;
        Darwin) OS="macos" ;;
        MINGW* | MSYS* | CYGWIN*)
            die "this shell installer is for Linux and macOS; use install.ps1 on Windows"
            ;;
        *) die "unsupported operating system: $(uname -s)" ;;
    esac
    case "$(uname -m)" in
        x86_64 | amd64) ARCH="x64" ;;
        arm64 | aarch64) ARCH="arm64" ;;
        *) die "unsupported architecture: $(uname -m)" ;;
    esac
    if [ "$OS" = "linux" ] && [ "$ARCH" != "x64" ]; then
        die "unsupported platform: linux-$ARCH (the release ships linux-x64)"
    fi
    if [ "$OS" = "macos" ] && [ "$ARCH" != "arm64" ]; then
        die "unsupported platform: macos-$ARCH (the release ships macos-arm64)"
    fi
}

checksum_tool() {
    if command -v sha256sum >/dev/null 2>&1; then
        printf 'sha256sum'
    elif command -v shasum >/dev/null 2>&1; then
        printf 'shasum'
    else
        return 1
    fi
}

sha256_of() {
    local tool="$1" path="$2"
    if [ "$tool" = "sha256sum" ]; then
        sha256sum "$path" | awk '{print $1}'
    else
        shasum -a 256 "$path" | awk '{print $1}'
    fi
}

print_checks() {
    detect_platform
    local failed=0 tool
    for command in curl tar uname; do
        if command -v "$command" >/dev/null 2>&1; then
            info "$command: ok"
        else
            info "$command: missing"
            failed=1
        fi
    done
    if tool="$(checksum_tool)"; then
        info "$tool: ok"
    else
        info "sha256sum: missing (need sha256sum or shasum)"
        failed=1
    fi
    info "platform: $OS-$ARCH"
    if mkdir -p "$INSTALL_ROOT" 2>/dev/null && [ -w "$INSTALL_ROOT" ]; then
        info "install dir: ok ($INSTALL_ROOT)"
    else
        info "install dir: not writable ($INSTALL_ROOT)"
        failed=1
    fi
    if mkdir -p "$BIN_DIR" 2>/dev/null && [ -w "$BIN_DIR" ]; then
        info "launcher dir: ok ($BIN_DIR)"
    else
        info "launcher dir: not writable ($BIN_DIR)"
        failed=1
    fi
    return "$failed"
}

if [ "$CHECK_ONLY" = true ]; then
    if print_checks; then
        info "All prerequisites are available."
        exit 0
    fi
    die "some prerequisites are missing"
fi

if [ "$UNINSTALL" = true ]; then
    rm -f "$LAUNCHER"
    rm -rf "$INSTALL_ROOT"
    info "Uninstalled clinic-mail ($INSTALL_ROOT)."
    exit 0
fi

detect_platform
command -v curl >/dev/null 2>&1 || die "curl is required"
command -v tar >/dev/null 2>&1 || die "tar is required"
CHECKSUM_TOOL="$(checksum_tool)" || die "sha256sum or shasum is required"

resolve_latest() {
    local response
    if [ -n "${GH_TOKEN:-}" ]; then
        response="$(curl -fsSL -H "Authorization: Bearer ${GH_TOKEN}" \
            "https://api.github.com/repos/${REPO}/releases/latest")" \
            || die "could not resolve the latest release; pass --version"
    else
        response="$(curl -fsSL \
            "https://api.github.com/repos/${REPO}/releases/latest")" \
            || die "could not resolve the latest release; pass --version"
    fi
    printf '%s' "$response" \
        | sed -n 's/.*"tag_name": *"\([^"]*\)".*/\1/p' \
        | head -n 1 \
        | sed 's/^v//'
}

if [ -z "$VERSION" ]; then
    VERSION="$(resolve_latest)"
    [ -n "$VERSION" ] || die "could not determine the latest version; pass --version"
fi
VERSION="${VERSION#v}"
TAG="v$VERSION"
if [ -z "$BASE_URL" ]; then
    BASE_URL="$DEFAULT_BASE/$TAG"
fi
ASSET="$BIN-$VERSION-$OS-$ARCH.tar.gz"

if [ -x "$INSTALL_ROOT/$VERSION/$BIN" ]; then
    mkdir -p "$BIN_DIR"
    ln -sfn "$INSTALL_ROOT/$VERSION" "$INSTALL_ROOT/current"
    ln -sfn "$INSTALL_ROOT/current/$BIN" "$LAUNCHER"
    info "clinic-mail $VERSION already installed at $INSTALL_ROOT/$VERSION"
    info "Launcher: $LAUNCHER"
    exit 0
fi

WORK_DIR="$(mktemp -d "${TMPDIR:-/tmp}/clinic-mail-install.XXXXXX")"
cleanup() { rm -rf "$WORK_DIR"; }
trap cleanup EXIT

info "Downloading $ASSET from $BASE_URL"
if ! curl -fsSL "$BASE_URL/$ASSET" -o "$WORK_DIR/$ASSET"; then
    if command -v gh >/dev/null 2>&1 && [ -n "${GH_TOKEN:-}" ]; then
        gh release download "$TAG" --repo "$REPO" --pattern "$ASSET" \
            --dir "$WORK_DIR" >/dev/null || die "download failed: $ASSET"
    else
        die "download failed: $BASE_URL/$ASSET"
    fi
fi
curl -fsSL "$BASE_URL/SHA256SUMS" -o "$WORK_DIR/SHA256SUMS" \
    || die "could not download SHA256SUMS"

EXPECTED="$(awk -v asset="$ASSET" '$2 == asset || $2 == "*" asset {print $1}' \
    "$WORK_DIR/SHA256SUMS" | head -n 1)"
[ -n "$EXPECTED" ] || die "checksum for $ASSET not found in SHA256SUMS"
ACTUAL="$(sha256_of "$CHECKSUM_TOOL" "$WORK_DIR/$ASSET")"
if [ "$EXPECTED" != "$ACTUAL" ]; then
    die "checksum verification failed for $ASSET (expected $EXPECTED, got $ACTUAL)"
fi

mkdir -p "$WORK_DIR/extract"
tar -xzf "$WORK_DIR/$ASSET" -C "$WORK_DIR/extract"
EXECUTABLE="$(find "$WORK_DIR/extract" -type f -name "$BIN" -print -quit)"
[ -n "$EXECUTABLE" ] || die "the archive does not contain the $BIN executable"
chmod +x "$EXECUTABLE"
BUNDLE_DIR="$(dirname "$EXECUTABLE")"

mkdir -p "$INSTALL_ROOT"
rm -rf "${INSTALL_ROOT:?}/$VERSION"
mkdir -p "$INSTALL_ROOT/$VERSION"
cp -R "$BUNDLE_DIR/." "$INSTALL_ROOT/$VERSION/"
chmod +x "$INSTALL_ROOT/$VERSION/$BIN"
ln -sfn "$INSTALL_ROOT/$VERSION" "$INSTALL_ROOT/current"

mkdir -p "$BIN_DIR"
ln -sfn "$INSTALL_ROOT/current/$BIN" "$LAUNCHER"
info "Installed clinic-mail $VERSION in $INSTALL_ROOT/$VERSION"
info "Launcher: $LAUNCHER"
case ":$PATH:" in
    *":$BIN_DIR:"*) ;;
    *) warn "add $BIN_DIR to PATH to run clinic-mail from any shell" ;;
esac
info "Next: $BIN doctor --offline && $BIN serve"

#!/usr/bin/env bash
# Smoke-test a PyInstaller clinic-mail bundle (T22, S68).
#
# Usage: scripts/smoke_bundle.sh <bundle-dir>
# <bundle-dir> is the directory that contains the clinic-mail executable
# (normally dist/clinic-mail).
set -euo pipefail

BUNDLE_DIR="${1:-}"
if [ -z "$BUNDLE_DIR" ]; then
    echo "usage: $0 <bundle-dir>" >&2
    exit 2
fi
BUNDLE_DIR="$(cd "$BUNDLE_DIR" && pwd)"
BIN="$BUNDLE_DIR/clinic-mail"
if [ ! -x "$BIN" ]; then
    echo "error: executable not found: $BIN" >&2
    exit 2
fi

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
WORK_DIR="$(mktemp -d "${TMPDIR:-/tmp}/clinic-mail-smoke.XXXXXX")"
SERVER_PID=""
cleanup() {
    if [ -n "$SERVER_PID" ] && kill -0 "$SERVER_PID" 2>/dev/null; then
        kill "$SERVER_PID" 2>/dev/null || true
        wait "$SERVER_PID" 2>/dev/null || true
    fi
    rm -rf "$WORK_DIR"
}
trap cleanup EXIT

export CLINIC_HOME="$WORK_DIR/home"
export CLINIC_ADMIN_PASSWORD="smoke-demo-password"
export CLINIC_LLM_PROVIDER=fake
export CLINIC_EMBED_PROVIDER=fake
export CLINIC_API_PORT=23090

step() {
    echo "== $*"
    "$@"
}

step "$BIN" version
echo "== $BIN doctor --offline --json"
"$BIN" doctor --offline --json > "$WORK_DIR/doctor.json"
grep -q '"vector_index"' "$WORK_DIR/doctor.json"
if grep -q '"detail": "sqlite-vec"' "$WORK_DIR/doctor.json"; then
    echo "vector index: sqlite-vec"
elif [ "$(uname -s)" = "Darwin" ] && grep -q 'brute-force' "$WORK_DIR/doctor.json"; then
    echo "vector index: brute-force (accepted on macOS; sqlite-vec extension unavailable)"
else
    echo "error: sqlite-vec is not active in this bundle" >&2
    cat "$WORK_DIR/doctor.json" >&2
    exit 1
fi

step "$BIN" seed --demo-users
step "$BIN" kb index --embed fake
echo "== $BIN corpus verify (packaged data, outside the checkout)"
( cd "$WORK_DIR" && "$BIN" corpus verify )
echo "== $BIN eval --model fake --only SC-001 --no-gate"
"$BIN" eval --model fake --only SC-001 --no-gate --report "$WORK_DIR/eval.json" \
    2>&1 | tee "$WORK_DIR/eval.log"
grep -q '1/1' "$WORK_DIR/eval.log"
step "$BIN" chat --model fake --script "$REPO_ROOT/tests/fixtures/smoke.txt"

echo "== $BIN serve --port 23090 --model fake"
"$BIN" serve --port 23090 --model fake > "$WORK_DIR/serve.log" 2>&1 &
SERVER_PID=$!
HEALTH=""
for _ in $(seq 1 100); do
    if HEALTH="$(curl -fsS http://127.0.0.1:23090/api/v1/health 2>/dev/null)"; then
        break
    fi
    if ! kill -0 "$SERVER_PID" 2>/dev/null; then
        echo "error: the server exited during startup" >&2
        cat "$WORK_DIR/serve.log" >&2
        exit 1
    fi
    sleep 0.3
done
if [ -z "$HEALTH" ]; then
    echo "error: /api/v1/health did not answer" >&2
    cat "$WORK_DIR/serve.log" >&2
    exit 1
fi
echo "health: $HEALTH"
INDEX="$(curl -fsS http://127.0.0.1:23090/)"
case "$INDEX" in
    *"Ceibo Dental"*) echo "ui: served" ;;
    *)
        echo "error: the server did not return the built UI" >&2
        exit 1
        ;;
esac
kill "$SERVER_PID" 2>/dev/null || true
wait "$SERVER_PID" 2>/dev/null || true
SERVER_PID=""
echo "Bundle smoke test passed: $BUNDLE_DIR"

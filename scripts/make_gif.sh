#!/usr/bin/env bash
# Build docs/assets/demo.gif from the Playwright recording of the main flow.
# Usage: scripts/make_gif.sh [video.webm]
# The script is deterministic enough for a committed asset: 12 fps, 960 px
# wide, palette-based GIF, trimmed to the first 30 seconds and kept under 6 MB.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
INPUT="${1:-}"

if [[ -z "$INPUT" ]]; then
  INPUT="$(find "$ROOT/ui/test-results" -type f -name '*.webm' -printf '%T@ %p\n' 2>/dev/null \
    | sort -nr | head -n 1 | cut -d' ' -f2- || true)"
fi
if [[ -z "$INPUT" || ! -f "$INPUT" ]]; then
  echo "error: no Playwright video found; run 'pnpm -C ui exec playwright test capture --grep demo'" >&2
  exit 2
fi

FFMPEG="${FFMPEG:-}"
if [[ -z "$FFMPEG" ]]; then
  FFMPEG="$(command -v ffmpeg || true)"
fi
if [[ -z "$FFMPEG" ]]; then
  FFMPEG="$(cd "$ROOT" && uv run --no-sync python -c 'import imageio_ffmpeg; print(imageio_ffmpeg.get_ffmpeg_exe())')"
fi

OUT="$ROOT/docs/assets/demo.gif"
TMP="$OUT.tmp.gif"
mkdir -p "$(dirname "$OUT")"

render() {
  local fps="$1" width="$2"
  "$FFMPEG" -y -loglevel error -i "$INPUT" -t 30 \
    -vf "fps=${fps},scale=${width}:-1:flags=lanczos,split[s0][s1];[s0]palettegen=max_colors=160[p];[s1][p]paletteuse=dither=bayer:bayer_scale=4" \
    -loop 0 "$TMP"
}

render 12 960
if (( $(stat -c%s "$TMP") > 6 * 1024 * 1024 )); then
  echo "GIF above 6 MB at 960 px; retrying at 720 px and 10 fps" >&2
  render 10 720
fi
if (( $(stat -c%s "$TMP") > 6 * 1024 * 1024 )); then
  echo "error: GIF still above 6 MB" >&2
  rm -f "$TMP"
  exit 1
fi

mv "$TMP" "$OUT"
echo "Wrote $OUT ($(stat -c%s "$OUT") bytes) from $INPUT"

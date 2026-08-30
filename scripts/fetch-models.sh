#!/usr/bin/env bash
# Download the local ASR model used by the default (LIGHT) deployment mode.
#
#   vosk-model-small-en-us-0.15  ~40 MB, Apache-2.0, English, word timings.
#
# The model lands in apps/api/models/vosk-model-small-en-us-0.15/ and is
# ignored by git. Override the target with C2C_VOSK_MODEL_PATH.
set -euo pipefail

cd "$(dirname "$0")/.."
DEST="${C2C_VOSK_MODEL_PATH:-apps/api/models/vosk-model-small-en-us-0.15}"
NAME="vosk-model-small-en-us-0.15"

if [ -d "$DEST" ]; then
  echo "✓ $NAME already present at $DEST"
  exit 0
fi

mkdir -p "$(dirname "$DEST")"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

ZIP="$TMP/$NAME.zip"
echo "→ downloading $NAME …"

try_url() {
  local url="$1"
  echo "  trying: $url"
  if command -v curl >/dev/null 2>&1; then
    curl -fSL --retry 2 -o "$ZIP" "$url"
  else
    wget -O "$ZIP" "$url"
  fi
}

# 1) official alphacep mirror, 2) GitHub blob mirror
if try_url "https://alphacephei.com/vosk/models/$NAME.zip"; then
  :
elif try_url "https://api.github.com/repos/pbpavannaik/wordwise-vosk-model/raw/main/models/$NAME.zip"; then
  :
else
  echo "✗ automatic download failed. Download $NAME.zip manually from" >&2
  echo "  https://alphacephei.com/vosk/models (see README → LIGHT mode)," >&2
  echo "then unzip it into apps/api/models/$NAME/ and re-run the app." >&2
  exit 1
fi

echo "→ extracting …"
unzip -q "$ZIP" -d "$TMP"
if [ -d "$TMP/$NAME" ]; then
  mv "$TMP/$NAME" "$DEST"
else
  # some zips contain the files without a top-level folder
  mv "$TMP"/* "$DEST" 2>/dev/null || mv "$TMP"/.??* "$DEST"
  chmod 700 "$DEST" 2>/dev/null || true
fi

if [ ! -f "$DEST/am/final.mdl" ] && [ ! -f "$DEST/final.mdl" ]; then
  echo "✗ model extracted but Kaldi files not found — check the zip layout in $DEST" >&2
  exit 1
fi
echo "✓ model ready at $DEST"

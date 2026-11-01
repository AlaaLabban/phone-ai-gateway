#!/usr/bin/env bash
# Fetch the English voice. Whisper ('small', int8) downloads itself into models/whisper the first time
# the phone-ai container starts, so that first start needs network access.
set -euo pipefail
cd "$(dirname "$0")/.."
base=https://huggingface.co/rhasspy/piper-voices/resolve/main/en/en_US/hfc_female/medium
mkdir -p models/piper
for f in en_US-hfc_female-medium.onnx en_US-hfc_female-medium.onnx.json; do
  [ -s "models/piper/$f" ] || curl -fL -o "models/piper/$f" "$base/$f"
done
echo "piper voice ready in $(pwd)/models/piper"

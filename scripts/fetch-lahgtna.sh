#!/usr/bin/env bash
# Download the Arabic voice into models/hf-lahgtna so the phone-tts container can run with no network.
# This is the only step that needs one; the container itself runs with HF_HUB_OFFLINE=1 and network_mode none.
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p models/hf-lahgtna
docker compose build phone-tts
docker run --rm -u "$(id -u):$(id -g)" \
  -e HOME=/tmp -e HF_HOME=/models/hf-lahgtna -e HF_HUB_OFFLINE=0 -e TRANSFORMERS_OFFLINE=0 \
  -v "$PWD/models:/models" phone-tts:0.1 \
  python -c "from huggingface_hub import snapshot_download as get; [get(r) for r in ('oddadmix/lahgtna-omnivoice-v2', 'eustlb/higgs-audio-v2-tokenizer')]"
echo "arabic voice cached in $(pwd)/models/hf-lahgtna"

#!/usr/bin/env bash
# The Asterisk image ships no sound files: Playback() answers the call and then plays silence.
# Unpack the official English core sounds (ulaw) into ./sounds, which the compose file mounts.
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p sounds
curl -fL https://downloads.asterisk.org/pub/telephony/sounds/asterisk-core-sounds-en-ulaw-current.tar.gz \
  | tar -xz -C sounds
echo "core sounds unpacked into $(pwd)/sounds"

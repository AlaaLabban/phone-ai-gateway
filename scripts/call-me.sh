#!/usr/bin/env bash
# call-me.sh "<message>" - ring your phones and speak <message> twice in the Piper voice.
# The handset (100) and the iPhone softphones (101, 102) ring together; the first one answered stops the others.
# Unanswered: 2 retries, 5 minutes apart. Dialplan: [call-me-ring] and [call-me-say] in config/extensions.conf.
# Options (environment):
#   CALL_PHONES=all|app   app = only the Siperb softphone (101); default all
#   CALL_RETRIES=N        default 2
#   SPOOL_DIR=path        default: spool/ in this checkout
# Needs docker access, ffmpeg on the host, and the running phone-ai container.
set -euo pipefail
MSG="${1:?usage: call-me.sh \"message\"}"
SPOOL="${SPOOL_DIR:-$(cd "$(dirname "$0")/.." && pwd)/spool}"
case "${CALL_PHONES:-all}" in
  all) RING=call-me-ring ;;
  app) RING=call-me-ring-app ;;
  *) echo "CALL_PHONES must be all or app" >&2; exit 2 ;;
esac
RETRIES="${CALL_RETRIES:-2}"
[[ "$RETRIES" =~ ^[0-9]+$ ]] || { echo "CALL_RETRIES must be a number" >&2; exit 2; }
ID="call-me-$(date +%Y%m%d-%H%M%S)-$$"
# Piper's Python API, as phone_ai.py uses it: the CLI reading from stdin spoke only the first ~0.4 s of the text.
printf '%s' "$MSG" | docker exec -i phone-ai python -I -c '
import sys, wave
from piper import PiperVoice
v = PiperVoice.load("/models/piper/en_US-hfc_female-medium.onnx")
with wave.open(sys.argv[1], "wb") as w:
    v.synthesize_wav(sys.stdin.read(), w)
' "/var/spool/asterisk/replies/$ID.wav"
ffmpeg -nostdin -loglevel error -y -i "$SPOOL/replies/$ID.wav" -ar 16000 -ac 1 -f s16le "$SPOOL/replies/$ID.sln16"
rm -f "$SPOOL/replies/$ID.wav"   # Asterisk would pick the 22 kHz .wav over the .sln16 and play nothing
{
  echo "Channel: Local/s@$RING"
  echo 'CallerID: "Phone AI" <100>'
  echo 'WaitTime: 60'
  echo "MaxRetries: $RETRIES"
  echo 'RetryTime: 300'
  echo 'Context: call-me-say'
  echo 'Extension: s'
  echo 'Priority: 1'
  echo "Setvar: MSG=/var/spool/asterisk/replies/$ID"
} > "$SPOOL/callfiles-tmp/$ID.call"
mv "$SPOOL/callfiles-tmp/$ID.call" "$SPOOL/outgoing/$ID.call"   # a rename, so Asterisk never reads half a file
echo "queued $ID"

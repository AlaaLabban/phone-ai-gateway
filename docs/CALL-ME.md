# Call me

One command that phones you and speaks a message. Use it for "call me when the backup finishes": a script, a timer or an AI agent runs it when the thing happens.

```bash
scripts/call-me.sh "The backup finished and passed."
```

- The message is spoken twice in the English Piper voice, two seconds after you answer.
- The handset (100) and both softphones (101, 102) ring together. The first one answered stops the others, and an extension that is not registered is skipped.
- Each attempt rings for 50 seconds. If nobody answers there are two more, five minutes apart.
- The script prints `queued <id>` and returns; it does not wait for the call.

| Setting | Meaning | Default |
|---|---|---|
| `CALL_PHONES` | `all`, or `app` for the Siperb softphone only | `all` |
| `CALL_RETRIES` | extra attempts when unanswered | `2` |
| `SPOOL_DIR` | the spool folder, if it is not in this checkout | `spool/` |

```bash
CALL_PHONES=app CALL_RETRIES=0 scripts/call-me.sh "Time to leave."
```

Write the message for the ear: one or two plain sentences, the result first, with no symbols or paths.

## Ringing when a long job ends

```bash
if ./long-job.sh; then scripts/call-me.sh "The job finished."; else scripts/call-me.sh "The job failed."; fi
```

Cover the failure too, or silence will look like "still running".

## How it works

The script asks the running `phone-ai` container for the audio, converts it to 16 kHz with `ffmpeg`, and drops a call file into the spool the way every other ring-back does. `[call-me-ring]` in `config/extensions.conf` dials the phones and `[call-me-say]` plays the message. It needs `ffmpeg` on the host and permission to use Docker.

## Two traps

- **The call is answered but silent.** Asterisk prefers a `.wav` over a `.sln16` of the same name, and Piper's 22.05 kHz WAV cannot be played. The script deletes the WAV after converting it.
- **Only the first half-second is spoken.** The `piper` command reading from standard input did that here, so the script calls Piper's Python API, as the worker does.

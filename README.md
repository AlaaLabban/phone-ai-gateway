# phone-ai-gateway

Reach your local AI, and Claude, from an old landline phone. Pick up, ask a question, **hang up**. A few seconds later the phone rings back and a voice reads you the answer. It can also look things up in your own notes folder. An iPhone softphone, WhatsApp and Telegram are planned as further ways in to the same AI.

It is *voicemail in, ring-back out*, not a live call. That lets a slow, careful model answer instead of a fast, shallow one, and keeps speech-to-text and text-to-speech on your own hardware.

```
handset -> analog adapter (SIP) -> Asterisk -> faster-whisper -> brain -> Piper / Lahgtna -> Asterisk rings the phone
                                                                  |
                                         1  local model (planned) |  2  Claude via `claude -p`, can read your notes
                                         3  voice memo (no AI)    |
```

## What works today

| Feature | Status |
|---|---|
| Handset, HT801 adapter, Asterisk in Docker | Built, tested with a real handset |
| Voicemail in, ring-back out with local Whisper and Piper | Built, tested with a real handset |
| Extension 2: Claude through `claude -p`, with a daily cap | Built, tested with a real handset |
| Extension 3: voice memo that rings back after a delay you dial | Built, self-tested |
| Arabic replies in a Saudi-dialect voice (offline container) | Built, first real call worked |
| Answering from a notes folder | Built, self-tested |
| Saving a note with `*` on the ring-back, call log | Built, self-tested; `*` on a real handset not yet tried |
| Extension 1: local model | Planned |
| "Answer via speaker" | Planned |
| iPhone softphone, WhatsApp, Telegram | Planned, sketches in [docs/channels/](docs/channels/) |

See [docs/ROADMAP.md](docs/ROADMAP.md) for the order of work.

## Hardware

A tone-dialling analog phone and a Grandstream HT801 adapter for the retro look. **A plain SIP IP phone works too, is cheaper and needs no adapter, but is not retro.** Details in [docs/HARDWARE.md](docs/HARDWARE.md).

## Quick start

```bash
cp .env.example .env            # fill it in
scripts/render-config.sh        # writes config/pjsip.conf (git-ignored)
scripts/fetch-sounds.sh
scripts/fetch-models.sh
scripts/fetch-lahgtna.sh        # optional: Arabic voice
docker compose up -d --build
```

The full order, including the Claude bridge service, is in [docs/OPERATIONS.md](docs/OPERATIONS.md). If something is silent or never registers, start with [docs/TROUBLESHOOTING.md](docs/TROUBLESHOOTING.md). To let the AI read your notes, see [docs/NOTES-ACCESS.md](docs/NOTES-ACCESS.md).

## Layout

```
config/            Asterisk config (pjsip.conf is rendered from the .example)
phone-ai/          recording -> Whisper -> brain -> Piper -> ring-back call file
phone-tts/         offline Arabic voice container
claude-brain/      host-side bridge to the `claude -p` CLI, plus its systemd unit
scripts/           config rendering, model fetching, a pre-commit check for stray secrets
docs/              design, hardware, operations, notes access, roadmap, channel sketches
```

The pieces communicate through files in a spool folder, written atomically, so each can be restarted on its own. That `<id>.q` in, `<id>.a` out contract is also how another AI agent can be plugged in as a brain.

## Keeping your own setup private

Your addresses, SIP secret, Claude login and notes never belong in the repository: they live in `.env`, `brain.env` and the folders git ignores. Run `git config core.hooksPath .githooks` once so `scripts/check-secrets.sh` checks every commit.

## License

MIT, see [LICENSE](LICENSE).

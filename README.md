# phone-ai-gateway

Reach your local AI, and Claude, from an old landline phone. Pick up, ask a question, **hang up**. A few seconds later the phone rings back and a voice reads you the answer. It can also look things up in your own notes folder. The same AI can be reached from an iPhone softphone, which gets the ring-back as a real call, and from Telegram voice notes; WhatsApp is planned.

It is *voicemail in, ring-back out*, not a live call. That lets a slow, careful model answer instead of a fast, shallow one, and keeps speech-to-text and text-to-speech on your own hardware.

```
handset -> analog adapter (SIP) -+
iPhone softphone (SIP over TLS) -+-> Asterisk -> faster-whisper -> brain -> Piper / Lahgtna -> rings back the device that called
Telegram voice note -------------+                                   |                       -> or a voice note back in Telegram
                                         1  local model (planned)    |  2  Claude: one-shot `claude -p`, or Claude Code chats
                                         3  voice memo (no AI)       |     that also show up in the Claude app
```

## What works today

| Feature | Status |
|---|---|
| Handset, HT801 adapter, Asterisk in Docker | Built, tested with a real handset |
| Voicemail in, ring-back out with local Whisper and Piper | Built, tested with a real handset |
| Extension 2: Claude through `claude -p`, with a daily cap | Built, tested with a real handset |
| Extension 2 as Claude Code chats visible in the Claude app, `*` to approve each action ([docs](docs/CLAUDE-CHATS.md)) | Built, self-tested |
| Extension 3: voice memo that rings back after a delay you dial | Built, self-tested |
| Arabic replies in a Saudi-dialect voice (offline container), only when the caller asks for them | Built, first real call worked |
| Answering from a notes folder | Built, self-tested |
| Saving a note with `*` on the ring-back, call log | Built, self-tested; `*` on a real handset not yet tried |
| iPhone softphone via Siperb, ring-back to the iPhone ([docs](docs/channels/softphone.md)) | Built, tested from the iPhone |
| iPhone softphone via Groundwire, direct audio | Configured, not yet tested |
| Telegram voice notes in, voice notes out ([docs](docs/channels/telegram.md)) | Built, self-tested; not yet run against Telegram |
| `scripts/call-me.sh "message"`: rings every phone at once and speaks it ([docs](docs/CALL-ME.md)) | Built, tested with the handset and the iPhone ringing together |
| Extension 1: local model | Planned |
| "Answer via speaker" | Planned |
| WhatsApp | Planned, sketch in [docs/channels/whatsapp.md](docs/channels/whatsapp.md) |
| Missed-day call for [health-tracker](https://github.com/AlaaLabban/health-tracker): every phone rings when yesterday's log is empty | Built, a real reminder call was answered |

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

The full order, including the Claude bridge service, is in [docs/OPERATIONS.md](docs/OPERATIONS.md). The iPhone softphones and the Telegram bot are optional extras, each with its own page in [docs/channels/](docs/channels/). If something is silent or never registers, start with [docs/TROUBLESHOOTING.md](docs/TROUBLESHOOTING.md). To let the AI read your notes, see [docs/NOTES-ACCESS.md](docs/NOTES-ACCESS.md).

## Layout

```
config/            Asterisk config (the pjsip_*.conf files are rendered from their .example templates)
phone-ai/          recording or voice note -> Whisper -> brain -> Piper -> ring-back call file or Telegram voice note
phone-tts/         offline Arabic voice container
claude-brain/      host-side bridge to Claude: one-shot `claude -p` or Remote Control chats, hooks, systemd unit
telegram/          the Telegram bot and its systemd unit
systemd/           timer that keeps the SIP TLS certificate fresh
scripts/           the call-me command, config rendering, model fetching, TLS certificate sync, a pre-commit check for stray secrets
docs/              design, hardware, operations, notes access, Claude chats, roadmap, channels
```

The pieces communicate through files in a spool folder, written atomically, so each can be restarted on its own. That `<id>.q` in, `<id>.a` out contract is also how another AI agent can be plugged in as a brain.

## Related

[health-tracker](https://github.com/AlaaLabban/health-tracker) is a self-hosted daily health log on Telegram. When a day goes unlogged, it uses this Asterisk to ring every phone at once (the `[tracker-ring]` and `[tracker-missed]` contexts in `config/extensions.conf`).

## Keeping your own setup private

Your addresses, SIP secrets, bot token, Claude login and notes never belong in the repository: they live in `.env`, `brain.env`, `bot.env` and the folders git ignores. Run `git config core.hooksPath .githooks` once so `scripts/check-secrets.sh` checks every commit.

## License

MIT, see [LICENSE](LICENSE).

# Roadmap

Nothing below exists yet. The built features are in the status table of the [README](../README.md).

## 1. Finish the phone

- **Digit 1, a local model.** A fully local brain on the server. It needs a local LLM first; on a CPU-only box a 7 to 8 B model gives a few tokens per second, and adding memory bandwidth helps the most.
- **"Answer via speaker".** Play the reply on the server's own speaker instead of ringing. It needs a keypad fallback, because Whisper can mishear the phrase, and the player has to run on the host, not in the Asterisk container.
- **Arabic on request.** Reply in Arabic only when the spoken prompt asks for it ("reply in Arabic"), otherwise in English even if the question was Arabic. Today the pipeline follows the language Whisper detects.
- **Optional PIN.** A keypad PIN that unlocks a stricter notes tier, for households where the phone is shared.
- A real-handset test of the `*` confirmation for saving notes.

## 2. More ways to reach the same AI

The phone is the first channel. The next ones talk to the same bridge, so a new channel is an adapter, not a rewrite:

| Channel | Design |
|---|---|
| iPhone softphone | [channels/softphone.md](channels/softphone.md) |
| WhatsApp | [channels/whatsapp.md](channels/whatsapp.md) |
| Telegram | [channels/telegram.md](channels/telegram.md) |

Other ideas: a local web page, a Matrix or Signal bridge, and an MCP server so other agents can call the notes lookup directly.

### Other AI agents

The bridge's contract is agent-neutral: a `<id>.q` file in, a `<id>.a` file out. Another agent is another process honouring the same contract. Claude is the first; a local model on digit 1 is the second.

## 3. Hardware and cost

- **IP phone instead of the retro handset.** A SIP IP phone registers straight to Asterisk with no adapter. It is the cheaper route and has no retro look; the dialplan is unchanged. See [HARDWARE.md](HARDWARE.md).
- A speaker or Bluetooth/USB audio device on the server for speaker routing.

## 4. Nice to have

Per-extension personalities, a morning-brief ring, ringing the phone for server alerts, scheduled "remind me at five" rings, Home Assistant voice control, a short Q&A memory across calls, a retry or push fallback when a ring-back is not answered, and a "repeat" key after an answer.

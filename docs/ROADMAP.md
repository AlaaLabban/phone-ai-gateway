# Roadmap

Nothing below exists yet. The built features are in the status table of the [README](../README.md).

## 1. Finish the phone

- **Digit 1, a local model.** A fully local brain on the server. It needs a local LLM first; on a CPU-only box a 7 to 8 B model gives a few tokens per second, and adding memory bandwidth helps the most.
- **"Answer via speaker".** Play the reply on the server's own speaker instead of ringing. It needs a keypad fallback, because Whisper can mishear the phrase, and the player has to run on the host, not in the Asterisk container.
- **Optional PIN.** A keypad PIN that unlocks a stricter notes tier, for households where the phone is shared.
- Real-handset tests of the `*` confirmations: saving a note, and approving an action in a Claude chat.
- Groundwire tested from Wi-Fi and from mobile data, with push.
- The Telegram bot run against Telegram itself.

## 2. More ways to reach the same AI

Every channel talks to the same pipeline, so a new one is an adapter, not a rewrite: it drops a recording or text plus a `.done` marker naming its origin, and `deliver()` sends the answer back the same way.

| Channel | Status |
|---|---|
| iPhone softphone | Siperb built; Groundwire configured ([channels/softphone.md](channels/softphone.md)) |
| Telegram | Built ([channels/telegram.md](channels/telegram.md)) |
| WhatsApp | Planned ([channels/whatsapp.md](channels/whatsapp.md)) |

Other ideas: a local web page, a Matrix or Signal bridge, and an MCP server so other agents can call the notes lookup directly.

### Other AI agents

The bridge's contract is agent-neutral: a `<id>.q` file in, a `<id>.a` file out. Another agent is another process honouring the same contract. Claude is the first; a local model on digit 1 is the second.

## 3. Hardware and cost

- **IP phone instead of the retro handset.** A SIP IP phone registers straight to Asterisk with no adapter. It is the cheaper route and has no retro look; the dialplan is unchanged. See [HARDWARE.md](HARDWARE.md).
- A speaker or Bluetooth/USB audio device on the server for speaker routing.

## 4. Nice to have

Per-extension personalities, a morning-brief ring, hooking server alerts up to [call-me](CALL-ME.md), scheduled "remind me at five" rings, Home Assistant voice control, a short Q&A memory across calls, a retry or push fallback when a ring-back is not answered, and a "repeat" key after an answer.

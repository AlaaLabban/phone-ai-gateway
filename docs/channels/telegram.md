# Channel: Telegram

Status: **built and self-tested through the pipeline**; the bot itself has not yet run against Telegram.

## Idea

A private Telegram bot as a front door to digit 2. Send a voice note (or type), and the answer comes back in the same chat as a **voice note with the text as its caption**.

A live call from a phone app loses whatever the network drops on the way, and a message that is cut off or garbled cannot be recovered. A voice note is recorded on the phone and uploaded whole, so the server hears exactly what was said.

## How it works

- `telegram/phone_bot.py` (stdlib only, runs on the host as `phone-bot.service`) **long-polls** the Bot API. The server makes outbound HTTPS calls only, so nothing at home has to be reachable from the internet.
- A voice note or text from `CHAT_ID` becomes `spool/inbox/<time>-t<message id>-b2.ogg` (or `.txt`) plus a `.done` marker holding `|telegram`, the same hand-off a phone call uses. The bot reacts 👀 to show it was taken. Messages from any other chat are ignored and logged.
- `phone_ai.py` treats it as a digit-2 call: Whisper for a voice note (a typed message skips it), then the brain, then the voice. Because the origin is `telegram`, `deliver()` does not ring anything. It encodes the spoken reply as Ogg/Opus at 32 kbps (Telegram's voice-note format) into `spool/telegram/<id>.ogg`, with `<id>.json` holding the text, language and any confirmation id.
- The bot sends that as a voice note replying to the original message. A reply longer than a caption allows is sent as a separate text message.
- **Approvals:** when Claude wants to act ([CLAUDE-CHATS.md](../CLAUDE-CHATS.md)), or proposes a note, the message carries **✅ Allow / ❌ Refuse** buttons. They write the same `spool/confirm/<id>.ok` file that `*` on a ring-back writes, or `.no` for a refusal, and the spoken prompt says "Tap Allow or Refuse" instead of "press star".
- "Reply in Arabic" works the same as on the phone. Same daily cap and the same chats as calls.

## Install

1. Create a **new** bot with @BotFather.
2. `sudo cp telegram/bot.env.example /etc/phone-ai-gateway/bot.env`, `chmod 600`, fill in `CHAT_ID` and `SPOOL_DIR`, then `sudo telegram/set-token.sh` (asks for the token without echoing it).
3. Fill in `telegram/phone-bot.service`, copy it to `/etc/systemd/system/`, `systemctl enable --now phone-bot`.
4. Send `/start`, then a voice note.

## Things worth knowing

- Bot chats are not end-to-end encrypted: the question and answer pass through Telegram's servers. Decide which notes you are happy to have answered this way.
- If your connection resets IPv6 connections to Telegram, set `FORCE_IPV4=1`.
- Voice notes are deleted after transcription and reply files after two hours, as for calls.

> Status: self-tested with brain 1 (no Claude): a typed message got an Opus reply in 0.3 s, and that reply fed back in as a voice note was transcribed by Whisper in 3.1 s and answered with a valid Opus file. The bot has not yet been run against Telegram itself.

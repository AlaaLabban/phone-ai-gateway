# Channel: Telegram

Status: **planned, not built.**

## Idea

A private Telegram bot. Text or voice message in, answer out, through the same bridge as the phone.

## Why it is the easiest remote channel

The Bot API supports **long polling** (`getUpdates`): your server makes an outbound HTTPS call and asks for new messages. Unlike a webhook, nothing at home has to be reachable from the internet, so there is no port to open.

## Sketch

- Create a bot with BotFather and keep its token in a root-owned env file, like `brain.env`.
- The bot answers only your own numeric Telegram user ID and ignores everyone else.
- A voice note is downloaded, transcribed locally, then deleted; only the text goes to the brain.
- A proposed note is confirmed with inline buttons ("Save" / "Cancel").

## Things to check

- Bot chats are not end-to-end encrypted, so decide which notes you are happy to answer over Telegram.
- How the optional PIN would work in a chat: a session unlock command, or a prefix per question.
- Rate limits and a daily cap shared with the other channels.

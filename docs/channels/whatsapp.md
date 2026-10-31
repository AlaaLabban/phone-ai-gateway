# Channel: WhatsApp

Status: **planned, not built.**

## Idea

Send a text or a voice note to a WhatsApp number and get the answer in the same chat. A voice note takes the same path as a phone recording: transcribe, ask the brain, reply with text (and optionally a voice note).

## Which API

The supported route is the **WhatsApp Business Platform (Cloud API)**. It needs a business account and a registered phone number, and delivers messages to an HTTPS webhook. Libraries that drive a personal account's web session break the platform terms and can get the number banned, so they are not an option.

## Sketch

- A small receiver behind HTTPS verifies the platform's signature on every request and answers only your own number.
- It turns each message into a text `.q` file for the bridge and sends the `.a` file back as the reply.
- A proposed note is confirmed with a reply button ("Save" / "Cancel") instead of `*`.

## Things to check

- The webhook has to be reachable from the internet, which is the one thing in this project that is not LAN-only. Keep the receiver tiny and separate from everything else on the server.
- Message content passes through Meta's servers, so decide which notes you are happy to answer over WhatsApp.
- Pricing and template rules for the first message in a 24-hour window.

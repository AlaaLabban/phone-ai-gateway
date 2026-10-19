# Prior art

Notes from a search done in October 2026, before building anything.

## What exists

Every build found so far is a **live conversation**:

- Rotary-phone or desk-phone projects that wire a Raspberry Pi, or a Grandstream HT801, to a chat model and talk in real time.
- Asterisk-based sidecars that stream audio through speech-to-text, a model and text-to-speech during the call, for example `ipbx-agent` and `asterisk-ai-voice-agent`.

They are impressive, and they all carry the same constraint: the answer has to arrive within a second or two, so the model has to be small, fast or remote.

## What this project does differently

No **callback-style** build turned up. Here the caller leaves a message and the server calls back when the answer is ready. That trades immediacy for model quality and for a much simpler audio path, and it is the part of the design that appears to be new.

## What is borrowed

- Asterisk, PJSIP and call files for the telephony side.
- faster-whisper and Piper for local speech.
- The Grandstream ATA pattern for putting a retro handset on SIP.

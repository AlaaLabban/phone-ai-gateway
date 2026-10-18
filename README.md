# phone-ai-gateway

Reach your own AI from an old landline phone. Pick up, ask a question, hang up. A few seconds later the phone rings back and a voice reads you the answer.

It is *voicemail in, ring-back out*, not a live call. That lets a slow, careful model answer instead of a fast, shallow one, and it keeps the audio on your own hardware.

```
handset -> analog adapter (SIP) -> Asterisk -> speech-to-text -> an AI -> text-to-speech -> Asterisk rings the phone back
```

## Status

Design stage. Nothing is built yet; `docs/DESIGN.md` has the plan.

## Goals

1. **Make a local AI easy to reach.** A phone is the simplest interface there is.
2. **Local by default.** Audio is transcribed and spoken on your own server.
3. **Nothing personal in the repository.** Addresses, passwords and notes stay in files that are never committed.

## License

MIT, see [LICENSE](LICENSE).

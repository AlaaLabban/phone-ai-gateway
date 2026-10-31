# Channel: iPhone softphone

Status: **planned, not built.**

## Idea

A SIP app on the iPhone registers to the same Asterisk as an extra extension, so you can leave the same voicemail-style messages from your pocket and get the ring-back on the phone you carry.

## Setup sketch

- Add a second extension (for example `101`) with its own secret in `pjsip.conf.example`.
- Away from home, connect through a VPN (WireGuard or similar) to the LAN address; SIP itself stays on the LAN.
- Use TLS and SRTP if the app supports them.
- The same digits, brains and options work as on the handset. A softphone sends DTMF, so the `*` confirmation for saving notes works too.

## Things to check before building

- **Ring-back to a backgrounded app.** iOS suspends background apps, and an incoming call normally needs a VoIP push (CallKit/PushKit), which Asterisk does not send. The ring-back may not ring. Fallback: a push notification that opens the app, or the reply as text.
- Codecs: the pipeline works with 8 kHz telephone audio, so wideband adds only transcoding.
- Which app to recommend. Anything with SIP, TLS, SRTP and push is a candidate; none has been tried.

# Channel: iPhone softphone

Status: **Siperb works end to end** (extension 101: dial 2 or 3 from the app, hang up, the iPhone rings back with the answer). **Groundwire is configured but not yet tested** (extension 102).

## Idea

An iPhone app registers to the same Asterisk as an extra extension. It gets the same menu as the handset (`1`, `2`, `3`, the test numbers, and intercom `100`/`101`/`102`), and the ring-back goes to **the device the call came from**, as a real incoming call that rings even when the phone is locked.

That last part is the hard bit. iOS suspends background apps, so an incoming call needs an Apple VoIP push, which Asterisk cannot send. Both apps below solve it with their own push service.

## How the ring-back finds the right device

Each app arrives in its own dialplan context (`[from-siperb]`, `[from-groundwire]`), which sets an inherited `ORIGIN` variable and jumps into the normal `[from-phone]` menu. On hang-up the `h` extension writes `<delay>|<origin>` into the `.done` marker. `phone_ai.py` maps the origin through `ORIGINS` to a channel (`PJSIP/101`, `PJSIP/102`, otherwise the handset's `PJSIP/100`), and every reply for that call (the answer, a voice memo, a confirmation call, the error message) rings that channel.

## Option 1: Siperb (free)

Siperb's free app includes VoIP push. The working set-up is an **Outbound Registration** connection: Siperb's SBC connects *to* your Asterisk over TLS and registers as extension 101 on the app's behalf.

1. In `.env`, set `PUBLIC_IP` and `SIPERB_PASSWORD`, then run `scripts/render-config.sh`. It writes `pjsip_tls.conf` and `pjsip_siperb.conf`. Put a certificate and key at `config/keys/sip.pem` and `sip.key` (Siperb does not validate it, so a self-signed one is enough to start).
2. On the router, forward **TCP 5061** to the server. Restrict the source to Siperb's SBC address if your router can.
3. In Siperb: *Settings → Connections → new connection*, type **Outbound Registration**. Registrar `<your domain>:5061`, SIP user and auth user `101`, the password from step 1, transport **TLS**, dial pattern *Catch All*. Under the registration settings, set the allowed source to your public IP as a `/32`.
4. Dial `600` from the app for an echo test, then `2`.

The media path is iPhone ↔ Siperb's SBC ↔ your Asterisk, so every packet takes a detour through Siperb's region.

### Traps found on the way

- **Inbound Registration does not work for this.** The app registers fine, but every call *from* Asterisk to the app gets `404`, whatever user, number or domain is used, and routing through Siperb's domain gets `403 Preload Route denied`. Use Outbound Registration.
- **Siperb offers plain RTP towards the PBX.** The leg to the app is DTLS-SRTP, but the SBC's leg to Asterisk is plain RTP/AVP with no ICE. `webrtc=yes` on the endpoint makes every RTP send fail, which is why the template sets `media_encryption=no`, `ice_support=no`, `use_avpf=no` and `rtcp_mux=no`.
- **Use the literal public IP in `external_*_address`.** With split-horizon DNS, your domain resolves to the LAN address on the server itself, which puts the private address in the SDP and the audio goes nowhere.
- **If your provider changes your public IP**, both `PUBLIC_IP` (re-render, restart Asterisk) and the allowed source in Siperb must follow. The signature: 101 still shows as registered, but every call to the app gets `100 Giving it a try` then `403 Forbidden` from the SBC within about two seconds, and the iPhone shows nothing. `scripts/public_ip_watch.py` (run every five minutes by `systemd/public-ip-watch.timer`) automates both: it rewrites `PUBLIC_IP`, re-renders the config and restarts Asterisk between calls, and with a Siperb token (`scripts/set-siperb-token.sh`) it also updates Siperb's allowed source. Siperb's API is undocumented, so that part can break if Siperb changes its settings page; without a token you get an alert telling you what to change by hand.
- No RTP port forward was needed: Asterisk sends first, and the NAT lets the SBC's replies back in.
- Siperb's connection form can reset fields you typed when it re-renders. Re-check every field just before saving.

## Option 2: Groundwire (paid once)

Acrobits' Groundwire sends call set-up through Acrobits' SIPIS push servers (they register on the app's behalf while it is in the background), but **the audio flows straight** between the iPhone and your Asterisk, as SRTP. That removes Siperb's detour.

1. In `.env`, set `GROUNDWIRE_PASSWORD` (and `PUBLIC_IP`), re-run `scripts/render-config.sh`.
2. Groundwire and SIPIS check the TLS certificate, so serve a real one for your domain at `config/keys/sip.pem` and `sip.key`. If Traefik already renews one, `scripts/tls_sync.py` (with `systemd/asterisk-tls-sync.timer`) copies it there daily and restarts Asterisk when it changes and no calls are up.
3. On the router, forward TCP 5061 and the RTP range (UDP 10000–10100) to the server. The phone's address changes on mobile data, so the forward cannot be locked to one source.
4. In Groundwire: username and auth user `102`, domain `<your domain>:5061`, transport **TLS**, SRTP on, push on.
5. Test on home Wi-Fi first, then on mobile data: `600`, then `2`.

Turning push on hands the extension's credentials to Acrobits over HTTPS, which is how SIPIS registers for the app.

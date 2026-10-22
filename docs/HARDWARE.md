# Hardware

## What the build needs

| Part | Choice | Why |
|---|---|---|
| Phone | A tone-dialling analog phone with an RJ11 jack, line-powered, with a ring-volume switch | Any plain analog phone works; the ring must be loud enough to hear from another room. |
| Adapter (ATA) | Grandstream HT801, one port | One phone needs one port. The two-port HT802 offers nothing here. |
| Server | Any always-on Linux box with Docker | Asterisk, the speech worker and (optionally) the voice container all run as containers. |
| Network | Ethernet from the adapter to the LAN | The adapter has no Wi-Fi. Put it near the phone or use a long phone cable. |

Buy the adapter from a seller you trust. A listing with no reviews, a generic brand and nonsensical specifications is a reason to check the label and firmware on arrival, or to walk away.

## The one real risk: ring loudness

An electronic ringer on a cheap phone can be quiet, and the ring-back is the only signal that an answer is ready. Test it at the *High* setting in the room the phone will live in before committing to the phone, and keep the return window open until you have.

## IP phone instead (cheaper, not retro)

A SIP **IP phone** registers to Asterisk directly, so the adapter and the analog handset both drop out of the bill of materials. It is cheaper and simpler and has no retro look; everything in the dialplan stays the same.

Be careful not to mix the two up: a desk IP phone is *not* an adapter and cannot take a retro handset. You buy either the handset plus the adapter, or the IP phone.

## Checklist when the adapter arrives

1. Ring test at *High*, in the final room.
2. Confirm that keypad tones reach Asterisk. The leading digit picks the brain, so tone dialling and RFC 2833 DTMF must both work.
3. Check that the power plug fits your sockets.
4. Give the adapter a DHCP reservation. The PJSIP `identify` rule matches its address, so if the address ever changes the phone silently stops working.
5. Change the adapter's default admin password.

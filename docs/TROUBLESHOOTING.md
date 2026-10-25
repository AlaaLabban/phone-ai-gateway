# Troubleshooting

Each entry is something that actually went wrong while building this, with the cause.

## The call is answered but there is silence

**The Asterisk image ships no sound files.** `Playback()` answers and then plays nothing. Run `scripts/fetch-sounds.sh`; the compose file mounts `./sounds` at `/var/lib/asterisk/sounds`.

## The phone stops working after an Asterisk restart

The adapter only re-registers on its own timer, and a restart used to wipe the registration. Two things were needed:

- In `asterisk.conf` the `[directories]` stanza is a **template** (`(!)`) until that suffix is removed, so `astdbdir` was ignored. With it removed and `astdbdir` pointing into the mounted spool, registrations survive a restart.
- The address-of-record caps expiry at 300 s so a lost registration heals quickly.

Right after a restart the contact shows `NonQual` for up to 30 s. That is normal.

## The adapter never registers

The **Account Active** box in its web UI is unticked by default. Tick it, then *Save and Apply* and confirm the reboot. Every reboot logs the web UI out.

## The first word of the reply is cut off

Lifting the handset to the ear takes a moment, so the first second of a ring-back is missed. The `[replies]` context waits two seconds after answer before it plays anything.

## Every message logs "no recording, skipped"

`Record()` **deletes the file when the caller hangs up** unless the `k` option is set, and hanging up is exactly how a message ends here. The dialplan uses `Record(...,0,300,kq)`; `q` silences Record's own second beep.

Lesson: a self-test that drops files straight into the inbox skips the dialplan. Always finish with a real call.

## Digits pressed during a prompt are ignored

Digits pressed during `Playback()` are dropped. That is why the beep after a recording is the *prompt of the first `Read()`*, which does accept digits.

## `av.open() got an unexpected keyword argument 'metadata_errors'`

faster-whisper 1.2.1 passes a keyword that `av` 19 rejects when it opens a file, and `pip` resolves `av` 19. The worker decodes audio itself with `av` and hands faster-whisper a float32 array. Do not pin `av` and do not simplify this back to passing a path.

## Host Python cannot install the speech packages

A very new host Python can lack wheels for them. That is the reason the worker runs in a container.

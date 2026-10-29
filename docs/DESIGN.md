# Design

## The idea

Pick up the handset, say what you want, **hang up**. The server turns the recording into text, a model answers, a voice speaks the answer, and the phone **rings back**. Pick up and listen.

It is asynchronous (voicemail in, ring back out), not a live conversation.

## Why asynchronous

The server is an ordinary CPU-only mini PC with no useful GPU, shared with other services. It cannot answer a live phone call in about a second with a good model. Dropping the real-time deadline removes the problem:

- a bigger, slower, smarter model becomes usable,
- the ring itself is the "done" signal, so nobody listens to silence while the model thinks,
- there is no echo, barge-in or turn-taking logic to get right.

Hanging up is also the end-of-message marker, which removes the need for silence detection or a "press # when finished" convention.

## Pipeline

1. The phone registers with Asterisk through an analog telephone adapter (ATA) as a SIP extension.
2. The leading digit dialled picks the brain. The caller talks, then hangs up.
3. Asterisk writes the recording and drops a marker file when the call ends.
4. A worker transcribes the audio (faster-whisper), asks the chosen brain, and speaks the reply (Piper).
5. The worker queues an Asterisk **call file**; Asterisk rings the phone and plays the reply after a short pause.

The pieces talk to each other through files in a spool directory, written atomically (write to a staging directory, then `rename`), so no component ever reads a half-written file and any of them can be restarted independently.

## Extension map

The first digit dialled chooses the brain. The rest of the pipeline is identical, so a brain is just "text in, text out".

| Digit | Brain | Notes |
|---|---|---|
| `1` | A local model on the server | Fully private. Needs a local LLM, which does not exist yet. |
| `2` | Claude, through the official `claude -p` CLI run headless on the server | Logged in normally with your own subscription. Only the transcript text leaves the machine. |

Claude is run with minimal settings: no MCP servers, no saved session, a system prompt that asks for short plain-text spoken answers, a timeout and a daily call cap. Without a notes folder it gets no tools at all; with one it gets read-only tools in that folder ([NOTES-ACCESS.md](NOTES-ACCESS.md)). Use your own login only; do not serve other people's requests through it.

## Delivery

By default the phone rings back and the reply is played on the handset. A caller can ask for **"answer via speaker"** at the end of the message: no ring, and the reply plays on the server's own speaker instead. Because speech-to-text can mishear a fixed phrase, a keypad digit pressed before hanging up is planned as a fallback. The phrase is stripped before the text reaches the model.

Hands-free talking is deliberately dropped. The real need is only to *hear the answer aloud without holding the handset*, and a speaker on the server covers that without a speakerphone.

## Phone hardware options

The retro handset plus an analog adapter (a Grandstream HT801) is the chosen look: it keeps the real ring and the feel of a landline.

**A plain SIP IP phone would work just as well.** It registers straight to Asterisk, needs no adapter, and is cheaper, but it has no retro look. The dialplan, the extensions and the ring-back behave the same either way, because the adapter only supplies the analog leg of the call.

## Where the server runs

Asterisk runs in Docker on the same machine and listens on the LAN address only. SIP does not need to be, and should not be, reachable from the internet.

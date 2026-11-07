# Arabic voice

English replies use Piper in the worker. Arabic needed its own audition, because the Arabic voices that run fast on a CPU sound poor.

## What was tried (local only, nothing sent to a cloud TTS)

| Voice | Result |
|---|---|
| **Piper** `ar_JO-kareem` (medium) | The only Arabic voice Piper offers. Fast (about 3 s for 11 s of audio) but rejected on quality. |
| **Meta MMS** `facebook/mms-tts-ara` | Real-time factor about 0.18 on 8 threads. Rejected on quality; its licence is CC-BY-NC, personal use only. |
| **Lahgtna** (an OmniVoice fork) | The only acceptable voice, and the one used. Saudi dialect. |

## Using Lahgtna

- The dialect is selected with `language="saudi lahgtna"`, **not** with an `instruct` item. `instruct` only accepts gender, age, pitch and accent items and raises `ValueError` on anything else.
- Lahgtna has no fixed voice list. `instruct` combines gender, age and pitch, so there are roughly 50 designs, plus an automatic voice that varies with the seed. A menu of 13 candidates was generated with one fixed sentence and seed, and one was picked: `instruct="female, young adult, moderate pitch"`, `num_step=16`.
- **A fixed seed (`torch.manual_seed(0)`) is set before every utterance**, otherwise the voice changes from call to call.
- Speed on 8 CPU threads: a real-time factor of about 3.1 to 3.3, so a 6 to 9 s answer takes 20 to 30 s to synthesise. That suits the ring-back design, where nobody is waiting on the line.
- The telephone line is 8 kHz, so compare candidate voices on the 8 kHz versions, not the 24 kHz originals.

## How it is wired

The voice runs in its own container, `phone-tts`, with `network_mode: none`, so it cannot reach the network at all. It watches a spool directory for `<id>.t` (JSON text) and answers with `<id>.wav` (24 kHz) or `<id>.err`. The model cache is copied in ahead of time and `HF_HUB_OFFLINE=1` is set, so nothing is downloaded at run time (`scripts/fetch-lahgtna.sh` does the one-time fetch).

The voice is used only when the caller asks for an Arabic answer ("reply in Arabic", "رد علي بالعربي"); otherwise the reply is English even if the question was spoken in Arabic. The phrase is stripped before the question reaches the model.

Expect roughly 40 to 60 s from hanging up to the ring for an Arabic answer, against about 10 s for English.

The Arabic answers are serial: the worker blocks on the voice, so a second call waits behind the first.

## Licences

Check the licence of the model weights and of the tokenizer they pull in before using this for anything beyond personal use.

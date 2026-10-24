"""Phone AI pipeline: recorded message -> faster-whisper -> brain -> Piper -> ring-back call file.

Watches INBOX for `<id>.done` markers written by Asterisk's `h` extension, transcribes
`<id>.wav`, builds a reply, speaks it, and queues an Asterisk call file that rings the phone.
The brain is an echo placeholder until a real model exists (see think()).
"""
import json
import os
import re
import time
import wave
import glob
import traceback

import av
import numpy as np
from faster_whisper import WhisperModel
from piper import PiperVoice

SPOOL = "/var/spool/asterisk"
INBOX = f"{SPOOL}/inbox"
REPLIES = f"{SPOOL}/replies"
OUTGOING = f"{SPOOL}/outgoing"
STAGING = f"{SPOOL}/callfiles-tmp"
BRAIN_DIR = f"{SPOOL}/brain"
BRAIN_WAIT_SECONDS = 120
VOICE = "/models/piper/en_US-lessac-medium.onnx"
WHISPER_MODEL = os.environ.get("WHISPER_MODEL", "small")
PHONE = os.environ.get("PHONE_CHANNEL", "PJSIP/100")
REPLY_TTL_SECONDS = 2 * 3600
DEFAULT_DELAY = 5          # seconds, when no delay is dialled after a brain-3 recording
MAX_DELAY = 24 * 3600
MIN_MEMO_BYTES = 4000      # 8 kHz 16-bit mono is 16 kB/s, so this is ~0.25 s: anything shorter is an accidental dial

LANGUAGES = {"ar": "Arabic", "en": "English", "fr": "French", "es": "Spanish", "ru": "Russian"}


def log(msg):
    print(time.strftime("%H:%M:%S"), msg, flush=True)


def ask_claude(call_id, text):
    """Brain 2: hand the transcript to the host-side claude-brain service (it holds the Claude login)
    through a file pair in BRAIN_DIR, and wait for its answer."""
    if not text:
        return "I did not hear anything."
    os.makedirs(BRAIN_DIR, exist_ok=True)
    question, answer = f"{BRAIN_DIR}/{call_id}.q", f"{BRAIN_DIR}/{call_id}.a"
    with open(f"{question}.tmp", "w") as f:
        json.dump({"text": text}, f)
    os.rename(f"{question}.tmp", question)
    deadline = time.time() + BRAIN_WAIT_SECONDS
    while time.time() < deadline:
        if os.path.exists(answer):
            with open(answer) as f:
                reply = f.read().strip()
            os.remove(answer)
            return reply or "Claude gave an empty answer."
        time.sleep(0.5)
    if os.path.exists(question):
        os.remove(question)
    return "Claude is not responding. Is the bridge service running?"


def think(brain, text, lang, call_id):
    """brain is the leading digit dialled: 1 = local model (not built yet, echoes), 2 = Claude."""
    if brain == "2":
        return ask_claude(call_id, text)
    label = {"1": "Extension one, local model"}.get(brain, "Unknown extension")
    if not text:
        return f"{label}. I did not hear anything."
    if lang != "en":
        name = LANGUAGES.get(lang, lang)
        return f"{label}. I heard {name}, but spoken {name} replies are not set up yet."
    return f"{label}. You said: {text}"


def load_audio(path):
    """Decode to 16 kHz mono float32. faster-whisper's own file loader breaks on av 19, so do it here."""
    resampler = av.AudioResampler(format="flt", layout="mono", rate=16000)
    chunks = []
    with av.open(path) as container:
        for frame in container.decode(audio=0):
            chunks.extend(piece.to_ndarray().reshape(-1) for piece in resampler.resample(frame))
        chunks.extend(piece.to_ndarray().reshape(-1) for piece in resampler.resample(None))
    return np.concatenate(chunks) if chunks else np.zeros(0, dtype=np.float32)


def speak(text, out_sln16):
    """Piper writes 22.05 kHz WAV; resample to the 16 kHz signed-linear raw Asterisk plays as .sln16."""
    tmp_wav = out_sln16 + ".tmp.wav"
    with wave.open(tmp_wav, "wb") as wav:
        voice.synthesize_wav(text, wav)
    resampler = av.AudioResampler(format="s16", layout="mono", rate=16000)
    with av.open(tmp_wav) as container, open(out_sln16, "wb") as out:
        for frame in container.decode(audio=0):
            for piece in resampler.resample(frame):
                out.write(piece.to_ndarray().tobytes())
        for piece in resampler.resample(None):
            out.write(piece.to_ndarray().tobytes())
    os.remove(tmp_wav)


def queue_callback(call_id, fire_at=None):
    body = (
        f"Channel: {PHONE}\n"
        'CallerID: "Assistant" <100>\n'
        "WaitTime: 45\nMaxRetries: 3\nRetryTime: 60\n"
        "Context: replies\nExtension: s\nPriority: 1\n"
        f"Setvar: REPLY={REPLIES}/{call_id}\n"
    )
    staged = f"{STAGING}/{call_id}.call"
    with open(staged, "w") as f:
        f.write(body)
    if fire_at:
        os.utime(staged, (fire_at, fire_at))  # Asterisk treats a future mtime as "do not start before then"
    os.rename(staged, f"{OUTGOING}/{call_id}.call")  # atomic: Asterisk never sees a half-written file


def memo(call_id, wav_path, delay_text, hung_up_at):
    """Brain 3: no STT, no brain. Play the recording back to the phone `delay` seconds after the hang-up."""
    if os.path.getsize(wav_path) < MIN_MEMO_BYTES:
        log(f"{call_id}: recording too short, ignored")
        os.remove(wav_path)
        return
    delay = int(delay_text) if re.fullmatch(r"\d{1,5}", delay_text) else DEFAULT_DELAY
    delay = min(max(delay, 1), MAX_DELAY)
    fire_at = max(hung_up_at + delay, time.time())
    reply = f"{REPLIES}/{call_id}.wav"
    os.replace(wav_path, reply)
    os.utime(reply, (fire_at, fire_at))  # the 2 h sweep then counts from the ring time, not from now
    queue_callback(call_id, fire_at)
    log(f"{call_id}: memo, rings in {delay}s ({os.path.getsize(reply)} bytes)")


def process(done_path):
    call_id = os.path.basename(done_path)[: -len(".done")]
    brain = call_id.rsplit("-b", 1)[-1] if "-b" in call_id else "?"
    wav_path = f"{INBOX}/{call_id}.wav"
    hung_up_at = os.path.getmtime(done_path)
    with open(done_path) as f:
        marker_text = f.read().strip()
    os.remove(done_path)
    if not os.path.exists(wav_path):
        log(f"{call_id}: no recording, skipped")
        return
    if brain == "3":
        memo(call_id, wav_path, marker_text, hung_up_at)
        return
    try:
        started = time.time()
        segments, info = whisper.transcribe(load_audio(wav_path), vad_filter=True, beam_size=5)
        text = " ".join(s.text.strip() for s in segments).strip()
        log(f"{call_id}: brain={brain} lang={info.language} stt={time.time() - started:.1f}s text={text!r}")
        reply = think(brain, text, info.language, call_id)
        speak(reply, f"{REPLIES}/{call_id}.sln16")
        queue_callback(call_id)
        log(f"{call_id}: call file queued ({time.time() - started:.1f}s total)")
    except Exception:
        log(f"{call_id}: FAILED\n{traceback.format_exc()}")
        try:
            speak("Sorry, something went wrong while processing your message.", f"{REPLIES}/{call_id}.sln16")
            queue_callback(call_id)
        except Exception:
            log(f"{call_id}: could not even queue the error reply\n{traceback.format_exc()}")
    finally:
        os.remove(wav_path)  # voice recordings are not kept


def sweep_replies():
    cutoff = time.time() - REPLY_TTL_SECONDS
    for path in glob.glob(f"{REPLIES}/*.sln16") + glob.glob(f"{REPLIES}/*.wav"):
        if os.path.getmtime(path) < cutoff:
            os.remove(path)


if __name__ == "__main__":
    for d in (INBOX, REPLIES, OUTGOING, STAGING):
        os.makedirs(d, exist_ok=True)
    log(f"loading whisper '{WHISPER_MODEL}' and Piper voice")
    whisper = WhisperModel(WHISPER_MODEL, device="cpu", compute_type="int8", download_root="/models/whisper")
    voice = PiperVoice.load(VOICE)
    log("ready")
    last_sweep = 0.0
    while True:
        for done in sorted(glob.glob(f"{INBOX}/*.done")):
            process(done)
        if time.time() - last_sweep > 600:
            sweep_replies()
            last_sweep = time.time()
        time.sleep(1)

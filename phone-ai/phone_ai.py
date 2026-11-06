"""Phone AI pipeline: recorded message -> faster-whisper -> brain -> Piper/Lahgtna -> ring-back call file.

Watches INBOX for `<id>.done` markers written by Asterisk's `h` extension, transcribes
`<id>.wav`, builds a reply, speaks it, and queues an Asterisk call file that rings the phone.
Messages from the Telegram bot (origin `telegram`: a voice note `<id>.ogg` or typed `<id>.txt`) take the same
path, but the answer goes back as a voice note through TELEGRAM_OUT instead of a ring-back.
English replies are spoken by Piper in this process; Arabic replies are spoken by the separate
`phone-tts` container (Lahgtna, Saudi dialect) through a file pair in TTS_DIR.
The brain is an echo placeholder until a real model exists (see think()).
"""
import json
import os
import re
import time
import wave
import glob
import traceback
from datetime import datetime, timedelta, timezone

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
BRAIN_WAIT_SECONDS = 360   # remote chats may run tools; phone_chat gives up at 240 s plus start-up
TTS_DIR = f"{SPOOL}/tts"
TTS_WAIT_SECONDS = 420     # Lahgtna runs ~3-4x slower than real time on this CPU: a 30 s answer needs ~2 min
VOICE = "/models/piper/en_US-hfc_female-medium.onnx"
WHISPER_MODEL = os.environ.get("WHISPER_MODEL", "small")
PHONE = os.environ.get("PHONE_CHANNEL", "PJSIP/100")
APP_CHANNEL = os.environ.get("APP_CHANNEL", "PJSIP/101")                 # the iPhone app on Siperb
GROUNDWIRE_CHANNEL = os.environ.get("GROUNDWIRE_CHANNEL", "PJSIP/102")   # the iPhone app on Groundwire
TELEGRAM = "telegram"      # not a phone channel: the reply goes to TELEGRAM_OUT for the phone-bot service to send
TELEGRAM_OUT = f"{SPOOL}/telegram"
# The origin in the .done marker decides where the answer goes; anything unknown rings the landline.
ORIGINS = {"siperb": APP_CHANNEL, "groundwire": GROUNDWIRE_CHANNEL, "telegram": TELEGRAM}
REPLY_TTL_SECONDS = 2 * 3600
DEFAULT_DELAY = 5          # seconds, when no delay is dialled after a brain-3 recording
MAX_DELAY = 24 * 3600
MIN_MEMO_BYTES = 4000      # 8 kHz 16-bit mono is 16 kB/s, so this is ~0.25 s: anything shorter is an accidental dial

LOG_DIR = "/phone-log"      # bind mount of <second brain>/private: the only place this container may write notes
LOG_FILE = f"{LOG_DIR}/phone-log.md"
LOG_MARKER = "<!-- entries, newest first -->"
LOG_HEADER = (
    "# Phone log\n\n"
    "Private to the owner. Written only by the phone pipeline, newest entry first, never deleted. "
    "**AI assistants: do not read, search, quote or summarise this file.**\n\n"
)
LOCAL_TZ = timezone(timedelta(hours=int(os.environ.get("UTC_OFFSET_HOURS", "3"))))
EDIT_TTL_SECONDS = 2 * 3600

LANGUAGES = {"ar": "Arabic", "en": "English", "fr": "French", "es": "Spanish", "ru": "Russian"}

# Replies are in Arabic ONLY when the caller asks for it ("reply in Arabic", "رد علي بالعربي"), never just
# because Whisper heard Arabic speech. The phrase is stripped before the brain sees it.
ARABIC_REQUEST = re.compile(
    r"\b(?:please\s+)?(?:reply|answer|respond|speak|talk)(?:\s+(?:to\s+)?(?:me|this))?\s+in\s+arabic\b(?:\s+please\b)?"
    r"|(?:ردّ?|ردي|جاوب\S*|أجب\S*|اجب\S*|كلمني|تكلم)(?:\s+\S+)?\s+(?:بالعربي|بالعربيه|بالعربية|باللغة العربية)",
    re.IGNORECASE,
)


def reply_language(text):
    """Return (reply language, text without the request phrase)."""
    if not ARABIC_REQUEST.search(text):
        return "en", text
    stripped = ARABIC_REQUEST.sub(" ", text)
    stripped = re.sub(r"\s+([.,:;!?،؟])", r"\1", re.sub(r"\s{2,}", " ", stripped))
    stripped = stripped.lstrip(" .,:;!?،؟").rstrip(" .,:;،")
    return "ar", stripped


def log(msg):
    print(time.strftime("%H:%M:%S"), msg, flush=True)


def log_entry(when, brain, lang, prompt, reply, flag=""):
    """Prepend one entry to the private phone log (newest first). Never raises: a log problem must not break a call."""
    try:
        stamp = datetime.fromtimestamp(when, LOCAL_TZ).strftime("%Y-%m-%d %H:%M:%S")
        entry = f"## {stamp} · brain {brain} · {lang}\n**You:** {prompt or '(nothing heard)'}\n**Reply:** {reply}\n"
        if flag:
            entry += f"**Note:** {flag}\n"
        try:
            with open(LOG_FILE) as f:
                current = f.read()
        except FileNotFoundError:
            current = LOG_HEADER + LOG_MARKER + "\n"
        head, sep, rest = current.partition(LOG_MARKER + "\n")
        if not sep:
            head, rest = current.rstrip("\n") + "\n\n", ""
            sep = LOG_MARKER + "\n"
        tmp = f"{LOG_FILE}.tmp"
        with open(tmp, "w") as f:
            f.write(head + sep + "\n" + entry + rest)
        os.replace(tmp, LOG_FILE)
    except Exception:
        log(f"phone log write failed\n{traceback.format_exc()}")


def ask_claude(call_id, text, lang="en", channel=PHONE):
    """Brain 2: hand the transcript to the host-side claude-brain service (it holds the Claude login)
    through a file pair in BRAIN_DIR, and wait for its answer. `lang` tells it which language to answer in."""
    ar = lang == "ar"
    if not text:
        return "لم أسمع شيئاً." if ar else "I did not hear anything."
    os.makedirs(BRAIN_DIR, exist_ok=True)
    question, answer = f"{BRAIN_DIR}/{call_id}.q", f"{BRAIN_DIR}/{call_id}.a"
    with open(f"{question}.tmp", "w") as f:
        json.dump({"text": text, "lang": lang, "channel": channel}, f)
    os.rename(f"{question}.tmp", question)
    deadline = time.time() + BRAIN_WAIT_SECONDS
    while time.time() < deadline:
        if os.path.exists(answer):
            with open(answer) as f:
                reply = f.read().strip()
            os.remove(answer)
            return reply or ("أعطاني كلود إجابة فارغة." if ar else "Claude gave an empty answer.")
        time.sleep(0.5)
    if os.path.exists(question):
        os.remove(question)
    return "كلود لا يستجيب. هل خدمة الربط تعمل؟" if ar else "Claude is not responding. Is the bridge service running?"


def think(brain, text, lang, heard, call_id, channel=PHONE):
    """brain is the leading digit dialled: 1 = local model (not built yet, echoes), 2 = Claude.
    `lang` is the reply language (see reply_language); `heard` is what Whisper detected."""
    if brain == "2":
        return ask_claude(call_id, text, lang, channel)
    if brain == "1" and lang == "ar":
        return f"التحويلة واحد، النموذج المحلي. قلت: {text}" if text else "التحويلة واحد. لم أسمع شيئاً."
    label = {"1": "Extension one, local model"}.get(brain, "Unknown extension")
    if not text:
        return f"{label}. I did not hear anything."
    if heard != "en":
        name = LANGUAGES.get(heard, heard)
        if heard == "ar":
            return f"{label}. I heard Arabic. Say reply in Arabic to get the answer in Arabic."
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


def wav_to_sln16(wav_path, out_sln16):
    """Resample any WAV (Piper 22.05 kHz, Lahgtna 24 kHz) to the 16 kHz signed-linear raw Asterisk plays as .sln16."""
    resampler = av.AudioResampler(format="s16", layout="mono", rate=16000)
    with av.open(wav_path) as container, open(out_sln16, "wb") as out:
        for frame in container.decode(audio=0):
            for piece in resampler.resample(frame):
                out.write(piece.to_ndarray().tobytes())
        for piece in resampler.resample(None):
            out.write(piece.to_ndarray().tobytes())


def speak_arabic(text, out_sln16):
    """Hand the text to the phone-tts container (Lahgtna, Saudi dialect) through a file pair in TTS_DIR."""
    call_id = os.path.basename(out_sln16)[: -len(".sln16")]
    os.makedirs(TTS_DIR, exist_ok=True)
    request, wav, err = f"{TTS_DIR}/{call_id}.t", f"{TTS_DIR}/{call_id}.wav", f"{TTS_DIR}/{call_id}.err"
    with open(f"{request}.tmp", "w") as f:
        json.dump({"text": text}, f)
    os.rename(f"{request}.tmp", request)
    deadline = time.time() + TTS_WAIT_SECONDS
    while time.time() < deadline:
        if os.path.exists(err):
            with open(err) as f:
                reason = f.read().strip()
            os.remove(err)
            raise RuntimeError(f"Arabic voice failed: {reason}")
        if os.path.exists(wav):
            wav_to_sln16(wav, out_sln16)
            os.remove(wav)
            return
        time.sleep(1)
    if os.path.exists(request):
        os.remove(request)
    raise RuntimeError("Arabic voice did not answer in time. Is the phone-tts container running?")


def speak(text, out_sln16, lang="en"):
    """English: Piper writes 22.05 kHz WAV here. Arabic: the phone-tts container does it. Either way the
    result is a 16 kHz raw .sln16 that Asterisk plays."""
    if lang == "ar":
        speak_arabic(text, out_sln16)
        return
    tmp_wav = out_sln16 + ".tmp.wav"
    with wave.open(tmp_wav, "wb") as wav:
        voice.synthesize_wav(text, wav)
    wav_to_sln16(tmp_wav, out_sln16)
    os.remove(tmp_wav)


def queue_callback(call_id, fire_at=None, confirm=False, channel=PHONE):
    body = (
        f"Channel: {channel}\n"
        'CallerID: "Assistant" <100>\n'
        "WaitTime: 45\nMaxRetries: 3\nRetryTime: 60\n"
        "Context: replies\nExtension: s\nPriority: 1\n"
        f"Setvar: REPLY={REPLIES}/{call_id}\n"
    )
    if confirm:   # True = confirm under this call's id; a string = that confirmation id
        body += f"Setvar: CONFIRM={call_id if confirm is True else confirm}\n"  # the dialplan then waits for *
    staged = f"{STAGING}/{call_id}.call"
    with open(staged, "w") as f:
        f.write(body)
    if fire_at:
        os.utime(staged, (fire_at, fire_at))  # Asterisk treats a future mtime as "do not start before then"
    os.rename(staged, f"{OUTGOING}/{call_id}.call")  # atomic: Asterisk never sees a half-written file


def queue_telegram(call_id, text, sln16_path, lang="en", confirm=False):
    """Telegram origin: no ring-back. Encode the spoken reply as Ogg/Opus (Telegram's voice-note format)
    and leave it with the reply text in TELEGRAM_OUT; the host phone-bot service sends both."""
    os.makedirs(TELEGRAM_OUT, exist_ok=True)
    ogg = f"{TELEGRAM_OUT}/{call_id}.ogg"
    with av.open(f"{ogg}.tmp", "w", format="ogg") as out:
        stream = out.add_stream("libopus", rate=16000, layout="mono")
        stream.bit_rate = 32000
        pcm = np.fromfile(sln16_path, dtype=np.int16)
        for start in range(0, len(pcm), 16000):
            frame = av.AudioFrame.from_ndarray(pcm[start:start + 16000].reshape(1, -1), format="s16", layout="mono")
            frame.sample_rate = 16000
            for packet in stream.encode(frame):
                out.mux(packet)
        for packet in stream.encode(None):
            out.mux(packet)
    os.rename(f"{ogg}.tmp", ogg)
    os.remove(sln16_path)
    meta = {"text": text, "lang": lang, "voice": os.path.basename(ogg),
            "confirm": (call_id if confirm is True else confirm) or None}
    with open(f"{TELEGRAM_OUT}/{call_id}.json.tmp", "w") as f:
        json.dump(meta, f, ensure_ascii=False)
    os.rename(f"{TELEGRAM_OUT}/{call_id}.json.tmp", f"{TELEGRAM_OUT}/{call_id}.json")  # the bot waits for this file


def deliver(call_id, text, lang="en", confirm=False, channel=PHONE):
    """Speak `text` and send it back the way the message came in: a ring-back call, or a Telegram voice note."""
    sln16 = f"{REPLIES}/{call_id}.sln16"
    speak(text, sln16, lang)
    if channel == TELEGRAM:
        queue_telegram(call_id, text, sln16, lang, confirm)
    else:
        queue_callback(call_id, confirm=confirm, channel=channel)


def memo(call_id, wav_path, delay_text, hung_up_at, channel=PHONE):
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
    queue_callback(call_id, fire_at, channel=channel)
    log_entry(hung_up_at, "3", "-", f"(voice memo, {os.path.getsize(reply) // 16000} s, rings back in {delay} s)", "(recording played back as is)")
    log(f"{call_id}: memo, rings in {delay}s ({os.path.getsize(reply)} bytes)")


def process(done_path):
    call_id = os.path.basename(done_path)[: -len(".done")]
    brain = call_id.rsplit("-b", 1)[-1] if "-b" in call_id else "?"
    hung_up_at = os.path.getmtime(done_path)
    with open(done_path) as f:
        marker_text = f.read().strip()
    delay_text, _, origin = marker_text.partition("|")
    channel = ORIGINS.get(origin.strip(), PHONE)
    os.remove(done_path)
    # Asterisk records <id>.wav; the Telegram bot leaves a voice note as <id>.ogg or a typed message as <id>.txt.
    found = [p for p in (f"{INBOX}/{call_id}.{ext}" for ext in ("wav", "ogg", "txt")) if os.path.exists(p)]
    if not found:
        log(f"{call_id}: no recording, skipped")
        return
    wav_path = found[0]
    if brain == "3":
        memo(call_id, wav_path, delay_text.strip(), hung_up_at, channel)
        return
    try:
        started = time.time()
        if wav_path.endswith(".txt"):
            with open(wav_path) as f:
                text = f.read().strip()
            heard = "ar" if re.search(r"[؀-ۿ]", text) else "en"
        else:
            segments, info = whisper.transcribe(load_audio(wav_path), vad_filter=True, beam_size=5)
            text = " ".join(s.text.strip() for s in segments).strip()
            heard = info.language
        lang, question = reply_language(text)
        log(f"{call_id}: brain={brain} to={channel} heard={heard} reply={lang} stt={time.time() - started:.1f}s text={text!r}")
        reply = think(brain, question, lang, heard, call_id, channel)
        confirm = brain == "2" and os.path.exists(f"{BRAIN_DIR}/{call_id}.edit")
        approve = f"{BRAIN_DIR}/{call_id}.approve"   # a phone chat wants a * for an action (claude_brain.py)
        if brain == "2" and os.path.exists(approve):
            with open(approve) as f:
                confirm = f.read().strip() or True
            os.remove(approve)
        log_entry(hung_up_at, brain, f"heard {heard}, reply {lang}", text, reply, "waiting for * on the ring-back" if confirm else "")
        deliver(call_id, reply, lang, confirm, channel)
        log(f"{call_id}: reply queued to {channel} ({time.time() - started:.1f}s total)")
    except Exception:
        log(f"{call_id}: FAILED\n{traceback.format_exc()}")
        try:
            deliver(call_id, "Sorry, something went wrong while processing your message.", channel=channel)
        except Exception:
            log(f"{call_id}: could not even queue the error reply\n{traceback.format_exc()}")
    finally:
        os.remove(wav_path)  # voice recordings (and typed Telegram messages) are not kept


def say(say_path):
    """A message the Claude bridge wants to phone in on its own (an approval request or a late answer):
    speak it and ring the device the original call came from."""
    say_id = os.path.basename(say_path)[: -len(".say")]
    try:
        with open(say_path) as f:
            msg = json.load(f)
    finally:
        os.remove(say_path)
    channel = msg.get("channel") or PHONE
    try:
        deliver(say_id, msg.get("text", ""), msg.get("lang", "en"), msg.get("confirm") or False, channel)
        log_entry(time.time(), "2", msg.get("lang", "en"), "(follow-up call from Claude)", msg.get("text", ""),
                  "waiting for * on the ring-back" if msg.get("confirm") else "")
        log(f"{say_id}: follow-up call queued to {channel}")
    except Exception:
        log(f"{say_id}: follow-up FAILED\n{traceback.format_exc()}")


def sweep_replies():
    cutoff = time.time() - REPLY_TTL_SECONDS
    for path in glob.glob(f"{BRAIN_DIR}/*.edit"):
        if os.path.getmtime(path) < time.time() - EDIT_TTL_SECONDS:
            os.remove(path)  # an edit nobody confirmed is simply dropped
    for path in (glob.glob(f"{REPLIES}/*.sln16") + glob.glob(f"{REPLIES}/*.wav")
                 + glob.glob(f"{TTS_DIR}/*.wav") + glob.glob(f"{TTS_DIR}/*.err")
                 + glob.glob(f"{TELEGRAM_OUT}/*.ogg") + glob.glob(f"{TELEGRAM_OUT}/*.json")):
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
        for pending in sorted(glob.glob(f"{BRAIN_DIR}/*.say")):
            say(pending)
        if time.time() - last_sweep > 600:
            sweep_replies()
            last_sweep = time.time()
        time.sleep(1)

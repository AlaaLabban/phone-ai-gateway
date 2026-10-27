"""Phone TTS service: Arabic text -> speech in the Lahgtna voice (Saudi dialect, voice 'f01').

Watches TTS_DIR for `<id>.t` (JSON: {"text": ...}) written by the phone-ai container and answers with
`<id>.wav` (24 kHz mono 16-bit), or `<id>.err` with a short reason. The container has no network and
loads the model from the local Hugging Face cache only (HF_HUB_OFFLINE=1), so nothing is fetched at run time.

Voice f01 was picked by the owner from a menu of 13 candidates: the settings and the fixed seed below reproduce it exactly.
"""
import glob
import json
import os
import time
import traceback

import soundfile as sf
import torch
from omnivoice import OmniVoice

TTS_DIR = os.environ.get("TTS_DIR", "/var/spool/asterisk/tts")
MODEL = "oddadmix/lahgtna-omnivoice-v2"
INSTRUCT = "female, young adult, moderate pitch"
LANGUAGE = "saudi lahgtna"
NUM_STEP = 16
SEED = 0
MAX_CHARS = 700
SAMPLE_RATE = 24000


def log(msg):
    print(time.strftime("%H:%M:%S"), msg, flush=True)


def synthesize(model, text):
    torch.manual_seed(SEED)  # same seed every utterance keeps the voice identical from call to call
    return model.generate(text=text[:MAX_CHARS], instruct=INSTRUCT, language=LANGUAGE, num_step=NUM_STEP)[0]


def handle(model, request_path):
    call_id = os.path.basename(request_path)[: -len(".t")]
    out_wav, out_err = f"{TTS_DIR}/{call_id}.wav", f"{TTS_DIR}/{call_id}.err"
    started = time.time()
    try:
        with open(request_path) as f:
            text = json.load(f).get("text", "").strip()
        os.remove(request_path)
        if not text:
            raise ValueError("empty text")
        audio = synthesize(model, text)
        sf.write(f"{out_wav}.tmp", audio, SAMPLE_RATE, subtype="PCM_16", format="WAV")
        os.rename(f"{out_wav}.tmp", out_wav)  # atomic: the reader never sees a half-written file
        seconds = len(audio) / SAMPLE_RATE
        log(f"{call_id}: {len(text)} chars -> {seconds:.1f}s audio in {time.time() - started:.1f}s")
    except Exception as exc:
        log(f"{call_id}: FAILED\n{traceback.format_exc()}")
        if os.path.exists(request_path):
            os.remove(request_path)
        with open(f"{out_err}.tmp", "w") as f:
            f.write(str(exc)[:200])
        os.rename(f"{out_err}.tmp", out_err)


def main():
    os.makedirs(TTS_DIR, exist_ok=True)
    torch.set_num_threads(int(os.environ.get("OMP_NUM_THREADS", "8")))
    log(f"loading {MODEL}")
    model = OmniVoice.from_pretrained(MODEL, device_map="cpu", dtype=torch.float32)
    log("ready")
    while True:
        for request in sorted(glob.glob(f"{TTS_DIR}/*.t")):
            handle(model, request)
        time.sleep(0.5)


if __name__ == "__main__":
    main()

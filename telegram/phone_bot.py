"""Telegram front door to the phone assistant: voice notes instead of phone calls.

A live call loses whatever the network drops; a voice note is recorded on the iPhone and uploaded whole, so the
server hears exactly what was said. A voice note (or a typed message) from the owner's chat is dropped into the phone
pipeline's inbox as `<id>.ogg` / `<id>.txt` plus a `<id>.done` marker with origin `telegram`. phone-ai then runs
it exactly like a brain-2 call (Whisper -> Claude -> voice) and, instead of ringing back, leaves `<id>.json` + `<id>.ogg`
in spool/telegram. This service sends that back as a voice note with the text as its caption. When Claude
wants to run something, the message carries Allow / Refuse buttons, which write `<confirm>.ok` / `.no` into
spool/confirm, the same files a * on a ring-back writes.

Only CHAT_ID is served; every other chat is ignored and logged. Stdlib only.
"""
import http.client
import json
import os
import re
import socket
import ssl
import threading
import time
import traceback
import uuid
from datetime import datetime, timedelta, timezone

# Some home connections reset Telegram's IPv6 connections; FORCE_IPV4=1 makes every lookup IPv4-only.
if os.environ.get("FORCE_IPV4", "0") == "1":
    _getaddrinfo = socket.getaddrinfo
    socket.getaddrinfo = lambda host, port, family=0, *a, **k: _getaddrinfo(host, port, socket.AF_INET, *a, **k)

TOKEN = os.environ["TELEGRAM_TOKEN"]
CHAT_ID = os.environ.get("CHAT_ID", "").strip()
SPOOL = os.environ["SPOOL_DIR"]
INBOX = f"{SPOOL}/inbox"
OUTBOX = f"{SPOOL}/telegram"
CONFIRM_DIR = f"{SPOOL}/confirm"
MAX_DOWNLOAD = 20 * 1024 * 1024    # the Bot API refuses getFile above 20 MB anyway
CAPTION_LIMIT = 1024
SEND_ATTEMPTS = 5
LOCAL_TZ = timezone(timedelta(hours=int(os.environ.get("UTC_OFFSET_HOURS", "3"))))
SAFE_ID = re.compile(r"^[A-Za-z0-9_-]{1,80}$")

_local = threading.local()


def log(msg):
    print(f"{datetime.now(LOCAL_TZ):%H:%M:%S} {msg}", flush=True)


def _conn():
    conn = getattr(_local, "conn", None)
    if conn is None:
        conn = _local.conn = http.client.HTTPSConnection("api.telegram.org", timeout=60, context=ssl.create_default_context())
    return conn


def _request(method, path, body=None, headers=None):
    """One HTTPS request on this thread's kept-alive connection; a reset connection is reopened and retried."""
    for attempt in range(3):
        conn = _conn()
        try:
            conn.request(method, path, body=body, headers=headers or {})
            resp = conn.getresponse()
            return resp.status, resp.read()
        except (OSError, http.client.HTTPException):
            conn.close()
            _local.conn = None
            if attempt == 2:
                raise
            time.sleep(1 + attempt)


def tg(method, **params):
    status, data = _request("POST", f"/bot{TOKEN}/{method}", json.dumps(params).encode(),
                            {"Content-Type": "application/json"})
    reply = json.loads(data)
    if not reply.get("ok"):
        raise RuntimeError(f"{method}: {reply.get('description', status)}")
    return reply["result"]


def tg_upload(method, field, filename, payload, **params):
    """multipart/form-data upload (sendVoice); other params are sent as form fields, objects as JSON."""
    boundary = uuid.uuid4().hex
    parts = []
    for key, value in params.items():
        if value is None:
            continue
        value = json.dumps(value) if isinstance(value, (dict, list)) else str(value)
        parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="{key}"\r\n\r\n{value}\r\n'.encode())
    parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="{field}"; filename="{filename}"\r\n'
                 f"Content-Type: audio/ogg\r\n\r\n".encode() + payload + b"\r\n")
    parts.append(f"--{boundary}--\r\n".encode())
    status, data = _request("POST", f"/bot{TOKEN}/{method}", b"".join(parts),
                            {"Content-Type": f"multipart/form-data; boundary={boundary}"})
    reply = json.loads(data)
    if not reply.get("ok"):
        raise RuntimeError(f"{method}: {reply.get('description', status)}")
    return reply["result"]


def download(file_id):
    info = tg("getFile", file_id=file_id)
    if info.get("file_size", 0) > MAX_DOWNLOAD:
        raise RuntimeError("file too large")
    status, data = _request("GET", f"/file/bot{TOKEN}/{info['file_path']}")
    if status != 200:
        raise RuntimeError(f"download failed: HTTP {status}")
    return data


def say(text, reply_to=None):
    params = {"chat_id": CHAT_ID, "text": text}
    if reply_to:
        params["reply_parameters"] = {"message_id": reply_to, "allow_sending_without_reply": True}
    return tg("sendMessage", **params)


def react(message_id, emoji):
    try:
        tg("setMessageReaction", chat_id=CHAT_ID, message_id=message_id, reaction=[{"type": "emoji", "emoji": emoji}])
    except Exception as e:   # a reaction is only a courtesy
        log(f"reaction failed: {e}")


def hand_to_pipeline(message_id, ext, payload):
    """Leave the message where phone-ai looks for recordings, then the marker that makes it act."""
    call_id = f"{datetime.now(LOCAL_TZ):%Y%m%d-%H%M%S}-t{message_id}-b2"
    path = f"{INBOX}/{call_id}.{ext}"
    with open(f"{path}.tmp", "wb") as f:
        f.write(payload)
    os.rename(f"{path}.tmp", path)
    with open(f"{INBOX}/{call_id}.tmp", "w") as f:
        f.write("|telegram")
    os.rename(f"{INBOX}/{call_id}.tmp", f"{INBOX}/{call_id}.done")
    return call_id


def on_message(msg):
    chat = str(msg.get("chat", {}).get("id", ""))
    if not CHAT_ID:
        log(f"CHAT_ID is not set; message from chat {chat} ignored (put this id in bot.env if it is yours)")
        return
    if chat != CHAT_ID:
        log(f"ignored a message from chat {chat}")
        return
    mid = msg["message_id"]
    text = (msg.get("text") or "").strip()
    if text.startswith("/"):
        if text.split()[0] in ("/start", "/help"):
            say("Send a voice note (or type) and I'll pass it to Claude, the same as dialling 2 on the phone. "
                "The answer comes back here as a voice note with the text. Say \"reply in Arabic\" for an Arabic answer.")
        return
    voice = msg.get("voice") or msg.get("audio")
    try:
        if voice:
            call_id = hand_to_pipeline(mid, "ogg", download(voice["file_id"]))
        elif text:
            call_id = hand_to_pipeline(mid, "txt", text.encode())
        else:
            say("I can only take voice notes or text.", mid)
            return
        log(f"{call_id}: queued ({'voice ' + str(voice.get('duration', '?')) + 's' if voice else 'text'})")
        react(mid, "👀")
    except Exception as e:
        log(f"message {mid} FAILED\n{traceback.format_exc()}")
        say(f"Sorry, I couldn't take that message ({e}).", mid)


def on_callback(cq):
    """Allow / Refuse on an answer that is waiting for approval."""
    if str(cq.get("message", {}).get("chat", {}).get("id", "")) != CHAT_ID or str(cq["from"]["id"]) != CHAT_ID:
        log("ignored a button press from another chat")
        return
    action, _, confirm = (cq.get("data") or "").partition(":")
    if action not in ("ok", "no") or not SAFE_ID.match(confirm):
        tg("answerCallbackQuery", callback_query_id=cq["id"])
        return
    # A refusal only needs a file for phone-chat approvals (<id>-okN); an unconfirmed note simply expires.
    if action == "ok" or re.search(r"-ok\d+$", confirm):
        open(f"{CONFIRM_DIR}/{confirm}.{action}", "w").close()
    label = "✅ Allowed" if action == "ok" else "❌ Refused"
    tg("answerCallbackQuery", callback_query_id=cq["id"], text=label)
    msg = cq["message"]
    try:
        tg("editMessageReplyMarkup", chat_id=CHAT_ID, message_id=msg["message_id"],
           reply_markup={"inline_keyboard": [[{"text": label, "callback_data": "done:"}]]})
    except Exception as e:
        log(f"could not update the buttons: {e}")
    log(f"{confirm}: {label} from Telegram")


def send_reply(meta_path, failures):
    """One finished answer from phone-ai: send it as a voice note with the text as caption."""
    call_id = os.path.basename(meta_path)[: -len(".json")]
    with open(meta_path) as f:
        meta = json.load(f)
    voice_path = f"{OUTBOX}/{meta.get('voice', call_id + '.ogg')}"
    text = (meta.get("text") or "").strip()
    found = re.search(r"-t(\d+)-", call_id)
    reply_to = {"message_id": int(found.group(1)), "allow_sending_without_reply": True} if found else None
    buttons = None
    if meta.get("confirm") and SAFE_ID.match(meta["confirm"]):
        buttons = {"inline_keyboard": [[{"text": "✅ Allow", "callback_data": f"ok:{meta['confirm']}"},
                                        {"text": "❌ Refuse", "callback_data": f"no:{meta['confirm']}"}]]}
    try:
        long_text = len(text) > CAPTION_LIMIT
        with open(voice_path, "rb") as f:
            tg_upload("sendVoice", "voice", "reply.ogg", f.read(), chat_id=CHAT_ID,
                      caption=None if long_text else text, reply_parameters=reply_to,
                      reply_markup=None if long_text else buttons)
        if long_text:
            tg("sendMessage", chat_id=CHAT_ID, text=text, **({"reply_markup": buttons} if buttons else {}))
    except Exception:
        failures[call_id] = failures.get(call_id, 0) + 1
        log(f"{call_id}: send failed ({failures[call_id]}/{SEND_ATTEMPTS})\n{traceback.format_exc()}")
        if failures[call_id] < SEND_ATTEMPTS:
            return
    for path in (meta_path, voice_path):
        if os.path.exists(path):
            os.remove(path)
    failures.pop(call_id, None)
    log(f"{call_id}: answer sent")


def outbox_loop():
    failures = {}
    while True:
        try:
            for name in sorted(os.listdir(OUTBOX)):
                if name.endswith(".json"):
                    send_reply(f"{OUTBOX}/{name}", failures)
        except Exception:
            log(f"outbox loop error\n{traceback.format_exc()}")
        time.sleep(1)


def main():
    for d in (INBOX, OUTBOX, CONFIRM_DIR):
        os.makedirs(d, exist_ok=True)
    me = tg("getMe")
    log(f"running as @{me['username']}, serving chat {CHAT_ID or '(none yet)'}")
    threading.Thread(target=outbox_loop, daemon=True).start()
    offset = None
    while True:
        try:
            params = {"timeout": 25, "allowed_updates": ["message", "callback_query"]}
            if offset is not None:
                params["offset"] = offset
            for update in tg("getUpdates", **params):
                offset = update["update_id"] + 1
                if "message" in update:
                    on_message(update["message"])
                elif "callback_query" in update:
                    on_callback(update["callback_query"])
        except Exception:
            log(f"poll error\n{traceback.format_exc()}")
            time.sleep(5)


if __name__ == "__main__":
    main()

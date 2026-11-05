"""Phone calls as real Claude Code chats that show up in the Claude app (brain digit 2, CHAT_MODE=remote).

Each chat is an ordinary interactive `claude` session started with Remote Control, running in its own tmux
window under the owner's normal login and settings (~/.claude: memory, hooks, auto mode, full tools), so a phone
question is handled exactly as if it were typed in the app, and the conversation can be opened and continued
from the Claude app on the Mac or iPhone. The bridge types the question into the session and waits for the
session's Stop hook, which drops `<session id>.json` (with the final reply) into STOPS_DIR.

Chat rule: a call continues the current chat when the last activity in it was less than an
hour ago AND the new question is on the same topic; otherwise a new chat is started.

While a phone turn is running, hooks/approve_hook.py holds every command, file edit and MCP tool until the owner
presses * on a confirmation call; claude_brain.py places those calls through the phone pipeline.
"""
import glob
import json
import os
import re
import subprocess
import time
import uuid
from datetime import datetime, timedelta, timezone

HOME = os.path.expanduser("~")
RC_DIR = os.environ.get("PHONE_RC_DIR", f"{HOME}/.claude-phone-rc")
STOPS_DIR = f"{RC_DIR}/stops"
ACTIVE_DIR = f"{RC_DIR}/active"            # active/<sid>: this turn came from the phone
APPROVALS_DIR = f"{RC_DIR}/approvals"      # the approval hook's requests and answers
STATE_FILE = f"{RC_DIR}/chats.json"
SETTINGS_FILE = f"{RC_DIR}/settings.json"      # adds the Stop hook on top of the normal user settings
TMUX_SOCKET = f"{RC_DIR}/tmux.sock"           # explicit socket: survives the service's PrivateTmp and restarts
WORKDIR = os.environ.get("PHONE_CHATS_DIR", f"{HOME}/phone-chats")   # own folder: Claude Code never remembers "trust" for the home folder itself
TRANSCRIPTS = f"{HOME}/.claude/projects/{re.sub(r'[^A-Za-z0-9]', '-', WORKDIR)}"   # where Claude Code keeps this folder's sessions
CHAT_IDLE_SECONDS = 3600
MAX_LIVE_CHATS = 6          # ~400 MB each; a closed chat drops out of the app (its transcript stays in TRANSCRIPTS)
START_WAIT_SECONDS = 60
LOCAL_TZ = timezone(timedelta(hours=int(os.environ.get("UTC_OFFSET_HOURS", "3"))))
# Optional: if your own Claude Code instructions make every reply open with a fixed marker, set it here and
# anything Claude wrote before the last marker (an aside about tools, say) is dropped from the spoken reply.
REPLY_START_MARKER = os.environ.get("REPLY_START_MARKER", "")

PHONE_RULES = (
    "Messages that start with the telephone emoji arrive by voice from the owner's landline or iPhone softphone: "
    "speech-to-text wrote them, so expect transcription mistakes and interpret them charitably, and your final "
    "reply is read aloud by a text-to-speech voice down a phone line. For those messages, work exactly as you "
    "normally would, using any tools you need, but make your FINAL message plain spoken text: no markdown, lists, "
    "tables, emoji, code or URLs, and short (about 60 words, never more than 150). That final message must be ONLY "
    "the spoken answer: no remarks about the tools you used or what you checked. When the message is marked "
    "'reply in Arabic', write that final message in simple natural spoken Arabic with a light Saudi flavour, "
    "numbers and times as Arabic words, no Latin letters, about 40 words and never more than 90; otherwise reply "
    "in English. If a task will take long, finish it anyway and then summarise the outcome in that spoken form. "
    "Messages without the telephone emoji are typed in the app: answer those normally."
)

TOPIC_PROMPT = (
    "You decide whether a new voice question continues an existing conversation. Reply with exactly one word: "
    "SAME if the new question is on the same topic or is a follow-up (including short follow-ups like 'and "
    "tomorrow?' or 'why?'), NEW if it is a different topic. Nothing else."
)


def log(msg):
    print(msg, flush=True)


def _env():
    """The owner's normal Claude Code setup: default config dir, never an API key (that would bill the API)."""
    env = {k: v for k, v in os.environ.items() if not k.startswith("ANTHROPIC_") and k != "CLAUDE_CONFIG_DIR"}
    env["HOME"] = HOME
    return env


def _tmux(*args, check=True):
    return subprocess.run(["tmux", "-S", TMUX_SOCKET, *args], env=_env(), capture_output=True, text=True, check=check)


def _alive(chat):
    return _tmux("has-session", "-t", chat["tmux"], check=False).returncode == 0


def _load():
    try:
        with open(STATE_FILE) as f:
            return json.load(f)
    except (OSError, ValueError):
        return {"chats": []}


def _save(state):
    tmp = f"{STATE_FILE}.tmp"
    with open(tmp, "w") as f:
        json.dump(state, f, ensure_ascii=False, indent=1)
    os.replace(tmp, STATE_FILE)


def _last_activity(chat):
    """Latest of: our own last call, the transcript (covers turns typed in the app), the last Stop."""
    times = [chat.get("last_used", 0)]
    for path in (f"{TRANSCRIPTS}/{chat['sid']}.jsonl", f"{STOPS_DIR}/{chat['sid']}.json"):
        try:
            times.append(os.path.getmtime(path))
        except OSError:
            pass
    return max(times)


def same_topic(chat, question, classify):
    """Ask a small model whether `question` follows on from the chat's recent calls. Fails towards NEW."""
    recent = chat.get("recent", [])[-3:]
    if not recent:
        return False
    history = "\n".join(f"Q: {r['q']}\nA: {r['a']}" for r in recent)
    verdict = classify(TOPIC_PROMPT, f"Conversation so far:\n{history}\n\nNew question: {question}")
    log(f"topic check for chat {chat['sid'][:8]}: {verdict!r}")
    return verdict.strip().upper().startswith("SAME")


def _start_chat(model):
    sid = str(uuid.uuid4())
    name = f"📞 Phone · {datetime.now(LOCAL_TZ):%b %-d %H:%M}"
    tmux_name = f"phone-{sid[:8]}"
    cmd = ["claude", "--session-id", sid, "--remote-control", name, "--permission-mode", "auto",
           "--settings", SETTINGS_FILE, "--append-system-prompt", PHONE_RULES]
    if model:
        cmd += ["--model", model]
    _tmux("new-session", "-d", "-s", tmux_name, "-x", "200", "-y", "50", "-c", WORKDIR, "--",
          *cmd)
    deadline = time.time() + START_WAIT_SECONDS
    while time.time() < deadline:   # ready once Remote Control reports active and the prompt box is drawn
        screen = _tmux("capture-pane", "-p", "-t", tmux_name, check=False).stdout
        if "remote-control is active" in screen and "❯" in screen:
            break
        if "trust this folder" in screen:
            raise RuntimeError("the session is asking to trust the folder; answer it once by hand")
        time.sleep(1)
    else:
        _tmux("kill-session", "-t", tmux_name, check=False)
        raise RuntimeError("the chat session did not start in time")
    log(f"new chat {sid} ({name})")
    return {"sid": sid, "tmux": tmux_name, "name": name, "created": time.time(), "last_used": time.time(), "recent": []}


def _close_old(state, keep_sid):
    live = [c for c in state["chats"] if c.get("live")]
    live.sort(key=_last_activity, reverse=True)
    for chat in live[MAX_LIVE_CHATS:]:
        if chat["sid"] != keep_sid:
            _tmux("kill-session", "-t", chat["tmux"], check=False)
            chat["live"] = False
            log(f"closed old chat {chat['sid'][:8]}")


def pick_chat(question, model, classify):
    """Return the chat this question belongs to, starting a new one per the hour + topic rule."""
    state = _load()
    current = state["chats"][-1] if state["chats"] else None
    if current and current.get("live") and _alive(current):
        idle = time.time() - _last_activity(current)
        if idle < CHAT_IDLE_SECONDS and same_topic(current, question, classify):
            return state, current
        log(f"chat {current['sid'][:8]}: {'idle %d min' % (idle // 60) if idle >= CHAT_IDLE_SECONDS else 'new topic'}, starting another")
    chat = _start_chat(model)
    chat["live"] = True
    state["chats"].append(chat)
    state["chats"] = state["chats"][-50:]
    _close_old(state, chat["sid"])
    _save(state)
    return state, chat


def send(question, lang, model, classify):
    """Type the question into the right chat and mark the turn as a phone turn (the approval hook gates
    commands, edits and MCP tools only while that marker exists). Returns the chat."""
    os.makedirs(STOPS_DIR, mode=0o700, exist_ok=True)
    os.makedirs(ACTIVE_DIR, mode=0o700, exist_ok=True)
    state, chat = pick_chat(question, model, classify)
    stop_file = f"{STOPS_DIR}/{chat['sid']}.json"
    if os.path.exists(stop_file):
        os.remove(stop_file)
    with open(f"{ACTIVE_DIR}/{chat['sid']}", "w") as f:
        f.write(lang)
    marker = "📞 (reply in Arabic) " if lang == "ar" else "📞 "
    line = marker + re.sub(r"\s+", " ", question).strip()   # one line: a newline would submit early
    _tmux("send-keys", "-t", chat["tmux"], "-l", line)
    time.sleep(0.3)
    _tmux("send-keys", "-t", chat["tmux"], "Enter")
    chat["last_used"] = time.time()
    _save(state)
    return chat


def poll(chat):
    """One look at the turn: ("reply", text) when it ended, ("approval", base path, request) when the hook is
    waiting for a *, else None."""
    for req in sorted(glob.glob(f"{APPROVALS_DIR}/{chat['sid']}.*.req")):
        try:
            with open(req) as f:
                return "approval", req[: -len(".req")], json.load(f)
        except (OSError, ValueError):
            continue
    stop_file = f"{STOPS_DIR}/{chat['sid']}.json"
    if os.path.exists(stop_file):
        try:
            with open(stop_file) as f:
                reply = (json.load(f).get("last_assistant_message") or "").strip()
        except (OSError, ValueError):
            return None
        if REPLY_START_MARKER and REPLY_START_MARKER in reply:   # drop any aside before the real answer
            reply = reply[reply.rindex(REPLY_START_MARKER):]
        return "reply", reply
    return None


def decide(base, approved):
    """Answer the hook waiting on approvals/<base>.req."""
    if os.path.exists(f"{base}.req"):
        os.remove(f"{base}.req")
    open(f"{base}.{'yes' if approved else 'no'}", "w").close()


def finish(chat, question, reply):
    """The phone turn is over: drop the marker and remember the exchange for the topic check."""
    try:
        os.remove(f"{ACTIVE_DIR}/{chat['sid']}")
    except OSError:
        pass
    if not reply:
        return
    state = _load()
    for saved in state["chats"]:
        if saved["sid"] == chat["sid"]:
            saved["recent"] = (saved.get("recent", []) + [{"q": question[:300], "a": reply[:300]}])[-5:]
            saved["last_used"] = time.time()
    _save(state)

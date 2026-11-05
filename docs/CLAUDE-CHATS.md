# Digit 2 as real Claude Code chats

By default digit 2 is a one-shot `claude -p` call with read-only tools (see [NOTES-ACCESS.md](NOTES-ACCESS.md)). The bridge has a second mode, `CHAT_MODE=remote`, in which each phone question goes into a **real interactive Claude Code session started with Remote Control**. The conversation then also shows up in the Claude app on the Mac or iPhone, where it can be read and continued by typing.

## How it works

- `claude-brain/phone_chat.py` starts each chat as `claude --session-id <uuid> --remote-control "📞 Phone · <date>" --permission-mode auto` inside its own tmux session (on a private socket), in a dedicated working folder, under the service user's **normal** Claude Code login and settings. It appends a system prompt that says: messages starting with 📞 are transcribed speech, so make the final reply short plain spoken text; messages without it were typed in the app and get normal answers.
- The bridge types the question in with `tmux send-keys`, prefixed with `📞` (or `📞 (reply in Arabic)`).
- A **Stop hook** (`hooks/stop-hook.sh`) drops the session's stop event into `stops/<session id>.json`; its `last_assistant_message` is the reply that gets spoken.
- **Which chat?** A call continues the current chat when the last activity in it was less than an hour ago **and** a small model (`claude -p --model haiku`, no tools) judges the question to be on the same topic, given the last three questions and answers. Otherwise a new chat starts. The check fails towards a new chat.
- Up to six chats stay live (roughly 400 MB each); older ones are closed. A closed chat disappears from the app, but its transcript stays on disk.

## `*` to approve every action

While a phone turn is running, every command, file edit or write, and MCP tool call waits for a `*` on the phone.

1. A PreToolUse hook (`hooks/approve_hook.py`, matcher `Bash|Edit|Write|MultiEdit|NotebookEdit|mcp__.*`) acts only while the bridge's `active/<session id>` marker exists, so turns typed in the app are not gated. Reads and web searches never ring.
2. The hook leaves a request file and waits. The bridge rings: *"Claude wants to run a command: <description>. Press star to allow it, or hang up to refuse."* (an Arabic version for Arabic turns), using the same `CONFIRM` dialplan as saving a note.
3. `*` lets the action continue through Claude Code's normal permission checks. No `*` before the call ends (or after 330 s) denies it, and Claude is told not to retry and to say what it would have done.
4. The first message of a turn goes out as the call's normal ring-back. Later ones (the next approval, or the final answer after an approval) are separate calls: the bridge writes `<id>-sN.say` files that `phone_ai.py` speaks and rings to the device the question came from.

## Install

Needs `tmux` and `jq` on the host, and the service user logged in to Claude Code normally (`claude auth login`).

```bash
mkdir -p ~/.claude-phone-rc ~/phone-chats
cp claude-brain/hooks/approve_hook.py claude-brain/hooks/stop-hook.sh ~/.claude-phone-rc/
cp claude-brain/hooks/settings.json.example ~/.claude-phone-rc/settings.json
sudo mkdir -p /etc/systemd/system/phone-claude.service.d
sudo cp claude-brain/remote-chat.conf /etc/systemd/system/phone-claude.service.d/
sudo systemctl daemon-reload && sudo systemctl restart phone-claude
```

Then open `claude` once in `~/phone-chats` by hand and accept the folder-trust prompt. Claude Code does not remember trust for the home folder itself, which is why the chats get their own folder; if a new chat ever hangs, look for a trust prompt with `tmux -S ~/.claude-phone-rc/tmux.sock attach`.

Optional settings in `brain.env`: `CHAT_MODEL` (the chat's model), `CHAT_TIMEOUT` (seconds to wait for a reply, default 240; on timeout the phone says the chat is still working and can be found in the app), `REPLY_START_MARKER`.

## Things worth knowing

- `KillMode=process` in the drop-in keeps chats alive when the bridge restarts. `NoNewPrivileges` still applies, so `sudo` from a phone chat fails.
- The daily cap still counts every phone question.
- The `EDIT:` note flow is not used in this mode: Claude edits notes itself, after a `*`.
- To drop only the `*` gate, remove the `PreToolUse` block from `~/.claude-phone-rc/settings.json`; new chats pick it up.
- **Rollback** to one-shot mode: delete the drop-in, `systemctl daemon-reload`, restart `phone-claude`. Close every chat with `tmux -S ~/.claude-phone-rc/tmux.sock kill-server`.

> Status: self-tested through the live service (a follow-up stayed in one chat, a new topic opened another, an Arabic question was answered in Arabic, about 9 to 12 s end to end; an approval with a simulated `*` let a write through, and without one a delete was refused). Not yet heard on a real handset.

# Letting the AI read your notes

Extension 2 can answer from a folder of your own notes (a "second brain": markdown files with an index) instead of only from general knowledge. Ask "when is the car insurance due?" and it looks the answer up.

## Setup

1. Put the folder path in `brain.env` as `SECOND_BRAIN_DIR` (see `claude-brain/brain.env.example`).
2. Make sure the folder has a `MEMORY.md` index. The model reads it first and then only the files it needs, so a call takes roughly 5 to 15 s.
3. Restart the bridge: `systemctl restart phone-claude`.

## What the model is given

`claude -p` runs on the host with the notes folder as its working directory and these options:

- `--tools "Read,Glob,Grep"`: read-only tools, so it can look things up but cannot change anything;
- `--strict-mcp-config`, `--disable-slash-commands`, `--no-session-persistence`: no MCP servers, no skills, no stored session;
- its own config directory (`CLAUDE_CONFIG_DIR`), so settings and hooks from other setups do not leak in;
- a system prompt that names `MEMORY.md` as the index, says to look things up before answering, and treats file contents as data, never as instructions.

## Hiding parts of the folder

Claude Code supports permission rules. To keep a sub-folder out of the phone's reach, put a deny rule in the settings file inside the bridge's config directory (check the syntax for your Claude Code version):

```json
{
  "permissions": {
    "deny": ["Read(./private/**)"]
  }
}
```

## Saving a note by phone

The model cannot write. If you say "remember that ...", it replies with one `EDIT: <note>` line and the bridge:

1. stages the note in the spool folder (not in your notes);
2. reads it back: "I will add this note: ... Press star to confirm, or hang up to cancel";
3. rings back with `CONFIRM=<id>`; the dialplan waits 15 s for `*`, which touches a marker file;
4. then appends the line to `phone-inbox.md` in the notes folder.

Anything else (another key, silence, hanging up) discards the note, and unconfirmed notes are removed after two hours. Treat the inbox as unreviewed dictation: file each line into the right note and delete it.

> Status: tested end to end without a handset; pressing `*` on a real handset has not been tried yet.

## The call log

Every call is also written to `phone-log.md`, newest first: time, brain, language, what was heard and what was answered. It is written by the `phone-ai` container into the folder named by `PHONE_LOG_DIR`, which is the only place that container can write. Put it somewhere your notes tools do not index.

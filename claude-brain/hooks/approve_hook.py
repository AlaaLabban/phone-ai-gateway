#!/usr/bin/env python3
"""PreToolUse hook for phone chats: during a turn that came from the phone, a command, a file edit or an MCP
tool waits until the owner presses * on a confirmation call.

The bridge (claude_brain.py) marks a phone turn with active/<session id>; this hook then drops
approvals/<session id>.<n>.req and waits for the bridge to answer <same>.yes or <same>.no. A yes lets the call go
on through the normal permission checks (auto mode still applies); a no or a timeout denies it. Turns typed in
the Claude app have no active marker and pass straight through.
"""
import json
import os
import sys
import time

RC_DIR = os.environ.get("PHONE_RC_DIR", os.path.expanduser("~/.claude-phone-rc"))
WAIT_SECONDS = 400          # the settings give this hook 420 s; the bridge gives up first
ACTIVE_MAX_AGE = 15 * 60    # a marker older than this is a leftover, not a live phone turn


def deny(reason):
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                             "permissionDecisionReason": reason}}))
    sys.exit(0)


def main():
    event = json.load(sys.stdin)
    sid = event.get("session_id", "")
    active = f"{RC_DIR}/active/{sid}"
    try:
        if time.time() - os.path.getmtime(active) > ACTIVE_MAX_AGE:
            return
    except OSError:
        return  # not a phone turn
    os.makedirs(f"{RC_DIR}/approvals", mode=0o700, exist_ok=True)
    base = f"{RC_DIR}/approvals/{sid}.{time.time_ns()}"
    with open(f"{base}.req.tmp", "w") as f:
        json.dump({"tool": event.get("tool_name", ""), "input": event.get("tool_input", {})}, f)
    os.rename(f"{base}.req.tmp", f"{base}.req")
    deadline = time.time() + WAIT_SECONDS
    while time.time() < deadline:
        if os.path.exists(f"{base}.yes"):
            os.remove(f"{base}.yes")
            return  # approved: carry on through the normal permission checks
        if os.path.exists(f"{base}.no"):
            os.remove(f"{base}.no")
            break
        time.sleep(0.5)
    for leftover in (f"{base}.req",):
        if os.path.exists(leftover):
            os.remove(leftover)
    deny("The owner did not confirm this action on the phone (no star was pressed), so it was not done. Do not retry "
         "it in this turn; say in your spoken reply what you would have done.")


if __name__ == "__main__":
    main()

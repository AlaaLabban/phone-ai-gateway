#!/bin/sh
# Stop hook for phone chats: record that the session finished a turn. phone_chat.py reads the final reply
# (last_assistant_message) from the file this leaves in stops/.
d="${PHONE_RC_DIR:-$HOME/.claude-phone-rc}/stops"
in=$(cat)
sid=$(printf "%s" "$in" | jq -r .session_id)
printf "%s" "$in" > "$d/$sid.tmp" && mv "$d/$sid.tmp" "$d/$sid.json"

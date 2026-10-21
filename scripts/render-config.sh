#!/usr/bin/env bash
# Render config/pjsip.conf from config/pjsip.conf.example and .env.
set -euo pipefail
cd "$(dirname "$0")/.."

[ -f .env ] || { echo ".env is missing: copy .env.example and fill it in" >&2; exit 1; }
# Read KEY=VALUE lines without executing them: a password may contain characters the shell would interpret.
while IFS= read -r line || [ -n "$line" ]; do
  case "$line" in ''|\#*) continue ;; esac
  key=${line%%=*}
  value=${line#*=}
  value=${value%% #*}                     # drop a trailing " # comment"
  value=${value%"${value##*[![:space:]]}"} # trim trailing spaces
  [[ "$key" =~ ^[A-Z_]+$ ]] || continue
  printf -v "$key" '%s' "$value"
done < .env
for v in PBX_IP LAN_CIDR ATA_IP SIP_PASSWORD; do
  value="${!v:-}"
  if [ -z "$value" ] || [ "$value" = CHANGE_ME ]; then
    echo "$v is not set in .env" >&2
    exit 1
  fi
done

case "$SIP_PASSWORD" in
  *\;*) echo "SIP_PASSWORD must not contain ';' (Asterisk treats it as the start of a comment)" >&2; exit 1 ;;
esac

umask 077   # the rendered file holds the SIP secret
content=$(<config/pjsip.conf.example)
content=${content//@PBX_IP@/"$PBX_IP"}
content=${content//@LAN_CIDR@/"$LAN_CIDR"}
content=${content//@ATA_IP@/"$ATA_IP"}
content=${content//@SIP_PASSWORD@/"$SIP_PASSWORD"}
printf '%s\n' "$content" > config/pjsip.conf
echo "wrote config/pjsip.conf (mode 600)"

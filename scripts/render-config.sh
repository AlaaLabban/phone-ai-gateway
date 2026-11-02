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

umask 077   # the rendered files hold SIP secrets

# render <template> <output> <VAR>...: replace each @VAR@ with its value from .env
render() {
  local template=$1 out=$2 content
  shift 2
  content=$(<"$template")
  for v in "$@"; do
    content=${content//@$v@/"${!v}"}
  done
  printf '%s\n' "$content" > "$out"
  echo "wrote $out (mode 600)"
}

render config/pjsip.conf.example config/pjsip.conf PBX_IP LAN_CIDR ATA_IP SIP_PASSWORD

# Optional iPhone softphones: each file is written only when its settings are filled in, and removed
# otherwise, so pjsip.conf's #tryinclude picks up exactly the extensions you configured.
optional() {   # optional <name> <VAR>...: render config/pjsip_<name>.conf if every VAR is set
  local name=$1 v
  shift
  for v in "$@"; do
    case "${!v:-}" in ''|CHANGE_ME) rm -f "config/pjsip_$name.conf"; return ;; esac
    case "${!v}" in *\;*) echo "$v must not contain ';'" >&2; exit 1 ;; esac
  done
  render "config/pjsip_$name.conf.example" "config/pjsip_$name.conf" "$@"
}
optional tls PBX_IP LAN_CIDR PUBLIC_IP
if [ -f config/pjsip_tls.conf ]; then
  optional siperb SIPERB_PASSWORD
  optional groundwire GROUNDWIRE_PASSWORD
else
  rm -f config/pjsip_siperb.conf config/pjsip_groundwire.conf
fi

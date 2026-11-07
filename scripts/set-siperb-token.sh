#!/usr/bin/env bash
# Store a Siperb personal access token for public_ip_watch.py (Siperb: Settings → Developer Settings → new token).
#   set-siperb-token.sh [path]   (default: siperb-api.env in the checkout, git-ignored)
# The user and connection ids are the two ids in the URL Siperb's settings page calls when you open the
# connection (Users/<user id>/Connections/<connection id>). The token is never echoed.
set -euo pipefail
cd "$(dirname "$0")/.."
f=${1:-siperb-api.env}
read -r -s -p "Paste the Siperb token, then Enter: " pat; echo
[ -n "$pat" ] || { echo "empty, nothing saved"; exit 1; }
read -r -p "Siperb user id: " uid
read -r -p "Siperb connection id: " cid
umask 077
printf 'SIPERB_PAT=%s\nSIPERB_USER_ID=%s\nSIPERB_CONN_ID=%s\n' "$pat" "$uid" "$cid" > "$f"
echo "saved to $f (600). Testing it..."
SIPERB_API_ENV="$PWD/$f" python3 scripts/public_ip_watch.py --siperb-test

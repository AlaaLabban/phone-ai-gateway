#!/usr/bin/env python3
"""public-ip-watch: keep the softphones working when your provider changes your public IP.

Two places hold the public IP literally and break silently when it changes:
  1. Asterisk: PUBLIC_IP in .env, rendered into config/pjsip_tls.conf as external_signaling_address and
     external_media_address (a hostname can't be used there, see docs/channels/softphone.md).
  2. Siperb: the allowed source IP of the Outbound Registration connection. Siperb only accepts calls
     from that address, so a stale value turns every call to the iPhone into a 403.

Every run (systemd/public-ip-watch.timer, every 5 minutes): read the public IP from two independent
services, which must agree. If it differs from PUBLIC_IP: back up .env, rewrite that line, re-run
scripts/render-config.sh, wait for active calls to end (up to 10 min), restart Asterisk. If a Siperb
personal access token is configured, also update the allowed source through Siperb's API and read it
back; once an hour it compares Siperb's value with the current IP, to catch drift. Every change or
failure can be pushed to ntfy. Silent when nothing changed.

Siperb's API is not documented: the calls below mirror what its own settings page sends, so they can
break whenever Siperb changes that page. Without a token the alert tells you what to change by hand.

Settings (environment): CHECKOUT (this repository, default: the folder above this script),
SIPERB_API_ENV (a 600 file with SIPERB_PAT, SIPERB_USER_ID, SIPERB_CONN_ID; see set-siperb-token.sh),
NTFY_URL, NTFY_TOPIC and NTFY_TOKEN (optional), STATE_DIRECTORY (set by systemd).
Flags: --dry-run (change nothing, print what would happen), --ip X (pretend the public IP is X),
--siperb-test (read-only check that the Siperb token works).
"""
import ipaddress
import json
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime
from pathlib import Path

CHECKOUT = Path(os.environ.get("CHECKOUT", Path(__file__).resolve().parent.parent))
ENV_FILE = CHECKOUT / ".env"
SIPERB_ENV = Path(os.environ.get("SIPERB_API_ENV", CHECKOUT / "siperb-api.env"))
NTFY_URL = os.environ.get("NTFY_URL", "")        # e.g. https://ntfy.example.com/ ; empty = log only
NTFY_TOPIC = os.environ.get("NTFY_TOPIC", "phone")
NTFY_TOKEN = os.environ.get("NTFY_TOKEN", "")
STATE = Path(os.environ.get("STATE_DIRECTORY", Path.home() / ".local/state/public-ip-watch"))
API = "https://api.siperb.com/Users/{uid}/Connections/{cid}"
IP_SOURCES = ["https://api.ipify.org", "https://ipv4.icanhazip.com", "https://checkip.amazonaws.com"]
UA = {"User-Agent": "public-ip-watch/1.0"}
SIPERB_CHECK_EVERY = 3600
CALL_WAIT_MAX = 600

DRY = "--dry-run" in sys.argv
FORCED_IP = sys.argv[sys.argv.index("--ip") + 1] if "--ip" in sys.argv else None


def log(msg):
    print(f"{datetime.now():%Y-%m-%d %H:%M:%S} {msg}", flush=True)


def parse_kv(path):
    """KEY=VALUE file, parsed, never sourced."""
    out = {}
    for line in path.read_text().splitlines():
        if "=" in line and not line.lstrip().startswith("#"):
            k, v = line.split("=", 1)
            out[k.strip()] = v.split(" #", 1)[0].strip()
    return out


def notify(title, body, priority=4):
    log(f"ALERT [{title}] {body}")
    if DRY or not NTFY_URL:
        return
    try:
        # JSON publish: HTTP headers are latin-1, so an emoji title can't go in a Title: header.
        payload = {"topic": NTFY_TOPIC, "title": title, "message": body, "priority": priority,
                   "tags": ["telephone_receiver"]}
        req = urllib.request.Request(NTFY_URL, data=json.dumps(payload).encode(), method="POST",
                                     headers={"Content-Type": "application/json"})
        if NTFY_TOKEN:
            req.add_header("Authorization", "Bearer " + NTFY_TOKEN)
        urllib.request.urlopen(req, timeout=15).read()
    except Exception as e:  # never let an alert failure hide the rest of the run
        log(f"ntfy publish FAILED: {e}")


def public_ip():
    if FORCED_IP:
        return FORCED_IP
    seen = []
    for url in IP_SOURCES:
        try:
            txt = urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=10).read().decode().strip()
            ip = ipaddress.IPv4Address(txt)
            if ip.is_global:
                seen.append(str(ip))
        except Exception as e:
            log(f"ip source {url} failed: {e}")
        if len(seen) >= 2:
            break
    if not seen:
        return None
    if len(seen) == 2 and seen[0] != seen[1]:
        log(f"ip sources disagree {seen}; skipping this run")
        return None
    return seen[0]


def rx(cmd):
    return subprocess.run(["docker", "exec", "asterisk", "asterisk", "-rx", cmd],
                          capture_output=True, text=True, timeout=30).stdout


def fix_asterisk(old, new):
    text = ENV_FILE.read_text()
    new_text = re.sub(r"^PUBLIC_IP=\S*", f"PUBLIC_IP={new}", text, flags=re.M)
    if DRY:
        log(f"DRY: would set PUBLIC_IP {old} -> {new}, re-render the config and restart asterisk")
        return "would update (dry run)"
    STATE.mkdir(parents=True, exist_ok=True)
    shutil.copy2(ENV_FILE, STATE / f"env.{datetime.now():%Y%m%d-%H%M%S}.bak")
    tmp = ENV_FILE.with_name(".env.tmp")
    tmp.write_text(new_text)
    os.chmod(tmp, 0o600)
    tmp.replace(ENV_FILE)
    subprocess.run([str(CHECKOUT / "scripts/render-config.sh")], check=True, capture_output=True, timeout=60)
    waited = 0
    while waited < CALL_WAIT_MAX:  # don't cut a live call
        m = re.search(r"(\d+) active call", rx("core show channels count"))
        if m and m.group(1) == "0":
            break
        time.sleep(15)
        waited += 15
    subprocess.run(["docker", "restart", "asterisk"], check=True, capture_output=True, timeout=120)
    return f"updated (restarted{' after waiting ' + str(waited) + ' s for a call to end' if waited else ''})"


def siperb_req(env, method, body=None):
    url = API.format(uid=env["SIPERB_USER_ID"], cid=env["SIPERB_CONN_ID"])
    req = urllib.request.Request(url, method=method, headers={**UA, "X-Api-Key": env["SIPERB_PAT"]},
                                 data=json.dumps(body).encode() if body is not None else None)
    if body is not None:
        req.add_header("Content-Type", "application/json")
    with urllib.request.urlopen(req, timeout=20) as r:
        txt = r.read().decode()
        return json.loads(txt) if txt else None


def put_body(c, allow):
    """Mirror exactly what Siperb's settings page sends on 'Update Connection' (Outbound_Reg_Details).
    password "" == 'No Password Changes' (the page clears the field when that option is selected)."""
    r = c["Registration"]
    return {
        "LastModified": c.get("LastModified", ""),
        "Type": "OutboundRegistration",
        "SbcServer": {"Host": c["SbcServer"]["Host"]},
        "AllowSrc": allow,
        "Transcoding": {"ServerLiveIp": c["Transcoding"].get("LiveIp", ""),
                        "Enabled": bool(c["Transcoding"].get("Enabled")), "Options": {}},
        "DateCreated": c.get("DateCreated", ""),
        "DialPattern": c.get("DialPattern", "."),
        "Disabled": bool(c.get("Disabled", False)),
        "Expiry": c.get("Expiry"),
        "TimeOfDayRouting": c.get("TimeOfDayRouting"),
        "Name": c["Name"],
        "Registration": {
            "registrar": "", "registrar_address": r["registrar_address"],
            "registrar_port": int(r["registrar_port"]), "registrar_username": r["registrar_username"],
            "aor": "", "username": r["username"], "password": "", "disabled": bool(r.get("disabled", False)),
            "binding_uri_host": r["binding_uri_host"], "binding_uri_params": r.get("binding_uri_params", ""),
            "binding_params": r.get("binding_params", ""),
            "transport_port": int(r["transport_port"]), "transport_type": r["transport_type"],
        },
        "Status": {"expires": "", "state": ""},
        "Weight": c.get("Weight", "0"),
        "CustomHeaders": c.get("CustomHeaders", []),
        "Reformat": c.get("Reformat", []),
        "OutboundCallConcurrency": c.get("OutboundCallConcurrency"),
        **({"Method": c["Method"]} if c.get("Method") else {}),
    }


def fix_siperb(ip, force=False):
    """Returns (status_text, ok). force=False only reads (drift check) unless a mismatch is found."""
    if not SIPERB_ENV.exists():
        return "not automated (no Siperb token). Update by hand: Siperb → Settings → Connections → your " \
               f"Outbound Registration connection → Registration → Allow Source IP = {ip}/32", False
    env = parse_kv(SIPERB_ENV)
    want = [f"{ip}/32"]
    try:
        c = siperb_req(env, "GET")
        if c.get("AllowSrc") == want:
            return "already correct", True
        if DRY:
            return f"DRY: would change AllowSrc {c.get('AllowSrc')} -> {want}", True
        siperb_req(env, "PUT", put_body(c, want))
        after = siperb_req(env, "GET")
        if after.get("AllowSrc") == want and after["Registration"].get("password"):
            return f"updated ({c.get('AllowSrc')} → {want})", True
        return f"PUT sent but read-back is wrong: AllowSrc={after.get('AllowSrc')}", False
    except urllib.error.HTTPError as e:
        hint = " (token expired or revoked? make a new one)" if e.code in (401, 403) else ""
        return f"API error HTTP {e.code}{hint}. Update by hand: Allow Source IP = {ip}/32", False
    except Exception as e:
        return f"API error {e!r}. Update by hand: Allow Source IP = {ip}/32", False


def siperb_test():
    """Read-only check that the stored token works (used by set-siperb-token.sh)."""
    env = parse_kv(SIPERB_ENV)
    try:
        c = siperb_req(env, "GET")
        print(f"token works. Allowed source = {c.get('AllowSrc')}, current IP = {public_ip()}")
    except urllib.error.HTTPError as e:
        print(f"Siperb refused the token: HTTP {e.code}")
        sys.exit(1)


def main():
    if "--siperb-test" in sys.argv:
        return siperb_test()
    STATE.mkdir(parents=True, exist_ok=True)
    ip = public_ip()
    if not ip:
        log("no public IP this run")
        return
    old = parse_kv(ENV_FILE).get("PUBLIC_IP") or None
    if old is None:
        log("PUBLIC_IP is not set in .env (softphones not configured); nothing to do")
        return
    if old != ip:
        log(f"public IP changed: {old} -> {ip}")
        a = fix_asterisk(old, ip)
        s, ok = fix_siperb(ip, force=True)
        (STATE / "siperb-checked").write_text(str(time.time()))
        notify("🏠 Public IP changed" + ("" if ok else " — action needed"),
               f"{old} → {ip}\n"
               f"• Asterisk: {a}\n"
               f"• Siperb: {s}\n"
               f"• Anything else holding the old address (router settings, firewall rules) still needs a hand edit",
               priority=3 if ok else 5)
        return
    # Same IP: hourly drift check of Siperb (catches a failed earlier update or a manual edit).
    stamp = STATE / "siperb-checked"
    last = float(stamp.read_text()) if stamp.exists() else 0
    if SIPERB_ENV.exists() and time.time() - last > SIPERB_CHECK_EVERY:
        s, ok = fix_siperb(ip)
        stamp.write_text(str(time.time()))
        log(f"siperb drift check: {s}")
        if not ok or s.startswith("updated"):
            notify("📞 Siperb allowed IP" + ("" if ok else " — action needed"), s, priority=3 if ok else 5)


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Copy Traefik's Let's Encrypt certificate into Asterisk's SIP TLS transport.

Groundwire (and Acrobits' SIPIS push servers) check the SIP TLS certificate, so a self-signed one is not
enough. If Traefik already renews a certificate for your domain (for example a wildcard by DNS challenge),
this copies it to config/keys/sip.pem / sip.key whenever it changes and restarts Asterisk, because PJSIP
only loads TLS certificates at start. The restart waits for a moment with no calls up; until then the old,
still valid, certificate keeps serving. Run daily by systemd/asterisk-tls-sync.timer.

Settings (environment): ACME_JSON (Traefik's acme.json), KEYS_DIR (the checkout's config/keys),
CERT_DOMAIN (the certificate's main domain, e.g. example.com for a *.example.com wildcard).
"""
import base64
import json
import os
import subprocess
import sys

ACME = os.environ["ACME_JSON"]
KEYS = os.environ["KEYS_DIR"]
DOMAIN = os.environ["CERT_DOMAIN"]


def write_if_changed(path, data):
    try:
        with open(path, "rb") as f:
            if f.read() == data:
                return False
    except FileNotFoundError:
        pass
    with open(f"{path}.tmp", "wb") as f:
        f.write(data)
    os.chmod(f"{path}.tmp", 0o600)
    os.replace(f"{path}.tmp", path)
    return True


def asterisk(cmd):
    return subprocess.run(["docker", "exec", "asterisk", "asterisk", "-rx", cmd],
                          capture_output=True, text=True, timeout=30).stdout


def main():
    with open(ACME) as f:
        store = json.load(f)
    cert = next((c for resolver in store.values() for c in (resolver.get("Certificates") or [])
                 if c["domain"]["main"] == DOMAIN), None)
    if cert is None:
        sys.exit(f"no certificate for {DOMAIN} in {ACME}")
    os.makedirs(KEYS, exist_ok=True)
    changed = write_if_changed(f"{KEYS}/sip.pem", base64.b64decode(cert["certificate"]))
    changed |= write_if_changed(f"{KEYS}/sip.key", base64.b64decode(cert["key"]))
    flag = f"{KEYS}/.restart-pending"
    if changed:
        open(flag, "w").close()
        print("certificate updated")
    if not os.path.exists(flag):
        print("certificate unchanged")
        return
    if "0 active calls" not in asterisk("core show channels count"):
        print("calls are up; Asterisk restart postponed to the next run")
        return
    subprocess.run(["docker", "restart", "asterisk"], check=True, capture_output=True, timeout=120)
    os.remove(flag)
    print("Asterisk restarted with the new certificate")


if __name__ == "__main__":
    main()

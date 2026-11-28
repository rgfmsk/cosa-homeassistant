#!/usr/bin/env python3
"""Probe the Cosa cloud API: which User-Agents work and which error codes it returns.

Usage: python3 cosa_api_probe.py you@example.com
The password is asked interactively. Tokens and passwords are never printed.
"""

import getpass
import json
import ssl
import sys
import urllib.error
import urllib.request

BASE = "https://kiwi-api.nuvia.com.tr"
OLD_BASE = "https://kiwi.cosa.com.tr"
try:
    import certifi

    SSL_CTX = ssl.create_default_context(cafile=certifi.where())
except ImportError:
    SSL_CTX = ssl.create_default_context()

IOS_UA = "Cosa/1 CFNetwork/3860.200.71 Darwin/25.1.0"
HONEST_UA = "HomeAssistant-Cosa/1.0.7"


def post(path, payload, ua=IOS_UA, token=None, base=BASE):
    headers = {"Content-Type": "application/json", "provider": "cosa", "Accept": "*/*"}
    if ua is not None:
        headers["User-Agent"] = ua
    if token:
        headers["authtoken"] = token
    req = urllib.request.Request(
        base + path, data=json.dumps(payload).encode(), headers=headers, method="POST"
    )
    try:
        with urllib.request.urlopen(req, timeout=15, context=SSL_CTX) as r:
            status, body = r.status, r.read()
    except urllib.error.HTTPError as e:
        status, body = e.code, e.read()
    except urllib.error.URLError as e:
        if isinstance(e.reason, ssl.SSLCertVerificationError):
            sys.exit(
                "SSL certificate check failed: this Python has no CA bundle.\n"
                "Fix: run 'open \"/Applications/Python 3.X/Install Certificates.command\"' "
                "(X = your version) or 'pip3 install certifi', then retry."
            )
        return None, {"_exception": repr(e)}
    except Exception as e:  # noqa: BLE001
        return None, {"_exception": repr(e)}
    try:
        return status, json.loads(body or b"{}")
    except ValueError:
        return status, {"_raw": body[:200].decode(errors="replace")}


def summary(data):
    if not isinstance(data, dict):
        return repr(data)[:200]
    safe = {k: v for k, v in data.items() if k in ("ok", "code", "message", "error", "_exception", "_raw")}
    safe["keys"] = sorted(data.keys())
    return json.dumps(safe, ensure_ascii=False)


def show(label, status, data):
    print(f"{label:<48} HTTP {status}  {summary(data)}")


def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    email = sys.argv[1]
    password = getpass.getpass("Cosa password: ")

    print("\n== 0. Same credentials on old vs new host ==")
    for label, base in [("old host kiwi.cosa.com.tr", OLD_BASE), ("new host kiwi-api.nuvia.com.tr", BASE)]:
        status, data = post("/api/users/login", {"email": email, "password": password}, base=base)
        show(label, status, data)

    print("\n== 1. User-Agent tests (login) ==")
    token = None
    for label, ua in [
        ("iOS app UA (current)", IOS_UA),
        ("honest UA " + HONEST_UA, HONEST_UA),
        ("python default UA", None),
    ]:
        status, data = post("/api/users/login", {"email": email, "password": password}, ua=ua)
        show(label, status, data)
        if ua == HONEST_UA and data.get("authToken"):
            token = data["authToken"]

    if not token:
        print("\nHonest UA login failed; using iOS UA for the remaining tests.")
        _, data = post("/api/users/login", {"email": email, "password": password})
        token = data.get("authToken")
        if not token:
            sys.exit("Could not log in at all; stopping.")

    print("\n== 2. Honest UA with a valid token (data call) ==")
    status, data = post("/api/endpoints/getEndpoints", {}, ua=HONEST_UA, token=token)
    show("getEndpoints, honest UA", status, data)

    print("\n== 3. Error codes ==")
    status, data = post("/api/users/login", {"email": email, "password": password + "x"})
    show("login, wrong password", status, data)
    status, data = post("/api/endpoints/getEndpoints", {}, token="invalid-token-123")
    show("getEndpoints, invalid token", status, data)
    status, data = post("/api/endpoints/getEndpoints", {})
    show("getEndpoints, no token", status, data)
    status, data = post("/api/endpoints/getEndpoint", {"endpoint": "000000000000000000000000"}, token=token)
    show("getEndpoint, valid token + unknown device", status, data)

    print("\nPaste everything above into the chat (no secrets in it).")


if __name__ == "__main__":
    main()

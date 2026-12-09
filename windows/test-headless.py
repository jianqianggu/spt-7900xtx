"""Check whether Fika would offer a headless host.

The raid screen enables "Use Headless Host" only when
GET /fika/headless/available returns at least one client in the READY state.
"""

import argparse
import json
import ssl
import sys
import urllib.error
import urllib.request
import zlib

ZLIB_HEADERS = (b"\x78\x9c", b"\x78\xda", b"\x78\x01")


def fetch(url):
    ctx = ssl._create_unverified_context()
    request = urllib.request.Request(url, method="GET")
    with urllib.request.urlopen(request, context=ctx, timeout=15) as response:
        raw = response.read()
    if raw[:2] in ZLIB_HEADERS:
        raw = zlib.decompress(raw)
    return json.loads(raw.decode())


def main():
    parser = argparse.ArgumentParser(description="See if a Fika headless host is available.")
    parser.add_argument("--server", default="https://192.168.0.12:6969", help="SPT server base URL")
    args = parser.parse_args()
    base = args.server.rstrip("/")

    available = fetch(base + "/fika/headless/available")
    registered = fetch(base + "/fika/headless/get").get("headlesses") or {}

    print(f"server: {base}")
    print(f"connected headless clients: {len(registered)}")
    for session_id, info in registered.items():
        if isinstance(info, dict):
            state = info.get("state", info)
        else:
            state = info
        print(f"  {session_id}: {state}")

    if available:
        print(f"HEADLESS HOST AVAILABLE ({len(available)})")
        for client in available:
            alias = client.get("alias", "")
            session_id = client.get("headlessSessionID", "")
            print(f"  {alias} {session_id}")
        return 0

    print("NO HEADLESS HOST")
    print("The raid screen would say: No headless clients are available.")
    return 1


if __name__ == "__main__":
    try:
        sys.exit(main())
    except urllib.error.URLError as error:
        print(f"check failed: {error}", file=sys.stderr)
        sys.exit(2)
    except Exception as error:
        print(f"check failed: {error}", file=sys.stderr)
        sys.exit(2)

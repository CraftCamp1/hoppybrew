#!/usr/bin/env python3
"""A stand-in for Brewfather's logging endpoint, for the preview.

HoppyBrew can forward an iSpindel's readings on to Brewfather. Proving that
works must never mean posting to the real service: the preview runs on restored
copies of real data, and a logging id is a write credential for somebody's
account. So the preview resolves ``log.brewfather.net`` to this script instead,
and the transcript it prints is exactly what would have been sent.

Run it in the preview DB container's network namespace, on port 80, so that the
URL the app was given resolves here:

    docker run -d --name hb-preview-bfstub --network "container:hb-preview-db" \\
      -v <repo>/tools/brewfather_stub.py:/stub.py:ro \\
      python:3.12-alpine python /stub.py

and give the app ``--add-host log.brewfather.net:127.0.0.1`` (the preview
compose does this). With that mapping in place the preview **cannot** reach the
real Brewfather even if the stub is not running: the forward fails with a
connection refused, which is the safe direction.

Two knobs, for the failure cases the task asks to see:

    STUB_STATUS=503   answer every POST with that status
    STUB_DELAY=10     wait this many seconds before answering, to force a
                      read timeout in the forwarder (its limit is 5 s)
"""

from __future__ import annotations

import json
import os
import sys
import time
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PORT = int(os.getenv("STUB_PORT", "80"))
STATUS = int(os.getenv("STUB_STATUS", "200"))
DELAY = float(os.getenv("STUB_DELAY", "0"))


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def do_POST(self):  # noqa: N802 - BaseHTTPRequestHandler's spelling
        length = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(length)
        stamp = datetime.now(timezone.utc).isoformat(timespec="seconds")
        print(f"--- {stamp} POST {self.path}", flush=True)
        print(f"    Content-Type: {self.headers.get('Content-Type')}", flush=True)
        try:
            body = json.loads(raw or b"{}")
            print("    body: " + json.dumps(body, sort_keys=True), flush=True)
            # The thing worth saying out loud in a transcript: our own device
            # token is not in what left the server.
            print(
                "    token present: %s" % ("token" in body),
                flush=True,
            )
        except ValueError:
            print(f"    body (not JSON): {raw!r}", flush=True)

        if DELAY:
            time.sleep(DELAY)
        self.send_response(STATUS)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def do_GET(self):  # noqa: N802
        """So a human can check the stub is up without posting anything."""
        payload = b"brewfather stub\n"
        self.send_response(200)
        self.send_header("Content-Type", "text/plain")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def log_message(self, fmt, *args):
        sys.stderr.write("stub: " + (fmt % args) + "\n")


def main() -> None:
    print(
        f"brewfather stub listening on :{PORT} "
        f"(status={STATUS}, delay={DELAY}s)",
        flush=True,
    )
    ThreadingHTTPServer(("0.0.0.0", PORT), Handler).serve_forever()


if __name__ == "__main__":
    main()

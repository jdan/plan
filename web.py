#!/usr/bin/env python3
"""Serve the live plan at / and daily snapshots at /archive/YYYY/MM/DD.

Runs in the plan-web container behind kamal-proxy, which terminates TLS.
Locally: python3 web.py /path/to/public-dir 8000
"""

import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import re
import sys

ARCHIVE = re.compile(r"/archive/(\d{4})/(\d{2})/(\d{2})/?")


def resolve(root: Path, path: str) -> Path | None:
    """Map a URL path to a file. Only / and real calendar dates are accepted."""
    path = path.split("?", 1)[0]
    if path == "/":
        return root / "plan.txt"
    match = ARCHIVE.fullmatch(path)
    if not match:
        return None
    try:
        day = datetime.date(*map(int, match.groups()))
    except ValueError:
        return None
    return root / "archive" / f"{day:%Y}" / f"{day:%m}" / f"{day:%d}.txt"


def make_server(root: Path, host: str, port: int) -> ThreadingHTTPServer:
    class Handler(BaseHTTPRequestHandler):
        server_version = "plan"
        sys_version = ""

        def do_GET(self):
            self.respond(body=True)

        def do_HEAD(self):
            self.respond(body=False)

        def respond(self, body: bool):
            file = resolve(root, self.path)
            try:
                data, status = file.read_bytes(), 200
            except (AttributeError, OSError):  # no route, or no snapshot that day
                data, status = b"Not found.\n", 404
            self.send_response(status)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Cache-Control", "public, max-age=60")
            self.end_headers()
            if body:
                self.wfile.write(data)

        def log_message(self, *args):
            pass  # no per-client logging

    return ThreadingHTTPServer((host, port), Handler)


if __name__ == "__main__":
    root = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("/data")
    port = int(sys.argv[2]) if len(sys.argv) > 2 else 8000
    make_server(root, "0.0.0.0", port).serve_forever()

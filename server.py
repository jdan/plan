#!/usr/bin/env python3
"""Answer one Finger connection on stdin/stdout.

systemd's plan-finger.socket (Accept=yes) listens on TCP 79 and starts one copy
per connection. The file was validated by publish.py, its only writer.
Locally: printf 'plan\\r\\n' | python3 server.py [plan.txt]
"""

from pathlib import Path
import sys

NAMES = (b"", b"plan", b"me")


def response(query: bytes, plan: Path) -> bytes:
    # A blank query is our single public profile, never a real account listing.
    if query.strip().removeprefix(b"/W").strip() not in NAMES:
        return b"No such public profile.\r\n"
    try:
        return plan.read_bytes().replace(b"\n", b"\r\n")
    except OSError as error:
        print(f"<3>Public plan unavailable: {error}", file=sys.stderr)
        return b"Plan temporarily unavailable.\r\n"


if __name__ == "__main__":
    plan = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).with_name("plan.txt")
    sys.stdout.buffer.write(response(sys.stdin.buffer.readline(256), plan))

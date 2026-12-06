#!/usr/bin/env python3
"""Answer one Finger connection on stdin/stdout.

systemd's plan-finger.socket (Accept=yes) listens on TCP 79 and starts one copy
per connection. The file was validated by publish.py, its only writer. Lines
are wrapped to 80 columns as they are sent (see wrap.py).
Locally: printf 'plan\\r\\n' | python3 server.py [~/.plan]
"""

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))  # python -I leaves it out
from wrap import wrap  # noqa: E402

NAMES = (b"", b"plan", b"me")


def response(query: bytes, plan: Path) -> bytes:
    # A blank query is our single public profile, never a real account listing.
    if query.strip().removeprefix(b"/W").strip() not in NAMES:
        return b"No such public profile.\r\n"
    try:
        text = plan.read_bytes().decode("utf-8", "replace")  # publish.py only writes UTF-8
    except OSError as error:
        print(f"<3>Public plan unavailable: {error}", file=sys.stderr)
        return b"Plan temporarily unavailable.\r\n"
    return wrap(text).replace("\n", "\r\n").encode()


if __name__ == "__main__":
    plan = Path(sys.argv[1]) if len(sys.argv) > 1 else Path.home() / ".plan"
    sys.stdout.buffer.write(response(sys.stdin.buffer.readline(256), plan))

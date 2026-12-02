#!/usr/bin/env python3
"""Publish the plan from stdin, or archive the live plan under today's date.

Production runs this as plan-git's forced SSH command (publish) and from
plan-archive.timer at 23:59 New York time (--archive).
"""

import argparse
import datetime
import os
from pathlib import Path
import sys
import tempfile
import unicodedata
from zoneinfo import ZoneInfo

MAX_BYTES = 64 * 1024
TIMEZONE = ZoneInfo("America/New_York")


def validate(data: bytes) -> bytes:
    """Return the normalized public text, or raise if it is unsafe to serve."""
    text = data.decode("utf-8").replace("\r\n", "\n")
    if not text.strip():
        raise ValueError("plan must not be empty")
    for char in text:
        if char not in "\n\t" and unicodedata.category(char).startswith("C"):
            raise ValueError("plan contains a control or invisible formatting character")
    normalized = (text.rstrip("\n") + "\n").encode("utf-8")
    if len(normalized) > MAX_BYTES:
        raise ValueError("plan including its final newline must be at most 64 KiB")
    return normalized


def write_atomic(path: Path, data: bytes):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=".plan-", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as target:
            target.write(data)
            target.flush()
            os.fsync(target.fileno())
            os.fchmod(target.fileno(), 0o644)
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def publish(public: Path, data: bytes):
    write_atomic(public / "plan.txt", validate(data))


def archive(public: Path, now: datetime.datetime | None = None) -> Path:
    day = (now or datetime.datetime.now(TIMEZONE)).astimezone(TIMEZONE).date()
    target = public / "archive" / f"{day:%Y}" / f"{day:%m}" / f"{day:%d}.txt"
    write_atomic(target, (public / "plan.txt").read_bytes())
    return target


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--public-dir", type=Path, default=Path("/srv/plan/public"))
    parser.add_argument("--archive", action="store_true", help="copy the live plan to archive/YYYY/MM/DD.txt")
    args = parser.parse_args()
    os.umask(0o022)
    try:
        if args.archive:
            print(f"Archived {archive(args.public_dir)}")
        else:
            # Bounded read; validate() enforces the real 64 KiB limit.
            publish(args.public_dir, sys.stdin.buffer.read(4 * MAX_BYTES))
    except (ValueError, UnicodeError, OSError) as error:
        print(f"Plan publication failed: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())

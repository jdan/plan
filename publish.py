#!/usr/bin/env python3
"""Validate a committed plan, or atomically publish the current main branch."""

import argparse
import fcntl
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unicodedata

MAX_BYTES = 64 * 1024


def validate(data: bytes) -> bytes:
    """Return the normalized public text, or raise if it is unsafe to serve."""
    text = data.decode("utf-8").replace("\r\n", "\n")
    if not text.strip():
        raise ValueError("plan.txt must not be empty")
    for char in text:
        if char not in "\n\t" and unicodedata.category(char).startswith("C"):
            raise ValueError("plan.txt contains a control or invisible formatting character")
    normalized = (text.rstrip("\n") + "\n").encode("utf-8")
    if len(normalized) > MAX_BYTES:
        raise ValueError("plan.txt including its final newline must be at most 64 KiB")
    return normalized


def committed_plan(repo: Path, revision: str) -> bytes:
    # `cat-file blob` refuses trees and submodules. A symlink is just a blob
    # holding its target path, so it is published as that text, never followed.
    spec = f"{revision}:plan.txt"
    return validate(subprocess.check_output(["git", "--git-dir", str(repo), "cat-file", "blob", spec]))


def publish(repo: Path, output: Path):
    output.mkdir(parents=True, exist_ok=True)
    # Serialize concurrent pushes, then resolve main *inside* the lock so an older
    # hook cannot overwrite a newer publication. Never execute pushed code.
    with (output / ".publish.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        data = committed_plan(repo, "refs/heads/main")
        fd, temporary = tempfile.mkstemp(prefix=".plan-", dir=output)
        try:
            with os.fdopen(fd, "wb") as target:
                target.write(data)
                target.flush()
                os.fsync(target.fileno())
                os.fchmod(target.fileno(), 0o644)
            os.replace(temporary, output / "plan.txt")
        finally:
            if os.path.exists(temporary):
                os.unlink(temporary)
    print("Published plan.txt (no service restart needed).", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, default=Path("/srv/plan/repo.git"))
    parser.add_argument("--output-dir", type=Path, default=Path("/srv/plan/public"))
    parser.add_argument("--check", metavar="REVISION")
    args = parser.parse_args()
    try:
        if args.check:
            committed_plan(args.repo, args.check)
        else:
            publish(args.repo, args.output_dir)
    except (ValueError, UnicodeError, OSError, subprocess.CalledProcessError) as error:
        print(f"Plan publication failed: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())

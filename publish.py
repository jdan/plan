#!/usr/bin/env python3
"""Validate a committed plan, or atomically publish the current main branch."""

import argparse
import fcntl
import os
from pathlib import Path
import subprocess
import sys
import tempfile

from content import MAX_BYTES, validate


def committed_plan(repo: Path, revision: str) -> bytes:
    oid = subprocess.check_output(
        ["git", "--git-dir", str(repo), "rev-parse", "--verify", "--end-of-options", revision + "^{commit}"],
        text=True,
    ).strip()
    # Reject symlinks and submodules: publication is always one ordinary blob.
    entry = subprocess.check_output(["git", "--git-dir", str(repo), "ls-tree", oid, "--", "plan.txt"], text=True)
    if not entry.startswith(("100644 blob ", "100755 blob ")):
        raise ValueError("The commit must contain a regular plan.txt file")
    spec = oid + ":plan.txt"
    size = int(subprocess.check_output(["git", "--git-dir", str(repo), "cat-file", "-s", spec]))
    if size > MAX_BYTES:
        raise ValueError("plan.txt must be at most 64 KiB")
    return validate(subprocess.check_output(["git", "--git-dir", str(repo), "show", spec]))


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

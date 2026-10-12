#!/bin/sh
# This is a forced SSH command, not an interactive shell. Never eval client input.
set -eu
case "${SSH_ORIGINAL_COMMAND:-}" in
    "git-receive-pack '/srv/plan/repo.git'") exec /usr/bin/git-receive-pack /srv/plan/repo.git ;;
    "git-upload-pack '/srv/plan/repo.git'") exec /usr/bin/git-upload-pack /srv/plan/repo.git ;;
    *) echo 'Only Git access to the plan repository is allowed.' >&2; exit 1 ;;
esac

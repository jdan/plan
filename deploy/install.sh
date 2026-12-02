#!/bin/sh
# Run as root from a reviewed copy of this project; takes a public-key file.
set -eu
[ "$(id -u)" -eq 0 ] || { echo 'Run as root.' >&2; exit 1; }
[ "$#" -eq 1 ] || { echo 'Usage: install.sh /path/to/publisher.pub' >&2; exit 1; }
key=$(cat "$1")
case "$key" in
    ssh-ed25519\ *|ssh-rsa\ *|ecdsa-sha2-*\ *) ;;
    *) echo 'Expected one OpenSSH public key.' >&2; exit 1 ;;
esac
[ "$(printf '%s\n' "$key" | wc -l)" -eq 1 ] || { echo 'Expected exactly one key line.' >&2; exit 1; }
base=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
command -v git >/dev/null
command -v python3 >/dev/null
if ! id plan-git >/dev/null 2>&1; then
    useradd --system --create-home --home-dir /srv/plan --shell /bin/sh plan-git
fi
install -d -o root -g root -m 755 /opt/plan
install -o root -g root -m 644 "$base/server.py" "$base/publish.py" /opt/plan/
install -o root -g root -m 755 "$base/deploy/git-access.sh" /opt/plan/git-access.sh
install -d -o root -g root -m 755 /srv/plan
install -d -o plan-git -g plan-git -m 755 /srv/plan/public
if [ ! -d /srv/plan/repo.git ]; then
    install -d -o plan-git -g plan-git -m 700 /srv/plan/repo.git
    runuser -u plan-git -- git init --bare --initial-branch=main /srv/plan/repo.git
fi
runuser -u plan-git -- git --git-dir=/srv/plan/repo.git config receive.denyNonFastForwards true
install -o root -g root -m 755 "$base/deploy/pre-receive" "$base/deploy/post-receive" /srv/plan/repo.git/hooks/
# Keep the forced-key configuration owned by root, not the publishing account.
install -d -o root -g root -m 755 /srv/plan/.ssh
printf 'restrict,command="/opt/plan/git-access.sh" %s\n' "$key" > /srv/plan/.ssh/authorized_keys
chown root:root /srv/plan/.ssh/authorized_keys
chmod 644 /srv/plan/.ssh/authorized_keys
if [ ! -f /srv/plan/public/plan.txt ]; then
    install -o plan-git -g plan-git -m 644 "$base/plan.txt" /srv/plan/public/plan.txt
fi
# Migration from the long-running asyncio service (2026-12); safe to repeat.
if [ -f /etc/systemd/system/plan-finger.service ]; then
    systemctl disable --now plan-finger.service
    rm -f /etc/systemd/system/plan-finger.service /opt/plan/content.py
fi
install -o root -g root -m 644 "$base/deploy/plan-finger.socket" "$base/deploy/plan-finger@.service" /etc/systemd/system/
systemctl daemon-reload
systemctl enable plan-finger.socket
systemctl restart plan-finger.socket
systemctl --no-pager status plan-finger.socket

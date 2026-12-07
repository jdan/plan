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
command -v python3 >/dev/null
command -v docker >/dev/null

if ! id plan-git >/dev/null 2>&1; then
    useradd --system --create-home --home-dir /srv/plan --shell /bin/sh plan-git
fi
install -d -o root -g root -m 755 /opt/plan
install -o root -g root -m 644 "$base/server.py" "$base/publish.py" "$base/web.py" "$base/wrap.py" "$base/favicon.png" /opt/plan/
install -o root -g root -m 755 "$base/deploy/plan-web.sh" /opt/plan/
install -d -o root -g root -m 755 /srv/plan
install -d -o plan-git -g plan-git -m 755 /srv/plan/public /srv/plan/public/archive

# Migration from Git push-to-publish (2026-12): keep a root-only backup of the
# old repository, then retire it. Safe to repeat.
if [ -d /srv/plan/repo.git ]; then
    tar -czf "/root/plan-repo-backup-$(date -u +%Y%m%d%H%M%S).tar.gz" -C /srv/plan repo.git
    rm -rf /srv/plan/repo.git
fi
rm -f /opt/plan/git-access.sh /opt/plan/content.py

# The publishing key can only run the publisher, which reads the plan on stdin.
# Keep this configuration owned by root, not the publishing account.
install -d -o root -g root -m 755 /srv/plan/.ssh
printf 'restrict,command="/usr/bin/python3 -I -B /opt/plan/publish.py" %s\n' "$key" > /srv/plan/.ssh/authorized_keys
chown root:root /srv/plan/.ssh/authorized_keys
chmod 644 /srv/plan/.ssh/authorized_keys

# Migration from the long-running asyncio Finger service (2026-12); safe to repeat.
if [ -f /etc/systemd/system/plan-finger.service ]; then
    systemctl disable --now plan-finger.service
    rm -f /etc/systemd/system/plan-finger.service
fi
install -o root -g root -m 644 "$base/deploy/plan-finger.socket" "$base/deploy/plan-finger@.service" \
    "$base/deploy/plan-archive.service" "$base/deploy/plan-archive.timer" /etc/systemd/system/
systemctl daemon-reload
systemctl enable plan-finger.socket plan-archive.timer
systemctl restart plan-finger.socket plan-archive.timer

sh /opt/plan/plan-web.sh
systemctl --no-pager status plan-finger.socket plan-archive.timer

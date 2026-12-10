# Operations

## Locations

| Item | Location |
| --- | --- |
| Plan source | `~/.plan` on Jordan's Mac (not in this repository) |
| Publish-on-save | `~/.config/nvim/plugin/plan.lua`, chezmoi `dot_config/nvim/plugin/plan.lua` |
| Code and docs | `/Users/jdan/Projects/plan`, public GitHub `jdan/plan` (MIT) |
| Administrative SSH alias | `hetzner` (logs in as `jdan`; admin uses `root@hetzner`) |
| Hetzner IPv4 | `204.168.228.117` |
| Installed, reviewed code | `/opt/plan` |
| Live plan | `/srv/plan/public/plan.txt` |
| Archive | `/srv/plan/public/archive/YYYY/MM/DD.txt` |
| Publisher SSH authorization | `/srv/plan/.ssh/authorized_keys` (root-owned) |
| Units | `/etc/systemd/system/plan-finger.socket`, `plan-finger@.service`, `plan-archive.service`, `plan-archive.timer` |
| Web | Docker container `plan-web` on network `kamal`, kamal-proxy service `plan-web` |
| Old Git repository backup | `/root/plan-repo-backup-*.tar.gz` |
| DNS | Netlify-managed `plan.jordanscales.com` A record |

## Install or deliberately update code

Run the test suite first. The installer needs Python 3.10+, systemd, Docker, and
the existing `kamal-proxy` container. It does not change DNS or firewalls, and
it keeps the live plan and archive. Inspect it before running it.

```sh
git archive HEAD | ssh root@hetzner 'rm -rf /root/plan-install && mkdir -p /root/plan-install && tar -x -C /root/plan-install'
scp ~/.ssh/id_hetzner.pub root@hetzner:/root/plan-install/publisher.pub
ssh root@hetzner 'sh /root/plan-install/deploy/install.sh /root/plan-install/publisher.pub'
ssh root@hetzner 'rm -rf /root/plan-install'
```

It replaces the publishing authorized key with the one supplied; the private key
stays local. It recreates the `plan-web` container (a few seconds of web
downtime) and restarts the Finger socket. It also performs two idempotent
migrations: it removes the old long-running `plan-finger.service`, and it backs
up then removes the old `/srv/plan/repo.git` Git publishing repository.

To recreate only the web container (for example to pick up a newer
`python:3.12-alpine` image): `ssh root@hetzner 'sh /opt/plan/plan-web.sh'`.

## DNS and firewall

`plan.jordanscales.com` is an A record to `204.168.228.117` in the existing
Netlify zone. No apex changes, Cloudflare proxy, or AAAA record. TCP 79 must be
reachable; HTTP/HTTPS are already served by kamal-proxy for other sites, which
also obtains the certificate. Ubuntu UFW was inactive during the initial
inspection; don't enable it blindly on a host with existing services.

## Check health

```sh
finger @plan.jordanscales.com
curl -i https://plan.jordanscales.com/
curl -i https://plan.jordanscales.com/archive/2026/12/02
ssh root@hetzner 'systemctl --no-pager status plan-finger.socket plan-archive.timer'
ssh root@hetzner 'systemctl list-timers plan-archive.timer --no-pager'
ssh root@hetzner 'journalctl -u plan-archive -n 20 --no-pager'
ssh root@hetzner 'docker ps --filter name=plan-web; docker exec kamal-proxy kamal-proxy list | grep plan'
```

`root` queries must not reveal a real account; forwarding must be refused.

## Publication repair

A rejected save leaves the previous live plan in place and shows the error in
Neovim (or on stderr for a manual `ssh -T plan-git@hetzner < ~/.plan`). Fix the
file and save again. If a day's archive is missing or wrong, an administrator
can rerun the snapshot before midnight New York time:

```sh
ssh root@hetzner 'systemctl start plan-archive.service'
```

After midnight it would write the new day; fix an older day by writing the file
under `/srv/plan/public/archive/` as `plan-git` with mode 644.

## Backup

`~/.plan` is a single local file and the server keeps only the live copy plus
the nightly archive. To keep a private copy of the archive on the Mac:

```sh
rsync -a root@hetzner:/srv/plan/public/archive/ ~/plan-archive/
```

Code and docs are in Git (`git push origin main` syncs GitHub; nothing deploys
from GitHub). Don't commit the plan or secrets here.

## Disable / remove

To stop serving without deleting anything:

```sh
ssh root@hetzner 'systemctl disable --now plan-finger.socket plan-archive.timer'
ssh root@hetzner 'docker exec kamal-proxy kamal-proxy remove plan-web; docker rm -f plan-web'
```

Remove the `plan.jordanscales.com` DNS record if retiring the endpoint. Back up
`/srv/plan/public` first. Only then, if intentionally uninstalling, remove the
four units, `/opt/plan`, `/srv/plan`, and the `plan-git` account; run
`systemctl daemon-reload`. Do not touch other hosted services or apex DNS.

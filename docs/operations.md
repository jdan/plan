# Operations

## Locations

| Item | Location |
| --- | --- |
| Local source | `/Users/jdan/Projects/plan` |
| Administrative SSH alias | `hetzner` (root) |
| Hetzner IPv4 | `204.168.228.117` |
| Installed, reviewed code | `/opt/plan` |
| Private bare Git repository | `/srv/plan/repo.git` |
| Public content | `/srv/plan/public/plan.txt` |
| Publisher SSH authorization | `/srv/plan/.ssh/authorized_keys` |
| Units | `/etc/systemd/system/plan-finger.socket`, `plan-finger@.service` |
| DNS | Netlify-managed `plan.jordanscales.com` A record |

## Initial installation / deliberate code update

Run the test suite first. The installer requires Python 3.10+, Git, systemd,
and the standard Ubuntu administrative tools already present on the host.
It creates a restricted publishing account and a hardened socket-activated
service; it does not change DNS or firewalls. It also migrates a host from the
old long-running `plan-finger.service` (stops it, removes it and `content.py`).
Inspect the installer before running it.

Example staging workflow from the project directory:

```sh
git archive HEAD | ssh hetzner 'mkdir -p /root/plan-install && tar -x -C /root/plan-install'
scp ~/.ssh/id_hetzner.pub hetzner:/root/plan-install/publisher.pub
ssh hetzner 'sh /root/plan-install/deploy/install.sh /root/plan-install/publisher.pub'
ssh hetzner 'rm -rf /root/plan-install'
```

The installer preserves an existing repository and live plan. A deliberate code
update restarts the socket (in-flight connections finish; each lives ≤5 s). It replaces the publishing authorized key with the
one supplied, so use the intended public key. The private key stays local.

Set up the content remote once:

```sh
git remote add publish ssh://plan-git@hetzner/srv/plan/repo.git
git push -u publish main
git config remote.pushDefault publish
```

The `hetzner` alias supplies the host and key from your existing SSH config;
`plan-git@` explicitly overrides its usual root user. Other computers need the
same alias and authorized key or an administrative key-rotation step.

## DNS and firewall

Create only an A record for `plan.jordanscales.com` to `204.168.228.117` in the
existing Netlify zone. No apex changes, Cloudflare proxy, or AAAA record. If a
host/provider firewall is enabled, allow inbound TCP 79 without disturbing other
rules. Ubuntu UFW was inactive during the initial inspection; don't enable it
blindly on a host with existing services. DNS propagation and an external TCP
test, not a local-only check, establish reachability.

## Check health

```sh
finger @plan.jordanscales.com
finger plan@plan.jordanscales.com
printf '\r\n' | nc -w 5 plan.jordanscales.com 79
ssh hetzner 'systemctl --no-pager status plan-finger.socket'
ssh hetzner 'journalctl -u "plan-finger@*" -n 50 --no-pager'
ssh hetzner 'ss -ltnp sport = :79'
```

Compare public text with local committed content when debugging. `root` queries
must not reveal a real account; forwarding must be refused.

## Publication repair

An invalid file is rejected before main changes. Fix the file, commit the fix,
and push again. A post-receive error can happen after Git accepts a push (for
example if the content directory fills up). An "Everything up-to-date" push
doesn't rerun the hook. Once the underlying problem is fixed, republish current
main explicitly:

```sh
ssh hetzner 'runuser -u plan-git -- /usr/bin/python3 /opt/plan/publish.py'
```

There is no service restart needed for this operation. Inspect errors and test
the public response. To restore content, make a new local commit containing the
desired old plan, then push it. Non-fast-forward pushes are disabled.

## Backup

The local repository and server bare repository both have version history.
There is also a private GitHub repository at `https://github.com/jdan/plan`,
configured as `origin` on the original checkout. Sync it explicitly:

```sh
git push origin main
```

`remote.pushDefault` remains `publish`, and `main` still tracks `publish/main`: plain
`git push` retains its existing live-publishing behavior. GitHub pushes are backup
only; there is no CI deployment or automatic synchronization between remotes.
For an additional private offline copy:

```sh
git bundle create /path/to/private-backup/plan.bundle --all
```

Store it somewhere separate from both the laptop and Hetzner. Keep the GitHub
repository private. Do not add secrets to Git history.

## Disable / remove

To stop serving without deleting history:

```sh
ssh hetzner 'systemctl disable --now plan-finger.socket'
```

Remove the `plan.jordanscales.com` DNS record if retiring the endpoint. Preserve
or back up `/srv/plan/repo.git` first. Only then, if intentionally uninstalling,
remove this service's two units, `/opt/plan`, `/srv/plan`, and `plan-git` account; run
`systemctl daemon-reload`. Do not touch other hosted services or apex DNS.

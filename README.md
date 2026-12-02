# plan

A tiny public workbench for Jordan Scales: one text file, private Git history,
explicit push-to-publish. Python standard library only.

```text
finger @plan.jordanscales.com
```

`plan`, `me`, `/W plan`, and a blank query all return the same text. Anything
else gets `No such public profile.` There are no real accounts behind it.

## Write and publish

`plan.txt` is the publication and pushing `main` is the publish button. Everything
in the live file is public, unencrypted, and archivable by anyone.

```sh
git pull --ff-only            # when switching computers
git diff -- plan.txt
git add plan.txt
git commit -m "Update plan"
git push                      # look for "Published plan.txt"
finger @plan.jordanscales.com
```

Saving or committing alone does not publish. Any push of `main` republishes that
commit's `plan.txt`, even one that only changes docs. Other branches are rejected
by the publishing remote. A push can be accepted even if the publish step after it
fails; see [operations](docs/operations.md#publication-repair).

File rules: UTF-8, at most 64 KiB, not empty, no control characters other than
newline and tab, no invisible Unicode formatting characters. CRLF is normalized.
A symlink is published as its target path text, never followed.

History stays in Git (`git log -- plan.txt`). Restore an old version with a new
commit (`git restore --source=<commit> -- plan.txt`), not by rewriting history;
non-fast-forward pushes are disabled. Never commit secrets: earlier revisions
remain on the server.

## Remotes

- `publish` → `ssh://plan-git@hetzner/srv/plan/repo.git`. Plain `git push` on
  this machine goes here (`remote.pushDefault`).
- `origin` → private [jdan/plan](https://github.com/jdan/plan), backup only.
  Sync explicitly with `git push origin main`. It never publishes or deploys.

A fresh clone from Hetzner names that remote `origin`, so plain `git push`
publishes there too. A clone from GitHub needs the `publish` remote added.

## How it works

```text
git push → SSH as plan-git (forced Git-only command) → /srv/plan/repo.git
  pre-receive:  publish.py --check validates the pushed commit's plan.txt
  post-receive: publish.py writes main's plan.txt atomically to /srv/plan/public
systemd plan-finger.socket (TCP 79, Accept=yes, ≤64 connections)
  → one sandboxed plan-finger@ instance per connection runs server.py
```

- **Content never runs code.** Hooks run root-owned scripts in `/opt/plan`,
  never anything from the pushed commit. Server code changes are a separate
  administrative deploy ([operations](docs/operations.md)).
- **One validation point.** `publish.py` is the only writer of the public file
  and refuses anything unsafe for a terminal. `server.py` just sends it.
- **Publishing account.** `plan-git` has no password; its root-owned
  `authorized_keys` uses `restrict` and a forced command that allows only
  receive/fetch of this repository.
- **Server sandbox.** A dynamic non-root user with no capabilities (systemd binds
  the port), a read-only filesystem, no new sockets, a 5-second lifetime, and
  memory/task limits. No per-client logging. Not a DDoS defense.
- **Hostname.** The apex `jordanscales.com` is on Netlify, and DNS can't route
  by port, so `plan.jordanscales.com` is an unproxied IPv4 A record to Hetzner.
  No AAAA record. Leave the apex and other hosted services alone.

## Develop locally

Requires Python 3.10+ and Git; macOS or Linux. Production is Ubuntu Python 3.12.

```sh
python3 -m unittest discover -s tests -v
printf 'plan\r\n' | python3 server.py          # serves ./plan.txt
```

## Notes

- [Deployment, health, repair, backup, removal](docs/operations.md)
- [Journal: decisions, verification, and future ideas](docs/journal.md)
- References: [RFC 1288](https://www.rfc-editor.org/rfc/rfc1288.txt),
  [Git hooks](https://git-scm.com/docs/githooks),
  [authorized_keys](https://man.openbsd.org/sshd.8#AUTHORIZED_KEYS_FILE_FORMAT),
  [systemd.socket](https://www.freedesktop.org/software/systemd/man/latest/systemd.socket.html),
  [systemd.exec](https://www.freedesktop.org/software/systemd/man/latest/systemd.exec.html)

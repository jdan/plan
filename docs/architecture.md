# Architecture and security

## Data flow

```text
local Git repository
  -> SSH as plan-git (forced Git-only command)
  -> /srv/plan/repo.git, main
  -> pre-receive: validate the new commit's plan.txt
  -> post-receive: extract only plan.txt, atomic rename
  -> /srv/plan/public/plan.txt
  -> Python Finger service, TCP 79
```

Only the current text is exposed. The service reads the file on each request,
so publication needs no restart. An advisory lock serializes publication and
main is resolved after taking the lock, preventing late hooks from restoring
older content. A failed validation rejects the push; a later publication error
leaves the previous live file intact and needs repair (Git post-receive hooks
cannot roll back an already accepted push).

## The hostname decision

On 2026-10-12 the apex `jordanscales.com` served the existing website through
Netlify. Its A records were `18.208.88.157` and `98.84.224.111`; Hetzner is
`204.168.228.117`. DNS A/AAAA records select an address, not an address per port,
and ordinary Finger clients do not use SRV records. We deliberately avoid
moving the apex or proxying the main website just to add Finger.

Instead use `plan.jordanscales.com`, an unproxied A record pointing to Hetzner,
with `finger @plan.jordanscales.com` as the preferred query. The blank query
returns Jordan's intentionally published profile. Optional named queries are
`plan` and `me`; they do not represent system accounts or email addresses.

## Service boundaries

- `server.py` uses asyncio and Python's standard library only.
- Binds IPv4 TCP 79; this deployment intentionally has no AAAA record.
- Runs as systemd dynamic user `plan-finger`, not root or the publishing user.
- Its sole capability is binding a privileged port. Filesystem is read-only,
  homes and devices protected, and memory/tasks/file descriptors are bounded.
- Reads a bounded file and validates it again before sending.
- Request size: 256 bytes. At most 64 active handlers. Five-second request and
  response timeouts. No per-client access log or query recording.
- `plan`, `me`, `/W plan`, and blank requests return the same text.
- Unknown names return a generic error. Forwarding is explicitly denied.
- No account discovery, login details, subprocess execution, or query paths.
- UTF-8 text is an explicit modern extension; CRLF responses follow the protocol.
- This is not a DDoS defense; an internet-facing port remains an availability risk.

## Publishing boundaries

The dedicated `plan-git` account has no password and its authorized key is forced
through a fixed-command allowlist. PTY, forwarding, agent forwarding, and user
startup commands are disabled with OpenSSH's `restrict` option. The account can
receive/fetch only this repository. It cannot SSH interactively using this key.
Its home and authorized key configuration are owned by root.

The installer initially uses the existing Hetzner public key. The private key
is never copied to the server or stored in this repository. A dedicated
publishing key could replace it later.

Code and executable publishing scripts live in root-owned `/opt/plan`. Hooks
execute those trusted scripts, never code from the newly pushed commit. Only
the publishing account can change the private repository and public content;
the network service can only read the public file. Root administrative access
remains a separate workflow.

The initial server repository receives the full project history, not only the
text file, but none of that history is exposed by Finger. A private offsite copy
is now hosted at `https://github.com/jdan/plan` as the local `origin` remote.
Synchronization is explicit (`git push origin main`), not automatic; plain
`git push` on the original checkout still targets Hetzner. GitHub has no deployment
workflow or production SSH credentials.

## References

- [RFC 1288: Finger](https://www.rfc-editor.org/rfc/rfc1288.txt)
- [Git hooks](https://git-scm.com/docs/githooks)
- [OpenSSH authorized_keys options](https://man.openbsd.org/sshd.8#AUTHORIZED_KEYS_FILE_FORMAT)
- [systemd execution sandbox](https://www.freedesktop.org/software/systemd/man/latest/systemd.exec.html)

# plan

A tiny public workbench for Jordan Scales: one text file, `~/.plan`, published on
save, with a daily archive. Python standard library only.

```text
$ finger @plan.jordanscales.com
https://plan.jordanscales.com/                    the live plan (plain text for curl)
https://plan.jordanscales.com/archive             this year as a `cal -y` calendar
https://plan.jordanscales.com/archive/2026        any year (< and > move between years)
https://plan.jordanscales.com/archive/2026/12/01  the plan as of 23:59 that day (New York)
https://plan.jordanscales.com/archive/2026/12/01.txt  that day's text, always text/plain
https://plan.jordanscales.com/feed.xml              RSS: the latest 30 snapshots, newest first
```

Finger also answers `plan`, `me`, and `/W plan`; anything else gets
`No such public profile.` There are no real accounts behind it.

## Write and publish

Edit `~/.plan` in Neovim and save. `~/.config/nvim/plugin/plan.lua` (managed by
chezmoi) sends it in the background on every `:w`, and shows an error if the
upload or validation fails. By hand, from anywhere:

```sh
ssh -T plan-git@hetzner < ~/.plan
```

**Every save is public immediately**, unencrypted, and archivable by anyone.
Offline saves don't publish; the next online save catches up.

Every night at 23:59 America/New_York, the server copies the live plan to that
day's archive page, whether or not it changed. Only that version is archived;
earlier saves during the day are not kept anywhere. If the server is down at
23:59, that day has no page (a late run would file it under the wrong date).

File rules: UTF-8, at most 64 KiB, not empty, no control characters other than
newline and tab, no invisible Unicode formatting characters. CRLF is normalized.

**80 columns.** Finger and every plain-text response (`/` for curl, `.txt`, and
day pages without `Accept: text/html`) wrap lines to 80 columns as they're sent
(`wrap.py`). Lines break at spaces; a word longer than a line, usually a URL,
is never cut. List items (`- `, `* `, `12. `, `[x] `, `- [ ] `, or plain
indentation) continue under their text. Lines inside ``` or ~~~ fences are left
alone. Wide characters (CJK, most emoji) count as two columns. The stored plan
and archive aren't changed. The HTML page first rejoins lines that were only broken to fit 80 columns
(`unwrap`), then wraps to the screen with CSS, using the same list rule. Neovim wraps `~/.plan` the same way as you type
(`textwidth=80`) and rewraps any line over 80 columns when you open and save
it, so what you see is what's sent.

## How it works

```text
:w ~/.plan → ssh plan-git@hetzner (forced command: publish.py, reads stdin)
  → validates, atomically replaces /srv/plan/public/plan.txt
plan-archive.timer (23:59 New York) → publish.py --archive
  → /srv/plan/public/archive/YYYY/MM/DD.txt
plan-finger.socket (TCP 79, Accept=yes, ≤64 connections)
  → one sandboxed plan-finger@ instance per connection runs server.py
kamal-proxy (HTTPS) → plan-web container runs web.py, public dir mounted read-only
```

- **One validation point.** `publish.py` is the only writer of the live file and
  refuses anything unsafe for a terminal. The archive copies that file; the
  Finger and web servers only read files (and wrap plain text to 80 columns).
- **Publishing key.** `plan-git` has no password; its root-owned
  `authorized_keys` uses `restrict` and a forced command, so the key can only
  replace the plan. Whatever command the client asks for is ignored.
- **Finger sandbox.** A dynamic non-root user with no capabilities (systemd binds
  the port), a read-only filesystem, no new sockets, a 5-second lifetime, and
  memory/task limits. Instance names contain the client address, so their
  systemd messages are suppressed: no per-client logging.
- **Web sandbox.** Read-only container as `nobody`, no capabilities, memory/PID
  limits, no request logging. Only `/` and real calendar dates map to files.
  The calendar page is built only from numbers and month names (days with a
  snapshot become links; today is highlighted in New York time and, once the
  plan has been saved that day, links to the latest plan until its 23:59
  snapshot); it never embeds plan text, and its CSP allows no scripts or external images (only its own `/favicon.png`, 🗓️ from emoji-data). For browsers (`Accept:
  text/html`), `/` wraps the HTML-escaped plan in the same page under grey lines:
  the date it was last saved (New York), `$ finger @plan.jordanscales.com`,
  and an `# archive` link;
  everything else gets plain text. Day pages use the same layout, with the
  date (for example `# Wednesday, December 2, 2026`) in place of the finger
  command and the archive link pointing to that year.
  In HTML, `http(s)://` URLs and bare domains with a common TLD
  (`data.jordanscales.com`, linked as `https://`) become links; nothing else is
  interpreted. File-extension-like TLDs (`.md`, `.py`, `.rs` …) are left out. Pages work on phones: plan text wraps, and the calendar shows
  three months across on wide screens and two or one on narrow ones.
  Every HTML page has a description, Open Graph, and Twitter card tags for
  link previews; plan and day pages use an excerpt of their text.
- **Hostname.** The apex `jordanscales.com` is on Netlify, and DNS can't route
  by port, so `plan.jordanscales.com` is an unproxied IPv4 A record to Hetzner.
  No AAAA record. Leave the apex and other hosted services alone.
- **Code is separate from content.** Server code changes are an administrative
  deploy ([operations](docs/operations.md)); publishing never runs new code.
  This repository holds code and docs only, not the plan.

## Develop locally

Requires Python 3.10+; macOS or Linux. Production is Ubuntu Python 3.12.

```sh
python3 -m unittest discover -s tests -v
printf 'plan\r\n' | python3 server.py ~/.plan
mkdir -p /tmp/plan && python3 publish.py --public-dir /tmp/plan < ~/.plan
python3 web.py /tmp/plan 8000          # http://127.0.0.1:8000/
```

## Notes

- [Deployment, health, repair, backup, removal](docs/operations.md)
- [Journal: decisions, verification, and future ideas](docs/journal.md)
- References: [RFC 1288](https://www.rfc-editor.org/rfc/rfc1288.txt),
  [authorized_keys](https://man.openbsd.org/sshd.8#AUTHORIZED_KEYS_FILE_FORMAT),
  [systemd.socket](https://www.freedesktop.org/software/systemd/man/latest/systemd.socket.html),
  [systemd.timer](https://www.freedesktop.org/software/systemd/man/latest/systemd.timer.html)

# Implementation journal

## 2026-10-12 — first version

### Intent

Inspired by John Carmack's .plan: a small public text surface, kept deliberately
easy to write and publish. Establish the project at `/Users/jdan/Projects/plan`,
keep detailed Markdown notes, and leave room for playful features later.

### Decisions

1. One `plan.txt` source file, not a CMS or daily-post build system.
2. Private Git history; explicit push to main publishes current text.
3. Direct Git-over-SSH to existing Hetzner; GitHub/CI is not required.
4. Separate content publication from executable deployment.
5. A dedicated small Python server rather than the operating system's fingerd.
6. Initially use `plan.jordanscales.com` because the apex is Netlify-hosted.
7. Preferred query: `finger @plan.jordanscales.com`, avoiding the awkward
   repeated `plan@plan`. `plan` and `me` remain optional named aliases.
8. No HTTP/HTTPS endpoint in this first version. Adding one later should reuse
   the same published text rather than create a second writing workflow.
9. Initial public content is a clearly marked placeholder, not invented personal
   projects or statements attributed to Jordan.

### Verification

Deployment and public checks completed successfully; results are recorded below.
The test suite covers text validation, malformed and forwarded requests, blank
and named requests, connection close/timeout/concurrency bounds, content refresh,
atomic publication, private-repository Git hooks, rejected invalid pushes,
rejected branch deletion, rejected symlinks, and not executing pushed code.

### Possible later additions (not commitments)

- Mirror current text over HTTPS / a terminal-friendly web page.
- A Raycast "edit plan" or "publish plan" command.
- A private offsite Git mirror.
- A public archive with an explicit opt-in policy separate from private history.
- ASCII art, project links, or an intentionally tiny "now" header.
- A dedicated publishing SSH key, separate from administrative access.
- Per-address connection limits if observed traffic warrants them.

Keep the public text pleasant and the publishing workflow boring.

### Deployment result

- Created the local repository at `/Users/jdan/Projects/plan`, branch `main`.
- Installed the reviewed server and publisher under `/opt/plan` on Hetzner.
- Enabled `plan-finger.service`; runs as a dynamic non-root user on IPv4 TCP 79.
- Created private `/srv/plan/repo.git` and restricted `plan-git` SSH access.
- Configured local `publish` remote and tracking, so plain `git push` works.
- Published the placeholder through the real SSH/Git hook pipeline.
- Added only Netlify A record `plan.jordanscales.com -> 204.168.228.117`, TTL
  3600, record ID `6accdab206114af3458ad0d9`.
- Compared all 76 pre-existing DNS records after the change: all unchanged.
- DNS resolved correctly through public resolvers and the native Finger client.
- External TCP tests from the Mac confirmed blank, `plan`, and `/W me` queries
  return the intended text with CRLF line endings and connection closure.
- External `root` query returned no account details; forwarding was denied.
- Attempting `id` over the publishing SSH account was denied. Git fetch worked.
- Main website remained on Netlify and returned HTTP 200.
- 26 automated tests passed locally (Python 3.14) and on Ubuntu (Python 3.12).
- Added a normalization-size boundary test during review: a final newline cannot
  make a supposedly valid published file exceed the server's read limit.
- Server code was deliberately redeployed after that fix. Content pushes remain
  independent of code deployment and do not restart the service.
- No packages installed on the server, no other services changed, no firewall
  changes, no apex DNS changes, no GitHub repository, and no HTTPS mirror yet.

The public content is still just `Jordan Scales` and `No plan published yet.`.
Jordan can now replace that file and publish an actual first plan at will.

## 2026-10-12 — private GitHub repository

At Jordan's request, added a private offsite repository at
`https://github.com/jdan/plan`, configured locally as `origin`. Pushed main and
its existing project history. Updated the README and operational notes.

The `publish` remote, main's tracking branch, and `remote.pushDefault=publish`
are unchanged: a plain push still publishes to Hetzner. GitHub synchronization
is explicit with `git push origin main`; it does not publish or deploy code.
No GitHub Actions workflows, production secrets, or public repository were added.

## 2026-12-01 — simplification

After a code review, removed redundant layers while keeping the security model.

- Validation lives only in `publish.py` (`content.py` removed). The server no
  longer re-validates on every request; `publish.py` is the file's only writer.
- `committed_plan()` is one `git cat-file blob` instead of four git calls. It
  rejects trees and submodules. Symlinks are now published as their target-path
  text (never followed) instead of rejected; that check guarded nothing.
- Replaced the asyncio server with systemd socket activation: `plan-finger.socket`
  (`Accept=yes`, `MaxConnections=64`) and `plan-finger@.service`
  (`RuntimeMaxSec=5`, no capabilities). `server.py` reads one line from stdin and
  writes the plan. Malformed and forwarded queries now get the same
  `No such public profile.` reply instead of separate messages.
- Merged `docs/writing.md` and `docs/architecture.md` into the README.

### Verification

- 22 local tests pass (Python 3.14, macOS), including server stdin/stdout runs.
- `systemd-analyze verify` passes for both new units on the Hetzner host
  (systemd 255), run from a temporary directory without installing them.

### Deployment result

- Deployed 2026-12-02 02:29 UTC with `deploy/install.sh`; it disabled and removed
  the old `plan-finger.service` and `/opt/plan/content.py`. Brief switchover gap.
- External checks from the Mac: `finger @plan.jordanscales.com` and `/W me`
  return the plan with CRLF endings (~0.5 s round trip); `root` and
  `plan@localhost` return `No such public profile.`; an idle connection is
  closed after 5 s.
- Found after the first deploy: socket-activated instance names contain the
  client IP and port, and systemd logged every connection start and stop with
  them. That broke the "no per-client logging" design. Added `LogLevelMax=err`
  (server errors are written with a `<3>` prefix so they still log) and
  `CollectMode=inactive-or-failed`, then redeployed at 02:30 UTC. After that,
  normal and timed-out connections left zero journal lines and no units.
- Not exercised in production: the "Plan temporarily unavailable" error path
  (covered by local tests only).

## 2026-12-02 — ~/.plan, publish on save, daily web archive

Jordan's requirements: `finger @plan.jordanscales.com` shows `~/.plan` from the
Mac, synced by Neovim on save; no extra Finger names needed; a small web page at
`https://plan.jordanscales.com/archive/2026/12/01` shows that date's plan;
snapshot at 23:59 New York time on the server for now (maybe Git later).

### Decisions

1. Publish over `ssh plan-git@hetzner` with the text on stdin, not rsync. The
   forced command validates before replacing the live file, so a rejected save
   reports the error in Neovim instead of failing silently after upload.
2. Publish on save via a background Neovim autocmd, reversing the earlier "no
   publish-on-save" rule at Jordan's request. Every save is live immediately.
3. Retire Git push-to-publish: hooks, the Git-only access script, and
   `/srv/plan/repo.git` (backed up to `/root` first; its main matched local
   `5753916`, a pre-rewrite ID; see 2026-12-10). The plan is no longer in this repository. A future Git workflow
   can pipe the file to the same publisher from a hook.
4. Archive every day at 23:59 America/New_York, even if unchanged, so every
   date has a page. `AccuracySec=1s` because the default 1-minute accuracy could
   run after midnight and file it under the next day. No catch-up runs.
5. Web: one stdlib `web.py` in a `python:3.12-alpine` container behind the
   existing kamal-proxy, like the host's other sites. `/` is the live plan;
   only real dates map to archive files; today 404s until 23:59.
6. Finger is unchanged.

### Future ideas (not implemented)

- Moving snapshots to Git commits pushed from the Mac.

### Deployment result

- Deployed 2026-12-02 21:49 UTC. `/srv/plan/repo.git` backed up to
  `/root/plan-repo-backup-20261202214925.tar.gz` and removed.
- Seeded `~/.plan` from the live text. Jordan edited it within the minute; the
  first manual publish test then published that edit (unintended by the agent,
  reported to Jordan immediately).
- Publishing: a valid file returns 0; escape codes and empty input are rejected
  with the error on stderr and the live plan unchanged; a requested remote
  command (`cat /etc/passwd`) is ignored and treated as empty input.
- HTTPS: `/` returns the live plan as `text/plain; charset=utf-8` with a valid
  kamal-proxy certificate; HTTP redirects to HTTPS; `/archive/2026/12/01` (before
  the archive existed), `/archive/2026/02/30`, `/archive/../etc/passwd`, and
  `/plan.txt` return 404.
- Finger and web output match `~/.plan` byte for byte.
- `plan-archive.timer` next run: 2026-12-03 04:59 UTC (23:59 EST). **Not yet
  observed running in production**; the archive code is covered by local tests.
  Check `/archive/2026/12/02` after it runs.
- Neovim 0.11.6 with LazyVim loads `plugin/plan.lua`; with a fake `ssh` it sent
  identical bytes and showed both the success and failure notifications.
- 21 local tests pass.

### First snapshot

- `plan-archive.timer` ran at 2026-12-03 04:59:00 UTC and wrote
  `archive/2026/12/02.txt` (214 bytes). Verified from the journal and file list.

## 2026-12-03 — archive calendar

At Jordan's request, `/archive` shows the current New York year in the
`cal -y` layout (Sunday first, 3 months across), and `/archive/YYYY` any year
from 0001 to 9999, with `<` and `>` links to the neighboring years. Days with a
snapshot are links to their text page; today is highlighted. The page is HTML
built only from digits and month names (no plan text, no scripts, CSP
`default-src 'none'`), with a light/dark scheme and a font that scales to fit
narrow screens. Day pages remain plain text.

## 2026-12-03 — finger hint on the live page

At Jordan's request, browsers visiting `/` get an HTML page: a grey
`# finger @plan.jordanscales.com` comment, then the HTML-escaped plan in a
`<pre>`. Requests without `text/html` in `Accept` (curl, scripts) still get the
exact plain text; responses send `Vary: Accept`.

## 2026-12-03 — day pages match the live page

Browsers visiting `/archive/YYYY/MM/DD` get the live page's layout: a grey
`# Wednesday, December 2, 2026` heading instead of the finger command (which
only shows the live plan), and a grey `# archive` link to that year's calendar.
Plain-text requests are unchanged, and a missing day is still a 404.

## 2026-12-03 — clickable URLs and mobile layout

- In the HTML pages, `http://` and `https://` URLs in the plan become links.
  Trailing punctuation and an unmatched `)` or `]` stay outside the link, so
  `(https://…/Front%20Page)` works. Other schemes are left as text; quotes and
  `<` end a URL; everything is HTML-escaped. Plain-text responses are unchanged.
- Mobile: plan text is 15–16px and wraps (`pre-wrap`, long URLs break anywhere)
  instead of overflowing. The calendar is now 12 month blocks in a CSS grid,
  three across up to 64 characters wide (the same `cal -y` look on desktop),
  two or one on narrow screens, at 13px below 480px.
- Verified with headless Chrome screenshots at 1200px and inside real 375px and
  360px iframes (Chrome's minimum window width makes plain narrow screenshots
  misleading). Not checked on a physical phone.

## 2026-12-03 — no iOS phone-number links

iOS Safari turned calendar rows into tappable phone numbers. Every HTML page now
sends `<meta name="format-detection" content="telephone=no, date=no,
address=no, email=no">`. Verified in the served HTML; not yet re-checked on an
iPhone.

## 2026-12-03 — today links to the live plan

In the calendar, today's highlighted date links to `/` (the live plan) instead
of its archive page, even after the 23:59 snapshot exists for it.

## 2026-12-03 — calendar cells for Dia

The `format-detection` meta fixed iOS Safari, but Dia still linked calendar rows
as phone numbers, so it evidently runs its own detection. Each month is now a
7-column CSS grid with every weekday name and day in its own element, so no text
node ever holds more than one number (a test checks this). It looks the same.
Copying the calendar as text no longer keeps the spaces between days. Not
checked in Dia by the agent.

## 2026-12-03 — footer wording

The calendar footer link to `/` now reads "today’s plan" instead of "live plan".

## 2026-12-03 — raw .txt day URLs

`/archive/YYYY/MM/DD.txt` always returns the snapshot as `text/plain`, whatever
the `Accept` header, with no comments or HTML. `/archive/YYYY/MM/DD` keeps the
browser page. A missing day's `.txt` is a 404.

## 2026-12-03 — RSS feed

`/feed.xml` is RSS 2.0 with the latest 30 snapshots, newest first. RSS has no
pagination (Atom's RFC 5005 paging is rarely supported by readers); readers keep
items they have already fetched, and `/archive` holds the full history. Each
item's title is the long date, its link and permalink guid are the day page,
`pubDate` is 23:59 New York time that day (EST or EDT), and the description is
the HTML-escaped plan in a `<pre>` with URLs linked. Every HTML page advertises
the feed with `<link rel="alternate" type="application/rss+xml">`. Today
appears in the feed only after its 23:59 snapshot.

## 2026-12-03 — link previews

Every HTML page now has `description`, `og:site_name`, `og:type`, `og:title`,
`og:description`, `og:url`, and `twitter:card=summary` tags. `/` and day pages
use the first ~200 characters of their text (whitespace collapsed, cut at a
word) as the description; day pages are `og:type=article` with
`article:published_time` at 23:59 New York time. Calendar pages get a short
fixed description. No preview image (the site has none). All values are
attribute-escaped. Not checked in a real preview (iMessage, Slack, etc.) yet.

## 2026-12-03 — shell prompt on the homepage

The homepage's first grey line is now `$ finger @plan.jordanscales.com`
instead of `# finger …`, so it reads as a command to type rather than a note.
Day pages keep `# <date>`; the `# archive` line is unchanged.

## 2026-12-04 — homepage date, "latest plan"

The homepage now starts with a grey `# <date>` line above the `$ finger` line.
The date is when `plan.txt` was last saved (its mtime, in New York time), not
today's date, so an unchanged plan isn't presented as today's. The calendar
footer link reads "latest plan" (was "today’s plan") for the same reason.

## 2026-12-04 — today has no link until it's archived

Today's calendar cell no longer links to `/`. Only days with a snapshot are
links, so today stays highlighted but plain until its 23:59 snapshot, then
links to its day page like any other. The footer's "latest plan" link still
goes to `/`.

Correction, same day: a plain today was wrong once Jordan had saved that
morning. Now today links to `/` (title "latest plan") if `plan.txt` was last
saved on today's New York date, and to its day page once archived; otherwise it
stays plain.

## 2026-12-05 — hanging indent for wrapped lines

On narrow screens (~39 columns on a 390px phone) the hard-wrapped plan wrapped
back to the left margin and lost its list shape. Each plan line on the web page
is now its own block `<span class="line">` with `--hang` set to its leading
whitespace plus any list marker (`- `, `* `, `+ `, `•`, `12. `; tabs count as 8;
capped at 16), and CSS hangs wrapped text under that column with `padding-left`
and a negative `text-indent`. Each span keeps its newline, so copying and
unstyled rendering are unchanged. Finger, `.txt`, and the RSS feed are
untouched. Checked in headless Chrome against the real plan at 390px (inside an
iframe, since a desktop window can't be that narrow) and 1100px.

Deployed 2026-12-05 as root. The `hetzner` SSH alias now logs in as `jdan`, so
the admin commands in operations.md use `root@hetzner`. Verified live: the page
serves the `.line` spans and CSS; Finger and plain-text curl are unchanged.

## 2026-12-06 — wrap to 80 columns

Jordan changed their mind about soft wrapping: Finger and plain text should fit an
80-column terminal. `wrap.py` (shared by `server.py` and `web.py`) wraps lines
as they're sent; the stored plan and archive are unchanged, so the HTML page
and any future change of mind are unaffected.

- 80 rather than 81: an 81-character line wraps on an 80-column terminal, and
  Neovim's `colorcolumn=81` already marked column 81 as the first one past the
  limit.
- Breaks only at spaces. A word longer than a line (a URL) stays whole and
  overflows, because a split URL can't be copied.
- Continuations hang under the text after indentation, `- * + •`, `12.`/`3)`,
  and `[x]`/`[ ]` checkboxes (capped at 16 columns). The web page's CSS hanging
  indent now uses the same rule, so checkboxes hang there too.
- ``` and ~~~ fenced blocks aren't wrapped (the live plan had one).
- Width is terminal columns: East Asian wide/fullwidth characters count as 2,
  combining marks and ZWJ/VS16 as 0.
- Finger runs as `python3 -I`, which leaves the script's directory off
  `sys.path`, so `server.py` and `web.py` add their own directory to import
  `wrap.py`. The installer installs it, and `plan-web.sh` mounts it read-only
  into the container next to `web.py`.

Neovim (`plan.lua`, chezmoi): `textwidth=80`, `formatoptions=tqn`, and a
`formatlistpat` matching the same markers, so typing wraps like the server.
LazyVim sets `formatexpr` to its formatter, which made `gq` ignore
`textwidth`; it's cleared for `~/.plan`. Checked in headless Neovim with `HOME`
pointed at a scratch `.plan` (never saved): typed and `gq`-wrapped lines matched
`wrap.py` byte for byte, and a fenced code line was left alone by `gq` only
because it wasn't selected. Typing inside a fence in Neovim does still wrap
at 80.

Follow-up, same day: Jordan reported that Neovim "doesn't seem to wrap". The
settings were loading, but `textwidth` only wraps where the cursor passes column
80 while typing, so existing long lines (146 and 88 columns) and edits in the
middle of a line stayed long. One Neovim session had also had `~/.plan` open
since Dec 3, before the settings existed. `plan.lua` now also rewraps on
`BufWritePre`: each line over 80 display columns outside ``` / ~~~ fences gets
`gqq` (one line at a time, so nothing is joined). Checked on a scratch copy of
the plan by firing only `BufWritePre` (no write, no publish): the result equals
`wrap.py`'s output exactly.

Second follow-up: still "not working" after reopening. The file hadn't been
saved since the change, so the save-time rewrap had never run; reopening showed
the same long lines. `plan.lua` now runs the same rewrap on `BufReadPost` too,
then clears `modified` (only wrapping differs from disk, and the server wraps
identically), so `:q` doesn't complain and any save writes the wrapped text.
Checked headless on a scratch copy: longest line 80, buffer unmodified, `:qa`
exits cleanly, file untouched.

## 2026-12-06 — foldable / tablet widths

Jordan saw the page "zoomed in" with a huge font on an unfolded foldable iPhone.
Two changes, both CSS only:

- `text-size-adjust: 100%` (and `-webkit-`), so iOS Safari doesn't inflate
  text on wider layouts. This is the likely cause of the huge font; it can't be
  reproduced in desktop Chrome and hasn't been checked on the device yet.
- Above 30rem, `.plan` font size is `clamp(13px, (100vw - 2rem) / 49, 16px)`,
  so the now hard-wrapped 80-column lines fit without wrapping a second time
  (80ch ≈ 48.2em in ui-monospace/Menlo). Phones (≤ 30rem) keep 15px and soft
  wrap with the hanging indent.

Measured in headless Chrome with the plan wrapped by `wrap.py`: no 80-column
line rewraps at 660, 700, 744, 820 or 1024px (fonts 13, 13.6, 14.5, 16, 16px);
600px still rewraps some lines at the 13px floor; no horizontal overflow at any
width; 375px unchanged at 15px.

## 2026-12-07 — bare domains become links

`linkify` now also links bare domains such as `data.jordanscales.com` or
`github.com/jdan/plan`, with `https://` as the href (and still only http(s)
hrefs). Python's stdlib has no public-suffix list, so domains must end in a
curated list of common TLDs (`TLDS` in web.py). TLDs that double as file
extensions (`.md`, `.py`, `.rs`, `.sh`, `.pl`, `.js` …) are deliberately absent
so `README.md` and `main.py` stay text. A domain right after `@`, `/`, `.`, `:`
or a word character isn't linked (emails, paths, `ftp://`), nor one followed
by `.word` (`foo.com.txt`). Same trailing-punctuation trimming as URLs.
Applies to the HTML pages and the RSS descriptions.

The calendar footer now reads `$ finger @plan.jordanscales.com`, matching the
homepage's prompt line, in the same grey (`.comment`) as the plan pages.

## 2026-12-07 — 🗓️ favicon

Every HTML page has `<link rel="icon">` pointing to an inline SVG data URI that
draws 🗓️ as text, so each device shows its own emoji font and there's no file
or route to serve. The CSP gained exactly `img-src data:`; everything else is
still `default-src 'none'` (no scripts, external images, fonts or frames), so
the page still can't make a visitor's browser contact anything else. Checked in
headless Chrome: the icon renders at 64px and 16px.

Same day, replaced: Jordan wanted a PNG from emoji-data instead of the SVG (which
draws the device's font, varies by platform, and may not show in Safari).
`favicon.png` is `img/apple/64/1f5d3-fe0f.png` from `emoji-datasource-apple`
7.0.2 (the same package Jordan's notes site uses), served at `/favicon.png` and
`/favicon.ico` (browsers ask for the latter on their own). It's installed in
`/opt/plan` and mounted read-only next to `web.py`; if it's missing, both paths
404. Served rather than inlined because base64 would add ~7 KB to every page.
The CSP is now `img-src 'self'` instead of `data:`: still no external images.

## 2026-12-07 — unwrap for the web page

Once Neovim saved the plan hard-wrapped at 80 columns, phones (about 40
columns) wrapped every line again, leaving stubs like "Bullets" or "a" on their
own lines. The HTML page now runs `wrap.unwrap` first: a line is joined to the
one above only if that break was forced (its first word wouldn't have fit
within 80 columns on the line above) and it continues at the hang indent
rather than starting a new item. Short lines, blank lines and fenced code are
kept, so deliberate line breaks survive. CSS then wraps to the screen with the
hanging indent. Finger, `.txt` and the RSS `<pre>` keep the 80-column text.

On the live plan, `wrap(unwrap(plan)) == plan`. Screenshots at 390px and
1000px in headless Chrome show whole paragraphs reflowing.

## 2026-12-08 — Markdown paragraph filling

Jordan found the save-time rewrap's ragged lines annoying: `gqq` on each long
line split it, but never pulled the next line up, so an edit mid-paragraph left
a short stub. They asked for Markdown rules instead. `wrap.fill` now treats a
single line break inside a paragraph or list item as a space and refills the
whole block; `wrap()` fills to 80 (Finger, `.txt`) and `unwrap()` puts each
block on one line (HTML; replaces yesterday's forced-break heuristic).

Rules: blank lines separate blocks; a list item starts one, and later lines
continue it only if indented past its marker (`- `, `12. `; a checkbox is
content, so `- [x] ` continues at 2 when typed, or 6 as filled). Headings,
`|` rows, fences, and 4-space indented code (when not continuing a block) stay
line for line; a trailing two spaces or `\` is a hard break.

That continuation rule is stricter than CommonMark's lazy continuation on
purpose. The Dec 4 snapshot, written as nested bullets, has a note
(`  Solutions:`) under a sub-item (`  - with a language…`); CommonMark would
join them. Compared with the previous wrapping on every snapshot: Dec 2, 3, 5
unchanged; Dec 4 joins one continuation line ("…iphone duo) Super pleasant…",
which is lined up under its item); Dec 6 and 7 only refill more evenly.

Neovim now pipes the buffer through `python3 -I -B ~/Projects/plan/wrap.py` on
`BufReadPost` (then clears `modified`) and `BufWritePre`, applying only the
changed hunks (`vim.diff` indices) so the cursor and undo stay sensible. If the
script fails it warns and leaves the text alone. Checked headless with a scratch
`HOME` (never written): opening a ragged paragraph refilled it, unmodified;
after appending words, `BufWritePre` produced text that `wrap()` leaves
unchanged; a typed `  into it` under `- [x]` joins its item.

## 2026-12-10 — MIT license, public repository

Added an MIT `LICENSE` (excluding `favicon.png`, Apple's emoji image via
emoji-data) and made `github.com/jdan/plan` public. Before that, the whole
history was scanned for keys, tokens and passwords (none; only test fixtures
and docs matched). 29 early commits had Jordan's personal email as author and
committer, so the history was rewritten (`git filter-branch --env-filter`,
emails only) to the GitHub noreply address and force-pushed. Trees and dates
are unchanged (HEAD's tree hash matched before and after), but every commit ID
changed: IDs mentioned in older entries (e.g. `5753916`) no longer exist here.
Visible now, and fine: the Hetzner IP (public via DNS), the server layout, the
`plan-git` forced-command account, and the first plan from October.

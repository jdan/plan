#!/usr/bin/env python3
"""Serve the live plan at /, a `cal -y` style year at /archive[/YYYY], and daily
snapshots at /archive/YYYY/MM/DD. Plans are HTML for browsers, plain text otherwise;
/archive/YYYY/MM/DD.txt is always plain text. Plain text is wrapped to 80 columns
(wrap.py); the files themselves are left as written.

Runs in the plan-web container behind kamal-proxy, which terminates TLS.
Locally: python3 web.py /path/to/public-dir 8000
"""

import calendar
import datetime
from email.utils import format_datetime
import html
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import re
import sys
from xml.sax.saxutils import escape as xml_escape
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parent))  # python -I leaves it out
from wrap import hang, unwrap, wrap  # noqa: E402

TIMEZONE = ZoneInfo("America/New_York")
YEAR = re.compile(r"/archive(?:/(\d{4}))?/?")
DAY = re.compile(r"/archive/(\d{4})/(\d{2})/(\d{2})(/|\.txt)?")
TEXT = "text/plain; charset=utf-8"
HTML = "text/html; charset=utf-8"
RSS = "application/rss+xml; charset=utf-8"
SITE = "https://plan.jordanscales.com"
FEED_ITEMS = 30
NOT_FOUND = (404, TEXT, b"Not found.\n")
PNG = "image/png"
# 🗓️ from emoji-data (emoji-datasource-apple 7.0.2, img/apple/64/1f5d3-fe0f.png),
# installed next to this file. Served at /favicon.png and /favicon.ico.
try:
    FAVICON = Path(__file__).with_name("favicon.png").read_bytes()
except OSError:
    FAVICON = b""
CSP = "default-src 'none'; style-src 'unsafe-inline'; img-src 'self'"

# Common top-level domains for bare links like data.jordanscales.com. Not every
# TLD: .md .py .rs .sh .pl .js etc. would turn README.md or main.py into links.
TLDS = ("com org net edu gov mil int io dev app ai co me xyz cool page site blog info "
        "tv fm gg ly so to social fyi lol wtf zone club art news tech design studio "
        "uk us ca de fr nl jp eu au nz ch se no fi dk ie es it be at kr")
# An http(s) URL, or a bare domain (not part of an email, path or longer name)
# with an optional path.
URL = re.compile(r"https?://[^\s<>\"']+"
                 r"|(?<![\w@./:-])(?:[a-z0-9](?:[a-z0-9-]*[a-z0-9])?\.)+"
                 rf"(?:{'|'.join(sorted(TLDS.split(), key=len, reverse=True))})"
                 r"(?![\w-]|\.\w)(?:[/?#][^\s<>\"']*)?", re.IGNORECASE)

PAGE = """<!doctype html>
<html lang="en">
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="format-detection" content="telephone=no, date=no, address=no, email=no">
<title>{title}</title>
<link rel="icon" type="image/png" sizes="64x64" href="/favicon.png">
<link rel="alternate" type="application/rss+xml" title="plan" href="/feed.xml">
{meta}
<style>
:root {{ -webkit-text-size-adjust: 100%; text-size-adjust: 100%; color-scheme: light dark; --fg: #222; --bg: #fff; --dim: #888; --link: #0645ad; }}
@media (prefers-color-scheme: dark) {{ :root {{ --fg: #ddd; --bg: #111; --dim: #777; --link: #8ab4f8; }} }}
body {{ margin: 2rem 1rem; color: var(--fg); background: var(--bg);
       font: 16px/1.45 ui-monospace, Menlo, Consolas, monospace; }}
pre {{ font: inherit; margin: 0; }}
a {{ color: var(--link); }}
.plan {{ max-width: 80ch; margin: 0 auto; white-space: pre-wrap; overflow-wrap: anywhere; }}
.line {{ display: block; padding-left: calc(var(--hang, 0) * 1ch); text-indent: calc(var(--hang, 0) * -1ch); }}
.comment, .comment a {{ color: var(--dim); }}
.year {{ width: min(64ch, 100%); margin: 0 auto; }}
.nav {{ text-align: center; margin-bottom: 1.45em; }}
.nav a, .month a {{ font-weight: bold; }}
.month {{ width: 20ch; }}
.name {{ text-align: center; }}
.days {{ display: grid; grid-template-columns: repeat(7, 2ch); column-gap: 1ch; grid-auto-rows: 1.45em; justify-items: end; }}
.months {{ display: grid; grid-template-columns: repeat(auto-fill, 20ch); gap: 1.45em 2ch; justify-content: center; }}
.today {{ background: var(--fg); color: var(--bg); }}
.today a {{ color: inherit; }}
.foot {{ display: flex; flex-wrap: wrap; justify-content: space-between; gap: 0 2ch; margin-top: 1.45em; }}
@media (max-width: 30rem) {{ body {{ font-size: 15px; }} .year {{ font-size: 13px; }} }}
@media (min-width: 30.01rem) {{ .plan {{ font-size: clamp(13px, (100vw - 2rem) / 49, 16px); }} }}
</style>
{body}
</html>
"""


def day_file(root: Path, day: datetime.date) -> Path:
    return root / "archive" / f"{day:%Y}" / f"{day:%m}" / f"{day:%d}.txt"


def archived_days(root: Path, year: int) -> set[datetime.date]:
    days = set()
    for file in (root / "archive" / f"{year:04}").glob("[01][0-9]/[0-3][0-9].txt"):
        try:
            days.add(datetime.date(year, int(file.parent.name), int(file.stem)))
        except ValueError:
            pass
    return days


def render_month(year: int, month: int, archived: set[datetime.date], today: datetime.date,
                 saved_today: bool = False) -> str:
    """One month laid out like `cal`: a 7-column grid, Sunday first, always 6
    weeks tall. Each day is its own grid cell, so no browser's phone-number
    detection ever sees a run of digits."""

    def cell(day: datetime.date) -> str:
        if day.month != month:
            return "<span></span>"
        number = str(day.day)
        if day in archived:  # days with a snapshot link to it, today included
            number = f'<a href="/archive/{day:%Y/%m/%d}">{number}</a>'
        elif day == today and saved_today:  # saved today, not yet archived: the live plan
            number = f'<a href="/" title="latest plan">{number}</a>'
        return f'<span class="today">{number}</span>' if day == today else f"<span>{number}</span>"

    weeks = calendar.Calendar(firstweekday=6).monthdatescalendar(year, month)
    cells = [f"<span>{name}</span>" for name in ("Su", "Mo", "Tu", "We", "Th", "Fr", "Sa")]
    cells += [cell(day) for week in weeks for day in week]
    cells += ["<span></span>"] * (7 * 7 - len(cells))
    return (f'<div class="month"><div class="name">{calendar.month_name[month]}</div>'
            f'<div class="days">{"".join(cells)}</div></div>')


def render_year(year: int, archived: set[datetime.date], today: datetime.date,
                saved_today: bool = False) -> str:
    """A `cal -y` year: 3 months across on wide screens, fewer on narrow ones.
    Every character comes from numbers and month names; no file content."""
    previous = f'<a href="/archive/{year - 1}" title="{year - 1}">&lt;</a>' if year > 1 else " "
    following = f'<a href="/archive/{year + 1}" title="{year + 1}">&gt;</a>' if year < 9999 else " "
    months = "\n".join(render_month(year, month, archived, today, saved_today) for month in range(1, 13))
    return (f'<main class="year">\n<pre class="nav">{previous}  {year:04}  {following}</pre>\n'
            f'<div class="months">\n{months}\n</div>\n'
            '<div class="foot"><a href="/">latest plan</a><span class="comment">$ finger @plan.jordanscales.com</span></div>\n'
            "</main>")


def linkify(text: str) -> str:
    """HTML-escape plain text, turning http(s) URLs and bare domains (linked
    as https://) into links. Trailing punctuation and an unmatched closing
    bracket stay outside the link."""
    out, last = [], 0
    for match in URL.finditer(text):
        url = match.group()
        while url and (url[-1] in ".,;:!?" or (url[-1] == ")" and url.count(")") > url.count("("))
                       or (url[-1] == "]" and url.count("]") > url.count("["))):
            url = url[:-1]
        if url.endswith("://"):  # nothing left after trimming
            continue
        start = match.start()
        href = url if re.match(r"https?://", url, re.IGNORECASE) else "https://" + url
        out.append(html.escape(text[last:start], quote=False))
        out.append(f'<a href="{html.escape(href)}">{html.escape(url, quote=False)}</a>')
        last = start + len(url)
    out.append(html.escape(text[last:], quote=False))
    return "".join(out)


def render_plan(text: str, heading: str, archive: str = "/archive") -> str:
    """The plan under grey lines. `heading` is whole lines (each with its own
    `$ ` or `# ` prefix) and must already be safe HTML."""
    comments = f'<span class="comment">{heading}\n# <a href="{archive}">archive</a></span>'
    # Rejoin lines broken only to fit 80 columns; CSS wraps them to the screen.
    lines = "".join(render_line(line) for line in unwrap(text.rstrip("\n")).split("\n"))
    return f'<pre class="plan">\n{comments}\n\n{lines}</pre>'


def render_line(line: str) -> str:
    """One plan line as a block with a hanging indent, so when a narrow screen
    wraps it, the rest lines up under its text instead of the left margin.
    The newline stays inside, so copied text and unstyled pages are unchanged."""
    indent = hang(line)
    style = f' style="--hang:{indent}"' if indent else ""
    return f'<span class="line"{style}>{linkify(line)}\n</span>'


def excerpt(text: str, limit: int = 200) -> str:
    """The plan as one line for link previews, cut at a word boundary."""
    flat = " ".join(text.split())
    return flat if len(flat) <= limit else flat[:limit - 1].rsplit(" ", 1)[0] + "…"


def meta_tags(title: str, description: str, path: str, og_type: str = "website", published: str = "") -> str:
    """Description, Open Graph, and Twitter card tags. Every value is escaped."""
    tags = [("name", "description", description),
            ("property", "og:site_name", "plan.jordanscales.com"),
            ("property", "og:type", og_type),
            ("property", "og:title", title),
            ("property", "og:description", description),
            ("property", "og:url", SITE + path),
            ("name", "twitter:card", "summary")]
    if published:
        tags.append(("property", "article:published_time", published))
    return "\n".join(f'<meta {kind}="{key}" content="{html.escape(value)}">' for kind, key, value in tags)


def plan_page(file: Path, *, title: str, heading: str, archive: str, path: str, og_title: str,
              og_type: str = "website", published: str = "") -> tuple[int, str, bytes]:
    try:
        text = file.read_bytes().decode("utf-8")
    except (OSError, UnicodeError):
        return NOT_FOUND
    meta = meta_tags(og_title, excerpt(text), path, og_type, published)
    return 200, HTML, PAGE.format(title=title, meta=meta, body=render_plan(text, heading, archive)).encode()


def all_archived_days(root: Path) -> list[datetime.date]:
    """Every snapshot date, newest first."""
    days = []
    for year in (root / "archive").glob("[0-9][0-9][0-9][0-9]"):
        days += archived_days(root, int(year.name))
    return sorted(days, reverse=True)


def snapshot_moment(day: datetime.date) -> datetime.datetime:
    """When a day's snapshot is taken: 23:59 New York time."""
    return datetime.datetime.combine(day, datetime.time(23, 59), TIMEZONE)


def long_date(day: datetime.date) -> str:
    return f"{day:%A, %B} {day.day}, {day:%Y}"


def render_feed(root: Path) -> bytes:
    """RSS 2.0: the latest FEED_ITEMS snapshots, newest first. RSS has no
    pagination; readers keep what they have seen, and /archive has the rest."""
    days = all_archived_days(root)[:FEED_ITEMS]
    items = []
    for day in days:
        try:
            text = day_file(root, day).read_bytes().decode("utf-8")
        except (OSError, UnicodeError):
            continue
        url = f"{SITE}/archive/{day:%Y/%m/%d}"
        body = f"<pre>{linkify(text.rstrip(chr(10)))}</pre>"
        items.append(
            "<item>"
            f"<title>{xml_escape(long_date(day))}</title>"
            f"<link>{url}</link><guid isPermaLink=\"true\">{url}</guid>"
            f"<pubDate>{format_datetime(snapshot_moment(day))}</pubDate>"
            f"<description>{xml_escape(body)}</description>"
            "</item>")
    newest = f"<lastBuildDate>{format_datetime(snapshot_moment(days[0]))}</lastBuildDate>" if days else ""
    return ('<?xml version="1.0" encoding="utf-8"?>\n'
            '<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom"><channel>'
            "<title>plan</title>"
            f"<link>{SITE}/</link>"
            "<description>Daily snapshots of finger @plan.jordanscales.com, taken at 23:59 New York time.</description>"
            f'<atom:link href="{SITE}/feed.xml" rel="self" type="application/rss+xml"/>'
            + newest
            + "".join(items) +
            "</channel></rss>\n").encode()


def saved_date(file: Path) -> datetime.date | None:
    """The New York date the live plan was last saved (published), if it exists."""
    try:
        return datetime.datetime.fromtimestamp(file.stat().st_mtime, TIMEZONE).date()
    except OSError:
        return None


def route(root: Path, path: str, today: datetime.date | None = None, accept: str = "") -> tuple[int, str, bytes]:
    path = path.split("?", 1)[0]
    if path == "/feed.xml":
        return 200, RSS, render_feed(root)
    if path in ("/favicon.png", "/favicon.ico"):
        return (200, PNG, FAVICON) if FAVICON else NOT_FOUND
    if path == "/":
        file = root / "plan.txt"
        if "text/html" in accept:
            if (saved := saved_date(file)) is None:
                return NOT_FOUND
            heading = f"# {long_date(saved)}\n$ finger @plan.jordanscales.com"
            return plan_page(file, title="plan", heading=heading, archive="/archive",
                             path="/", og_title="plan")
    elif match := YEAR.fullmatch(path):
        today = today or datetime.datetime.now(TIMEZONE).date()
        year = int(match.group(1) or today.year)
        if year < 1:
            return NOT_FOUND
        meta = meta_tags(f"plan · {year:04}", f"Daily snapshots of finger @plan.jordanscales.com in {year:04}.",
                         path.rstrip("/") or "/archive")
        page = PAGE.format(title=f"plan · {year:04}", meta=meta,
                           body=render_year(year, archived_days(root, year), today,
                                            saved_date(root / "plan.txt") == today))
        return 200, HTML, page.encode()
    elif match := DAY.fullmatch(path):
        try:
            day = datetime.date(*map(int, match.group(1, 2, 3)))
        except ValueError:
            return NOT_FOUND
        file = day_file(root, day)
        if "text/html" in accept and match.group(4) != ".txt":  # .txt is always plain text
            return plan_page(file, title=f"plan · {day:%Y-%m-%d}", heading=f"# {long_date(day)}",
                             archive=f"/archive/{day:%Y}", path=f"/archive/{day:%Y/%m/%d}",
                             og_title=long_date(day), og_type="article",
                             published=snapshot_moment(day).isoformat())
    else:
        return NOT_FOUND
    try:
        return 200, TEXT, wrap(file.read_bytes().decode("utf-8", "replace")).encode()
    except OSError:  # no snapshot that day
        return NOT_FOUND


def make_server(root: Path, host: str, port: int) -> ThreadingHTTPServer:
    class Handler(BaseHTTPRequestHandler):
        server_version = "plan"
        sys_version = ""

        def do_GET(self):
            self.respond(body=True)

        def do_HEAD(self):
            self.respond(body=False)

        def respond(self, body: bool):
            status, content_type, data = route(root, self.path, accept=self.headers.get("Accept", ""))
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Content-Security-Policy", CSP)
            self.send_header("Cache-Control", "public, max-age=60")
            self.send_header("Vary", "Accept")
            self.end_headers()
            if body:
                self.wfile.write(data)

        def log_message(self, *args):
            pass  # no per-client logging

    return ThreadingHTTPServer((host, port), Handler)


if __name__ == "__main__":
    root = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("/data")
    port = int(sys.argv[2]) if len(sys.argv) > 2 else 8000
    make_server(root, "0.0.0.0", port).serve_forever()

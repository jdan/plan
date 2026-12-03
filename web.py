#!/usr/bin/env python3
"""Serve the live plan at /, a `cal -y` style year at /archive[/YYYY], and daily
snapshots at /archive/YYYY/MM/DD. Plans are HTML for browsers, plain text otherwise.

Runs in the plan-web container behind kamal-proxy, which terminates TLS.
Locally: python3 web.py /path/to/public-dir 8000
"""

import calendar
import datetime
import html
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import re
import sys
from zoneinfo import ZoneInfo

TIMEZONE = ZoneInfo("America/New_York")
YEAR = re.compile(r"/archive(?:/(\d{4}))?/?")
DAY = re.compile(r"/archive/(\d{4})/(\d{2})/(\d{2})/?")
TEXT = "text/plain; charset=utf-8"
HTML = "text/html; charset=utf-8"
NOT_FOUND = (404, TEXT, b"Not found.\n")

PAGE = """<!doctype html>
<html lang="en">
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}</title>
<style>
:root {{ color-scheme: light dark; --fg: #222; --bg: #fff; --dim: #888; --link: #0645ad; }}
@media (prefers-color-scheme: dark) {{ :root {{ --fg: #ddd; --bg: #111; --dim: #777; --link: #8ab4f8; }} }}
body {{ margin: 2rem 1rem; color: var(--fg); background: var(--bg); }}
pre {{ font: clamp(9px, 2.3vw, 16px)/1.4 ui-monospace, Menlo, Consolas, monospace; margin: 0 auto; width: fit-content; }}
a {{ color: var(--link); font-weight: bold; }}
.today {{ background: var(--fg); color: var(--bg); }}
.today a {{ color: inherit; }}
.comment {{ color: var(--dim); }}
.comment a {{ color: inherit; font-weight: normal; }}
</style>
<pre>
{body}
</pre>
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


def render_year(year: int, archived: set[datetime.date], today: datetime.date) -> str:
    """A `cal -y` layout: 3 months across, 20 columns each, Sunday first.
    Every character comes from numbers and month names; no file content."""

    def cell(day: datetime.date | None) -> str:
        if day is None:
            return "  "
        pad, number = (" " if day.day < 10 else ""), str(day.day)
        if day in archived:
            number = f'<a href="/archive/{day:%Y/%m/%d}">{number}</a>'
        if day == today:
            number = f'<span class="today">{number}</span>'
        return pad + number

    months = []
    for month in range(1, 13):
        weeks = calendar.Calendar(firstweekday=6).monthdatescalendar(year, month)
        lines = [calendar.month_name[month].center(20).rstrip().ljust(20), "Su Mo Tu We Th Fr Sa"]
        for week in weeks:
            lines.append(" ".join(cell(d if d.month == month else None) for d in week))
        lines += [" " * 20] * (8 - len(lines))  # every month is 6 weeks tall
        months.append(lines)

    previous = f'<a href="/archive/{year - 1}" title="{year - 1}">&lt;</a>' if year > 1 else " "
    following = f'<a href="/archive/{year + 1}" title="{year + 1}">&gt;</a>' if year < 9999 else " "
    width = 3 * 20 + 2 * 2
    header = " " * ((width - len("<  0000  >")) // 2) + f"{previous}  {year:04}  {following}"
    rows = [header, ""]
    for first in range(0, 12, 3):
        rows += ["  ".join(parts).rstrip() for parts in zip(*months[first:first + 3])]
        rows.append("")
    finger = "finger @plan.jordanscales.com"
    rows.append('<a href="/">live plan</a>' + " " * (width - len("live plan") - len(finger)) + finger)
    return "\n".join(rows)


def render_plan(text: str, heading: str, archive: str = "/archive") -> str:
    """The plan under two grey comment lines. `heading` must already be safe HTML."""
    comments = f'<span class="comment"># {heading}\n# <a href="{archive}">archive</a></span>'
    return comments + "\n\n" + html.escape(text.rstrip("\n"), quote=False)


def plan_page(file: Path, title: str, heading: str, archive: str = "/archive") -> tuple[int, str, bytes]:
    try:
        text = file.read_bytes().decode("utf-8")
    except (OSError, UnicodeError):
        return NOT_FOUND
    return 200, HTML, PAGE.format(title=title, body=render_plan(text, heading, archive)).encode()


def route(root: Path, path: str, today: datetime.date | None = None, accept: str = "") -> tuple[int, str, bytes]:
    path = path.split("?", 1)[0]
    if path == "/":
        file = root / "plan.txt"
        if "text/html" in accept:
            return plan_page(file, "plan", "finger @plan.jordanscales.com")
    elif match := YEAR.fullmatch(path):
        today = today or datetime.datetime.now(TIMEZONE).date()
        year = int(match.group(1) or today.year)
        if year < 1:
            return NOT_FOUND
        page = PAGE.format(title=f"plan · {year:04}", body=render_year(year, archived_days(root, year), today))
        return 200, HTML, page.encode()
    elif match := DAY.fullmatch(path):
        try:
            day = datetime.date(*map(int, match.groups()))
        except ValueError:
            return NOT_FOUND
        file = day_file(root, day)
        if "text/html" in accept:
            heading = f"{day:%A, %B} {day.day}, {day:%Y}"
            return plan_page(file, f"plan · {day:%Y-%m-%d}", heading, f"/archive/{day:%Y}")
    else:
        return NOT_FOUND
    try:
        return 200, TEXT, file.read_bytes()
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
            self.send_header("Content-Security-Policy", "default-src 'none'; style-src 'unsafe-inline'")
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

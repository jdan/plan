from contextlib import redirect_stderr
import datetime
import html
import io
import os
from pathlib import Path
import subprocess
import sys
import re
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET

from publish import MAX_BYTES, TIMEZONE, archive, validate
from server import response
from wrap import columns, unwrap, wrap
from web import excerpt, linkify, render_line, render_plan, make_server, render_month, render_year, route

ROOT = Path(__file__).resolve().parents[1]


class TempDir(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.public = Path(temp.name)


class ContentTests(unittest.TestCase):
    def test_plain_text(self):
        self.assertEqual(validate(b"hello\n"), b"hello\n")

    def test_unicode(self):
        self.assertEqual(validate("Café ☕".encode()), "Café ☕\n".encode())

    def test_line_endings(self):
        self.assertEqual(validate(b"one\r\ntwo\r\n\n"), b"one\ntwo\n")

    def test_controls_and_invisible_text_rejected(self):
        for text in ["\x1b[31mred", "hello\x00", "a\rb", "\x7f", "\x85", "a‮b", "a​b"]:
            with self.subTest(text=repr(text)), self.assertRaises(ValueError):
                validate(text.encode())

    def test_tabs_allowed(self):
        self.assertEqual(validate(b"a\tb"), b"a\tb\n")

    def test_empty_rejected(self):
        for data in [b"", b" \n\t"]:
            with self.assertRaises(ValueError):
                validate(data)

    def test_invalid_utf8(self):
        with self.assertRaises(UnicodeError):
            validate(b"\xff")

    def test_size_boundary_after_normalization(self):
        valid = b"a" * (MAX_BYTES - 1) + b"\n"
        self.assertEqual(validate(valid), valid)
        self.assertEqual(validate(valid[:-1]), valid)
        with self.assertRaises(ValueError):
            validate(b"a" * MAX_BYTES)


class PublishTests(TempDir):
    def publish(self, data, *args):
        return subprocess.run(
            [sys.executable, "-I", "-B", str(ROOT / "publish.py"), "--public-dir", str(self.public), *args],
            input=data, capture_output=True, timeout=10,
        )

    def test_stdin_publishes_atomically(self):
        self.assertEqual(self.publish(b"First\r\n").returncode, 0)
        self.assertEqual((self.public / "plan.txt").read_bytes(), b"First\n")
        self.assertEqual(self.publish(b"Second").returncode, 0)
        self.assertEqual((self.public / "plan.txt").read_bytes(), b"Second\n")
        self.assertEqual((self.public / "plan.txt").stat().st_mode & 0o777, 0o644)
        self.assertEqual([p.name for p in self.public.iterdir()], ["plan.txt"])

    def test_invalid_input_keeps_previous_plan(self):
        self.publish(b"Good\n")
        for data in [b"\x1b[2J", b"", b"\xff", b"a" * (10 * MAX_BYTES)]:
            with self.subTest(data=data[:8]):
                result = self.publish(data)
                self.assertEqual(result.returncode, 1)
                self.assertIn(b"Plan publication failed", result.stderr)
                self.assertEqual((self.public / "plan.txt").read_bytes(), b"Good\n")

    def test_archive_command(self):
        self.publish(b"Today\n")
        result = self.publish(b"", "--archive")
        self.assertEqual(result.returncode, 0, result.stderr)
        day = datetime.datetime.now(TIMEZONE).date()
        self.assertEqual((self.public / f"archive/{day:%Y/%m/%d}.txt").read_bytes(), b"Today\n")

    def test_archive_uses_new_york_date(self):
        (self.public / "plan.txt").write_bytes(b"Late night\n")
        # 04:30 UTC on Dec 2 is still Dec 1 in New York.
        now = datetime.datetime(2026, 12, 2, 4, 30, tzinfo=datetime.timezone.utc)
        self.assertEqual(archive(self.public, now), self.public / "archive/2026/12/01.txt")
        self.assertEqual((self.public / "archive/2026/12/01.txt").read_bytes(), b"Late night\n")

    def test_archive_without_plan_fails(self):
        self.assertEqual(self.publish(b"", "--archive").returncode, 1)


class FingerTests(TempDir):
    def setUp(self):
        super().setUp()
        self.path = self.public / "plan.txt"
        self.path.write_text("Jordan Scales\n\nTest plan.\n")
        self.expected = b"Jordan Scales\r\n\r\nTest plan.\r\n"

    def test_supported_queries(self):
        for query in [b"", b"\r\n", b"plan\r\n", b"me\r\n", b"/W plan\r\n", b"/W\r\n", b"plan\n"]:
            with self.subTest(query=query):
                self.assertEqual(response(query, self.path), self.expected)

    def test_unknown_or_forwarded_queries(self):
        for query in [b"root\r\n", b"../plan\r\n", b"plan me\r\n", b"plan@localhost\r\n", b"\xff\n", b"plan\x00\n"]:
            with self.subTest(query=query):
                self.assertEqual(response(query, self.path), b"No such public profile.\r\n")

    def test_missing_content_fails_closed(self):
        self.path.unlink()
        with redirect_stderr(io.StringIO()):
            self.assertEqual(response(b"plan\n", self.path), b"Plan temporarily unavailable.\r\n")

    def test_long_lines_wrap_at_80_columns(self):
        words = " ".join(f"word{i}" for i in range(20))
        self.path.write_text(f"- {words}\n")
        lines = response(b"\r\n", self.path).decode().split("\r\n")
        self.assertEqual(lines, ["- " + " ".join(f"word{i}" for i in range(12)),  # 75 columns; word12 would make 82
                                 "  " + " ".join(f"word{i}" for i in range(12, 20)), ""])
        self.assertEqual(self.path.read_text(), f"- {words}\n")  # the file itself is untouched

    def test_stdin_stdout(self):
        for query, expected in [(b"/W me\r\n", self.expected), (b"plan" * 1000 + b"\n", b"No such public profile.\r\n")]:
            result = subprocess.run(
                [sys.executable, "-I", "-B", str(ROOT / "server.py"), str(self.path)],
                input=query, capture_output=True, check=True, timeout=10,
            )
            self.assertEqual(result.stdout, expected)


class WebTests(TempDir):
    def setUp(self):
        super().setUp()
        (self.public / "plan.txt").write_text("Live plan\n")
        (self.public / "archive/2026/12").mkdir(parents=True)
        (self.public / "archive/2026/12/01.txt").write_text("December first ☕\n")
        (self.public / "secret.txt").write_text("not public\n")
        self.server = make_server(self.public, "127.0.0.1", 0)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.base = f"http://127.0.0.1:{self.server.server_address[1]}"

    def get(self, path):
        try:
            with urllib.request.urlopen(self.base + path, timeout=5) as reply:
                return reply.status, reply.headers["Content-Type"], reply.read()
        except urllib.error.HTTPError as error:
            with error:
                return error.code, error.headers["Content-Type"], error.read()

    def test_live_plan(self):
        self.assertEqual(self.get("/"), (200, "text/plain; charset=utf-8", b"Live plan\n"))

    def test_live_plan_for_browsers(self):
        (self.public / "plan.txt").write_text("Live <b>plan</b> & more\n")
        saved = datetime.datetime(2026, 12, 3, 23, 30, tzinfo=TIMEZONE).timestamp()  # already Dec 4 in UTC
        os.utime(self.public / "plan.txt", (saved, saved))
        request = urllib.request.Request(self.base + "/", headers={"Accept": "text/html,application/xhtml+xml,*/*;q=0.8"})
        with urllib.request.urlopen(request, timeout=5) as reply:
            self.assertEqual(reply.headers["Content-Type"], "text/html; charset=utf-8")
            self.assertEqual(reply.headers["Vary"], "Accept")
            page = reply.read().decode()
        self.assertIn('<span class="comment"># Thursday, December 3, 2026\n$ finger @plan.jordanscales.com\n# <a href="/archive">archive</a></span>\n\n<span class="line">Live &lt;b&gt;plan&lt;/b&gt; &amp; more\n</span></pre>', page)
        self.assertNotIn("<b>", page)

    def test_archived_day_for_browsers(self):
        request = urllib.request.Request(self.base + "/archive/2026/12/01", headers={"Accept": "text/html"})
        with urllib.request.urlopen(request, timeout=5) as reply:
            self.assertEqual(reply.headers["Content-Type"], "text/html; charset=utf-8")
            page = reply.read().decode()
        self.assertIn("<title>plan · 2026-12-01</title>", page)
        self.assertIn('<span class="comment"># Tuesday, December 1, 2026\n'
                      '# <a href="/archive/2026">archive</a></span>\n\n<span class="line">December first ☕\n</span></pre>', page)
        self.assertNotIn("finger @plan", page.split('<pre class="plan">')[1])

    def test_plain_text_wraps_but_files_do_not_change(self):
        long = " ".join(f"word{i}" for i in range(20)) + "\n"
        for name in ["plan.txt", "archive/2026/12/01.txt"]:
            (self.public / name).write_text(long)
        first = " ".join(f"word{i}" for i in range(13))  # exactly 80 columns
        wrapped = (first + "\n" + " ".join(f"word{i}" for i in range(13, 20)) + "\n").encode()
        for path in ["/", "/archive/2026/12/01", "/archive/2026/12/01.txt"]:
            with self.subTest(path=path):
                self.assertEqual(self.get(path), (200, "text/plain; charset=utf-8", wrapped))
        self.assertEqual((self.public / "archive/2026/12/01.txt").read_text(), long)

    def test_txt_is_always_raw_text(self):
        for accept in ["text/html", "*/*", ""]:
            with self.subTest(accept=accept):
                request = urllib.request.Request(self.base + "/archive/2026/12/01.txt", headers={"Accept": accept})
                with urllib.request.urlopen(request, timeout=5) as reply:
                    self.assertEqual(reply.headers["Content-Type"], "text/plain; charset=utf-8")
                    self.assertEqual(reply.read(), "December first ☕\n".encode())

    def test_missing_day_for_browsers_is_404(self):
        request = urllib.request.Request(self.base + "/archive/2026/12/02", headers={"Accept": "text/html"})
        with self.assertRaises(urllib.error.HTTPError) as caught:
            urllib.request.urlopen(request, timeout=5)
        with caught.exception as error:
            self.assertEqual(error.code, 404)

    def test_live_plan_for_curl_is_unchanged(self):
        request = urllib.request.Request(self.base + "/", headers={"Accept": "*/*"})
        with urllib.request.urlopen(request, timeout=5) as reply:
            self.assertEqual((reply.headers["Content-Type"], reply.read()), ("text/plain; charset=utf-8", b"Live plan\n"))

    def test_archived_day(self):
        for path in ["/archive/2026/12/01", "/archive/2026/12/01/", "/archive/2026/12/01?x=1"]:
            with self.subTest(path=path):
                self.assertEqual(self.get(path)[0], 200)
                self.assertEqual(self.get(path)[2], "December first ☕\n".encode())

    def test_missing_or_invalid_paths(self):
        for path in ["/archive/2026/12/02", "/archive/2026/02/30", "/archive/2026/12/1",
                     "/secret.txt", "/plan.txt", "/archive/2026/12/02.txt", "/archive/2026/12/01.txt/", "/archive/../secret.txt",
                     "/archive/2026/12/%2e%2e", "/archive/0000", "/archive/26", "/archive/2026/12"]:
            with self.subTest(path=path):
                self.assertEqual(self.get(path)[:2], (404, "text/plain; charset=utf-8"))

    def test_archive_calendar(self):
        for path in ["/archive", "/archive/", "/archive/2026", "/archive/2026/"]:
            with self.subTest(path=path):
                self.assertEqual(self.get(path)[:2], (200, "text/html; charset=utf-8"))
        status, _, body = self.get("/archive/2026")
        page = body.decode()
        self.assertIn('<a href="/archive/2026/12/01">1</a>', page)
        self.assertNotIn('href="/archive/2026/12/02"', page)
        self.assertIn('<a href="/archive/2025" title="2025">&lt;</a>  2026  <a href="/archive/2027"', page)
        self.assertNotIn("December first", page)  # never embeds plan text

    def test_archive_defaults_to_new_york_year(self):
        status, _, body = route(self.public, "/archive", today=datetime.date(2026, 12, 3))
        self.assertEqual(status, 200)
        self.assertIn("<title>plan · 2026</title>", body.decode())
        self.assertIn('<span class="today">3</span>', body.decode())  # no snapshot yet, so no link
        self.assertIn('<span class="comment">$ finger @plan.jordanscales.com</span></div>', body.decode())  # footer, grey

    def test_every_page_has_the_calendar_favicon(self):
        tag = '<link rel="icon" type="image/png" sizes="64x64" href="/favicon.png">'
        for path in ["/archive", "/archive/2026"]:
            self.assertIn(tag, route(self.public, path, today=datetime.date(2026, 12, 7))[2].decode())
        self.assertIn(tag, route(self.public, "/", accept="text/html")[2].decode())
        png = (ROOT / "favicon.png").read_bytes()
        self.assertTrue(png.startswith(b"\x89PNG\r\n\x1a\n"))
        for path in ["/favicon.png", "/favicon.ico"]:
            self.assertEqual(route(self.public, path), (200, "image/png", png))

    def test_today_links_home_once_saved_today(self):
        today = datetime.date(2026, 12, 4)
        self.assertIn('<span class="today"><a href="/" title="latest plan">4</a></span>',
                      render_month(2026, 12, set(), today, saved_today=True))
        saved = datetime.datetime(2026, 12, 4, 9, 37, tzinfo=TIMEZONE).timestamp()
        os.utime(self.public / "plan.txt", (saved, saved))
        self.assertIn('<span class="today"><a href="/" title="latest plan">4</a></span>',
                      route(self.public, "/archive", today=today)[2].decode())
        self.assertIn('<span class="today">5</span>',  # not saved on the 5th yet
                      route(self.public, "/archive", today=datetime.date(2026, 12, 5))[2].decode())

    def test_today_links_to_its_snapshot_once_archived(self):
        today = datetime.date(2026, 12, 1)
        month = render_month(2026, 12, {today}, today)
        self.assertIn('<span class="today"><a href="/archive/2026/12/01">1</a></span>', month)

    def test_empty_year_has_no_links(self):
        page = self.get("/archive/1999")[2].decode()
        self.assertNotIn('href="/archive/1999/', page)
        self.assertIn("1999", page)

    def test_month_layout_matches_cal(self):
        page = render_month(2026, 2, set(), datetime.date(2000, 1, 1))
        cells = re.findall(r"<span>([^<]*)</span>", page)
        self.assertIn('<div class="name">February</div>', page)
        self.assertEqual(len(cells), 49)  # weekday names + always 6 weeks
        self.assertEqual(cells[:8], ["Su", "Mo", "Tu", "We", "Th", "Fr", "Sa", "1"])  # Feb 1, 2026 is a Sunday
        self.assertEqual(cells[7:35], [str(day) for day in range(1, 29)])
        self.assertEqual(set(cells[35:]), {""})

    def test_no_text_has_two_numbers(self):
        """Phone-number detectors (iOS, Dia) need a run of digits in one text node."""
        today = datetime.date(2026, 12, 3)
        page = route(self.public, "/archive/2026", today=today)[2].decode()
        visible = page.split("</style>")[1]
        for text in re.findall(r">([^<]+)<", visible):
            self.assertLessEqual(len(re.findall(r"\d+", text)), 1, text)

    def test_year_is_twelve_month_blocks_in_a_grid(self):
        page = render_year(2026, set(), datetime.date(2000, 1, 1))
        self.assertEqual(page.count('<div class="month">'), 12)
        self.assertIn('<div class="months">', page)

    def test_pages_are_mobile_friendly(self):
        for path in ["/", "/archive/2026", "/archive/2026/12/01"]:
            with self.subTest(path=path):
                page = route(self.public, path, accept="text/html")[2].decode()
                self.assertIn('<meta name="viewport" content="width=device-width, initial-scale=1">', page)
                # iOS would otherwise link calendar rows as phone numbers.
                self.assertIn('<meta name="format-detection" content="telephone=no, date=no, address=no, email=no">', page)
                self.assertIn("white-space: pre-wrap", page)
                self.assertIn("repeat(auto-fill, 20ch)", page)

    def test_security_headers(self):
        with urllib.request.urlopen(self.base + "/archive/2026", timeout=5) as reply:
            self.assertEqual(reply.headers["Content-Security-Policy"], "default-src 'none'; style-src 'unsafe-inline'; img-src 'self'")
            self.assertEqual(reply.headers["X-Content-Type-Options"], "nosniff")


class FeedTests(TempDir):
    def snapshot(self, day, text):
        path = self.public / f"archive/{day:%Y/%m/%d}.txt"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)

    def feed(self):
        status, content_type, body = route(self.public, "/feed.xml")
        self.assertEqual((status, content_type), (200, "application/rss+xml; charset=utf-8"))
        return ET.fromstring(body)

    def test_newest_first_across_years(self):
        for day in [datetime.date(2026, 12, 2), datetime.date(2027, 1, 1), datetime.date(2026, 12, 31)]:
            self.snapshot(day, f"plan for {day}\n")
        items = self.feed().findall("channel/item")
        self.assertEqual([i.findtext("link") for i in items], [
            "https://plan.jordanscales.com/archive/2027/01/01",
            "https://plan.jordanscales.com/archive/2026/12/31",
            "https://plan.jordanscales.com/archive/2026/12/02",
        ])
        first = items[0]
        self.assertEqual(first.findtext("title"), "Friday, January 1, 2027")
        self.assertEqual(first.findtext("guid"), first.findtext("link"))
        self.assertEqual(first.findtext("pubDate"), "Fri, 01 Jan 2027 23:59:00 -0500")
        self.assertEqual(self.feed().findtext("channel/lastBuildDate"), "Fri, 01 Jan 2027 23:59:00 -0500")

    def test_summer_dates_use_daylight_time(self):
        self.snapshot(datetime.date(2026, 7, 4), "fireworks\n")
        self.assertEqual(self.feed().findtext("channel/item/pubDate"), "Sat, 04 Jul 2026 23:59:00 -0400")

    def test_limited_to_latest_thirty(self):
        start = datetime.date(2026, 1, 1)
        for offset in range(40):
            self.snapshot(start + datetime.timedelta(days=offset), "x\n")
        items = self.feed().findall("channel/item")
        self.assertEqual(len(items), 30)
        self.assertTrue(items[0].findtext("link").endswith("2026/02/09"))
        self.assertTrue(items[-1].findtext("link").endswith("2026/01/11"))

    def test_description_is_escaped_html_with_links(self):
        self.snapshot(datetime.date(2026, 12, 2), "<script>&\nsee https://x.com/a.\n")
        description = self.feed().findtext("channel/item/description")
        self.assertEqual(description, '<pre>&lt;script&gt;&amp;\nsee <a href="https://x.com/a">https://x.com/a</a>.</pre>')

    def test_empty_archive(self):
        channel = self.feed().find("channel")
        self.assertEqual(channel.findall("item"), [])
        self.assertIsNone(channel.find("lastBuildDate"))
        self.assertEqual(channel.findtext("link"), "https://plan.jordanscales.com/")

    def test_pages_advertise_the_feed(self):
        (self.public / "plan.txt").write_text("hi\n")
        page = route(self.public, "/", accept="text/html")[2].decode()
        self.assertIn('<link rel="alternate" type="application/rss+xml" title="plan" href="/feed.xml">', page)


class OpenGraphTests(TempDir):
    def meta(self, path, today=None):
        page = route(self.public, path, accept="text/html", today=today)[2].decode()
        found = re.findall(r'<meta (?:name|property)="([^"]+)" content="([^"]*)">', page)
        return {key: html.unescape(value) for key, value in found}

    def test_homepage(self):
        (self.public / "plan.txt").write_text('[x] sleep in\n[ ] say "hi" <b> & go\n')
        meta = self.meta("/")
        self.assertEqual(meta["og:title"], "plan")
        self.assertEqual(meta["og:type"], "website")
        self.assertEqual(meta["og:url"], "https://plan.jordanscales.com/")
        self.assertEqual(meta["og:site_name"], "plan.jordanscales.com")
        self.assertEqual(meta["og:description"], '[x] sleep in [ ] say "hi" <b> & go')
        self.assertEqual(meta["description"], meta["og:description"])
        self.assertEqual(meta["twitter:card"], "summary")

    def test_values_are_attribute_escaped(self):
        (self.public / "plan.txt").write_text('a" onload="x\n')
        page = route(self.public, "/", accept="text/html")[2].decode()
        self.assertIn('content="a&quot; onload=&quot;x"', page)

    def test_day_page_is_an_article(self):
        path = self.public / "archive/2026/12/02.txt"
        path.parent.mkdir(parents=True)
        path.write_text("[x] quit\n")
        meta = self.meta("/archive/2026/12/02")
        self.assertEqual(meta["og:title"], "Wednesday, December 2, 2026")
        self.assertEqual(meta["og:type"], "article")
        self.assertEqual(meta["og:url"], "https://plan.jordanscales.com/archive/2026/12/02")
        self.assertEqual(meta["article:published_time"], "2026-12-02T23:59:00-05:00")
        self.assertEqual(meta["og:description"], "[x] quit")

    def test_calendar(self):
        for path, url in [("/archive/2025/", "https://plan.jordanscales.com/archive/2025"),
                          ("/archive", "https://plan.jordanscales.com/archive")]:
            with self.subTest(path=path):
                meta = self.meta(path, today=datetime.date(2025, 6, 1))
                self.assertEqual(meta["og:title"], "plan · 2025")
                self.assertEqual(meta["og:url"], url)
                self.assertIn("2025", meta["og:description"])

    def test_excerpt_cuts_at_a_word(self):
        self.assertEqual(excerpt("one  two\n three"), "one two three")
        long = excerpt("word " * 100)
        self.assertLessEqual(len(long), 200)
        self.assertTrue(long.endswith("word…"))


class RenderLineTests(unittest.TestCase):
    def test_wrapped_text_hangs_under_its_text(self):
        for line, hang in [("plain", 0), ("- bullet", 2), ("  - nested", 4), ("  continued", 2),
                           ("12. numbered", 4), ("\t- tab", 10), ("-5 degrees", 0), (" " * 40 + "x", 16)]:
            with self.subTest(line=line):
                style = f' style="--hang:{hang}"' if hang else ""
                self.assertEqual(render_line(line), f'<span class="line"{style}>{linkify(line)}\n</span>')
        self.assertIn('style="--hang:4"', render_line("[x] checked"))
        self.assertEqual(render_line(""), '<span class="line">\n</span>')
        self.assertIn('<a href="https://x.com">', render_line("- see https://x.com <b>"))
        self.assertIn("&lt;b&gt;", render_line("- see https://x.com <b>"))


class WrapTests(unittest.TestCase):
    WORDS = " ".join(f"word{i}" for i in range(40))  # 278 columns

    def test_short_blocks_and_blank_lines_are_unchanged(self):
        text = "# heading\n\n- item\n- another item\n\n" + "x" * 80 + "\n"
        self.assertEqual(wrap(text), text)

    def test_long_lines_break_at_spaces_within_80_columns(self):
        lines = wrap(self.WORDS).split("\n")
        self.assertGreater(len(lines), 3)
        self.assertTrue(all(len(line) <= 80 for line in lines))
        self.assertEqual(" ".join(lines), self.WORDS)
        self.assertGreater(len(lines[0]), 74)  # filled greedily, not cut short

    def test_continuations_hang_under_the_text(self):
        for marker in ["- ", "[x] ", "- [ ] ", "  12. ", "    "]:
            with self.subTest(marker=marker):
                first, *rest = wrap(marker + self.WORDS).split("\n")
                self.assertTrue(first.startswith(marker + "word0 "))
                for line in rest:
                    self.assertTrue(line.startswith(" " * len(marker)) and line[len(marker)] != " ", line)

    def test_long_words_are_never_cut(self):
        url = "https://example.com/" + "a" * 100
        self.assertEqual(wrap(f"see {url} ok"), f"see\n{url}\nok")
        self.assertEqual(wrap(url), url)

    def test_fenced_code_is_left_alone(self):
        code = "```\n" + self.WORDS + "\n```\n~~~py\n" + self.WORDS + "\n~~~\n"
        self.assertEqual(wrap(code), code)
        self.assertGreater(wrap(code + self.WORDS).count("\n"), code.count("\n") + 2)  # wrapping resumes

    def test_wide_characters_count_as_two_columns(self):
        self.assertEqual(columns("日本語"), 6)
        self.assertEqual(columns("☕ é"), 4)  # é is one column, even if decomposed
        self.assertEqual(columns("e\u0301"), 1)
        lines = wrap(" ".join(["日本語"] * 30)).split("\n")
        self.assertTrue(all(columns(line) <= 80 for line in lines))
        self.assertEqual(columns(lines[0]), 11 * 6 + 10)  # 11 words fit (76); 12 would be 83


class UnwrapTests(unittest.TestCase):
    def test_undoes_wrap(self):
        for text in [" ".join(f"word{i}" for i in range(40)),
                     "- " + " ".join(f"item{i}" for i in range(30)) + "\n- second item",
                     "[x] " + " ".join(f"done{i}" for i in range(30)),
                     "see https://example.com/" + "a" * 90 + " ok then"]:
            with self.subTest(text=text[:20]):
                self.assertEqual(unwrap(wrap(text)), text)

    def test_markdown_paragraphs_join(self):
        self.assertEqual(unwrap("short line\nnext line\n\nnew paragraph"), "short line next line\n\nnew paragraph")
        self.assertEqual(unwrap("Check it out:\nhttps://x.com"), "Check it out: https://x.com")
        self.assertEqual(unwrap("- item\n  continued\n    still it\n- next"), "- item continued still it\n- next")
        self.assertEqual(unwrap("- item\nnot under its text"), "- item\nnot under its text")
        self.assertEqual(unwrap("- [x] done\n  typed continuation\n      wrapped continuation"),
                         "- [x] done typed continuation wrapped continuation")
        self.assertEqual(unwrap("  - sub-item\n  note under the parent\n    - next"),
                         "  - sub-item\n  note under the parent\n    - next")

    def test_blocks_that_never_join(self):
        for text in ["# heading\ntext", "text\n## heading", "| a | b |\n| 1 | 2 |", "intro\n- item",
                     "- [ ] todo\n- [x] done", "    indented code\n    more", "line one  \nline two",
                     "line one\\\nline two"]:
            with self.subTest(text=text):
                self.assertEqual(unwrap(text), text)

    def test_editing_mid_paragraph_refills_it(self):
        lines = wrap(" ".join(f"word{i}" for i in range(40))).split("\n")
        lines[0] = lines[0].replace("word3", "word3 a few inserted words here")
        refilled = wrap("\n".join(lines))
        self.assertEqual(refilled, wrap(" ".join(lines)))  # no ragged short line after the edit
        self.assertTrue(all(len(line) <= 80 for line in refilled.split("\n")))

    def test_hard_breaks_survive_refilling(self):
        text = " ".join(f"word{i}" for i in range(20)) + "  \nnext line"
        self.assertEqual(wrap(wrap(text)), wrap(text))
        self.assertTrue(wrap(text).endswith("  \nnext line"))

    def test_fenced_code_is_never_joined(self):
        code = "```\n" + "c" * 79 + "\nmore code\n```\n" + "z" * 79 + "\nafter"
        self.assertEqual(unwrap(code), "```\n" + "c" * 79 + "\nmore code\n```\n" + "z" * 79 + " after")

    def test_web_page_shows_rejoined_lines(self):
        text = " ".join(f"word{i}" for i in range(20))
        page = render_plan(wrap(text), "# heading")
        self.assertIn(f'<span class="line">{text}\n</span>', page)


class LinkifyTests(unittest.TestCase):
    def test_urls_become_links(self):
        self.assertEqual(linkify("see https://a.com/x."), 'see <a href="https://a.com/x">https://a.com/x</a>.')

    def test_unmatched_closing_paren_stays_outside(self):
        self.assertEqual(linkify("(https://c.org/view/Front%20Page) ok"),
                         '(<a href="https://c.org/view/Front%20Page">https://c.org/view/Front%20Page</a>) ok')
        self.assertEqual(linkify("https://w.org/Foo_(bar)"), '<a href="https://w.org/Foo_(bar)">https://w.org/Foo_(bar)</a>')

    def test_text_is_escaped_and_quotes_end_urls(self):
        self.assertEqual(linkify('a&b <i> https://x.com/?a=1&b=2"onclick=1'),
                         'a&amp;b &lt;i&gt; <a href="https://x.com/?a=1&amp;b=2">https://x.com/?a=1&amp;b=2</a>"onclick=1')

    def test_bare_domains_link_as_https(self):
        self.assertEqual(linkify("my data.jordanscales.com MCP"),
                         'my <a href="https://data.jordanscales.com">data.jordanscales.com</a> MCP')
        self.assertEqual(linkify("(github.com/jdan/plan)."),
                         '(<a href="https://github.com/jdan/plan">github.com/jdan/plan</a>).')
        self.assertEqual(linkify("x.com?a=1&b=2"), '<a href="https://x.com?a=1&amp;b=2">x.com?a=1&amp;b=2</a>')

    def test_filenames_emails_and_paths_are_not_domains(self):
        for text in ["README.md", "main.py", "part1.jal", "Node.js", "e.g. this", "v1.2.3", "a .cool domain",
                     "me@gmail.com", "/srv/plan.com/x", "foo.com.txt", "ftp://x.com", "x.comic"]:
            with self.subTest(text=text):
                self.assertNotIn("<a", linkify(text))

    def test_only_http_and_https(self):
        for text in ["javascript:alert(1)", "ftp://x.com", "data:text/html,hi", "http://", "https://."]:
            with self.subTest(text=text):
                self.assertNotIn("<a", linkify(text))


if __name__ == "__main__":
    unittest.main()

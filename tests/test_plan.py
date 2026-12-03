from contextlib import redirect_stderr
import datetime
import io
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request

from publish import MAX_BYTES, TIMEZONE, archive, validate
from server import response
from web import make_server, render_year, route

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
        request = urllib.request.Request(self.base + "/", headers={"Accept": "text/html,application/xhtml+xml,*/*;q=0.8"})
        with urllib.request.urlopen(request, timeout=5) as reply:
            self.assertEqual(reply.headers["Content-Type"], "text/html; charset=utf-8")
            self.assertEqual(reply.headers["Vary"], "Accept")
            page = reply.read().decode()
        self.assertIn('<span class="comment"># finger @plan.jordanscales.com\n# <a href="/archive">archive</a></span>\n\nLive &lt;b&gt;plan&lt;/b&gt; &amp; more\n</pre>', page)
        self.assertNotIn("<b>", page)

    def test_archived_day_for_browsers(self):
        request = urllib.request.Request(self.base + "/archive/2026/12/01", headers={"Accept": "text/html"})
        with urllib.request.urlopen(request, timeout=5) as reply:
            self.assertEqual(reply.headers["Content-Type"], "text/html; charset=utf-8")
            page = reply.read().decode()
        self.assertIn("<title>plan · 2026-12-01</title>", page)
        self.assertIn('<span class="comment"># Tuesday, December 1, 2026\n'
                      '# <a href="/archive/2026">archive</a></span>\n\nDecember first ☕\n</pre>', page)
        self.assertNotIn("finger @plan", page.split("<pre>")[1])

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
                     "/secret.txt", "/plan.txt", "/archive/2026/12/01.txt", "/archive/../secret.txt",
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
        self.assertIn('<span class="today">3</span>', body.decode())

    def test_empty_year_has_no_links(self):
        page = self.get("/archive/1999")[2].decode()
        self.assertNotIn('href="/archive/1999/', page)
        self.assertIn("1999", page)

    def test_year_layout_matches_cal(self):
        text = render_year(2026, set(), datetime.date(2000, 1, 1))
        lines = text.splitlines()
        self.assertEqual(lines[2], "      January               February               March")
        self.assertEqual(lines[3], "Su Mo Tu We Th Fr Sa  " * 2 + "Su Mo Tu We Th Fr Sa")
        self.assertEqual(lines[4], "             1  2  3   1  2  3  4  5  6  7   1  2  3  4  5  6  7")

    def test_security_headers(self):
        with urllib.request.urlopen(self.base + "/archive/2026", timeout=5) as reply:
            self.assertEqual(reply.headers["Content-Security-Policy"], "default-src 'none'; style-src 'unsafe-inline'")
            self.assertEqual(reply.headers["X-Content-Type-Options"], "nosniff")


if __name__ == "__main__":
    unittest.main()

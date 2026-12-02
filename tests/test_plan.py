from contextlib import redirect_stderr
import io
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from publish import MAX_BYTES, validate
from server import response

ROOT = Path(__file__).resolve().parents[1]


class ContentTests(unittest.TestCase):
    def test_plain_text(self):
        self.assertEqual(validate(b"hello\n"), b"hello\n")

    def test_unicode(self):
        self.assertEqual(validate("Café ☕".encode()), "Café ☕\n".encode())

    def test_line_endings(self):
        self.assertEqual(validate(b"one\r\ntwo\r\n\n"), b"one\ntwo\n")

    def test_controls_and_invisible_text_rejected(self):
        for text in ["\x1b[31mred", "hello\x00", "a\rb", "\x7f", "\x85", "a\u202eb", "a\u200bb"]:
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

    def test_oversized(self):
        with self.assertRaises(ValueError):
            validate(b"a" * (MAX_BYTES + 1))

    def test_size_boundary_after_normalization(self):
        valid = b"a" * (MAX_BYTES - 1) + b"\n"
        self.assertEqual(validate(valid), valid)
        self.assertEqual(validate(valid[:-1]), valid)
        with self.assertRaises(ValueError):
            validate(b"a" * MAX_BYTES)


class ServerTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / "plan.txt"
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
        result = subprocess.run(
            [sys.executable, "-I", "-B", str(ROOT / "server.py"), str(self.path)],
            input=b"/W me\r\n", capture_output=True, check=True, timeout=10,
        )
        self.assertEqual(result.stdout, self.expected)

    def test_overlong_query_is_truncated_and_rejected(self):
        result = subprocess.run(
            [sys.executable, "-I", "-B", str(ROOT / "server.py"), str(self.path)],
            input=b"plan" * 1000 + b"\n", capture_output=True, check=True, timeout=10,
        )
        self.assertEqual(result.stdout, b"No such public profile.\r\n")


class GitTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.work = self.root / "work"
        self.repo = self.root / "repo.git"
        self.output = self.root / "public"
        self.git("init", "--initial-branch=main", str(self.work))
        self.git("init", "--bare", "--initial-branch=main", str(self.repo))
        self.git("config", "user.name", "Test", cwd=self.work)
        self.git("config", "user.email", "test@example.invalid", cwd=self.work)
        self.git("remote", "add", "publish", str(self.repo), cwd=self.work)
        python = f"'{sys.executable}' '{ROOT / 'publish.py'}' --repo '{self.repo}' --output-dir '{self.output}'"
        for name in ["pre-receive", "post-receive"]:
            hook = (ROOT / "deploy" / name).read_text().replace("/usr/bin/python3 /opt/plan/publish.py", python)
            target = self.repo / "hooks" / name
            target.write_text(hook)
            target.chmod(0o755)

    def git(self, *args, cwd=None, check=True):
        return subprocess.run(["git", *args], cwd=cwd, text=True, capture_output=True, check=check)

    def commit(self, data):
        (self.work / "plan.txt").write_bytes(data)
        self.git("add", "plan.txt", cwd=self.work)
        self.git("commit", "-m", "Update plan", cwd=self.work)

    def push(self, ref="main"):
        return self.git("push", "publish", ref, cwd=self.work, check=False)

    def test_push_publishes_and_update_is_atomic(self):
        self.commit(b"Jordan Scales\nFirst\n")
        self.assertEqual(self.push().returncode, 0)
        self.assertEqual((self.output / "plan.txt").read_bytes(), b"Jordan Scales\nFirst\n")
        self.commit(b"Jordan Scales\nSecond\n")
        self.assertEqual(self.push().returncode, 0)
        self.assertIn(b"Second", (self.output / "plan.txt").read_bytes())
        self.assertEqual(list(self.output.glob(".plan-*")), [])
        self.assertEqual((self.output / "plan.txt").stat().st_mode & 0o777, 0o644)

    def test_invalid_push_leaves_previous_plan_and_main(self):
        self.commit(b"Jordan Scales\nGood\n")
        self.assertEqual(self.push().returncode, 0)
        before = self.git("--git-dir", str(self.repo), "rev-parse", "main").stdout
        self.commit(b"Jordan Scales\n\x1b[2J")
        self.assertNotEqual(self.push().returncode, 0)
        self.assertIn(b"Good", (self.output / "plan.txt").read_bytes())
        self.assertEqual(self.git("--git-dir", str(self.repo), "rev-parse", "main").stdout, before)

    def test_other_branch_rejected(self):
        self.commit(b"Jordan Scales\nOK\n")
        self.assertNotEqual(self.push("main:refs/heads/draft").returncode, 0)

    def test_delete_main_rejected(self):
        self.commit(b"Jordan Scales\nOK\n")
        self.assertEqual(self.push().returncode, 0)
        self.assertNotEqual(self.push(":main").returncode, 0)

    def test_symlink_publishes_its_text_not_its_target(self):
        (self.work / "plan.txt").symlink_to("/etc/passwd")
        self.git("add", "plan.txt", cwd=self.work)
        self.git("commit", "-m", "Symlink", cwd=self.work)
        self.assertEqual(self.push().returncode, 0)
        self.assertEqual((self.output / "plan.txt").read_bytes(), b"/etc/passwd\n")

    def test_directory_rejected(self):
        (self.work / "plan.txt").mkdir()
        (self.work / "plan.txt" / "inner").write_text("Jordan Scales\n")
        self.git("add", "plan.txt", cwd=self.work)
        self.git("commit", "-m", "Directory", cwd=self.work)
        self.assertNotEqual(self.push().returncode, 0)

    def test_missing_plan_rejected(self):
        self.git("commit", "--allow-empty", "-m", "Empty", cwd=self.work)
        self.assertNotEqual(self.push().returncode, 0)

    def test_only_content_is_published(self):
        (self.work / "server.py").write_text("raise Exception('never execute pushed code')")
        self.git("add", "server.py", cwd=self.work)
        self.commit(b"Jordan Scales\nSafe text\n")
        self.assertEqual(self.push().returncode, 0)
        self.assertEqual(sorted(p.name for p in self.output.iterdir()), [".publish.lock", "plan.txt"])


if __name__ == "__main__":
    unittest.main()

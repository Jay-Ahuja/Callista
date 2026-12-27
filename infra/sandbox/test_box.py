import asyncio
import io
from pathlib import Path
import subprocess as sp
import tarfile
import tempfile
import unittest
from unittest.mock import patch, AsyncMock

import box
import gateway


class Tests(unittest.TestCase):
    def test_snapshot(self):
        with tempfile.TemporaryDirectory() as root:
            def git(*args):
                return sp.check_output(["git", "-C", root, *args])
            git("init", "-q")
            git("config", "user.name", "Test")
            git("config", "user.email", "test@example.invalid")
            Path(root, "app").write_text("first")
            git("add", "app")
            git("commit", "-qm", "base")
            Path(root, "app").write_text("dirty")
            Path(root, ".env").write_text("dummy")
            rev, data = box.snapshot(root)
            with tarfile.open(fileobj=io.BytesIO(data)) as archive:
                self.assertEqual(archive.getnames(), ["app"])
                self.assertEqual(archive.extractfile("app").read(), b"first")
            self.assertEqual(rev, git("rev-parse", "HEAD").decode().strip())
            git("add", "-f", ".env")
            git("commit", "-qm", "unsafe")
            with self.assertRaises(ValueError):
                box.snapshot(root)
            git("rm", "-q", ".env")
            Path(root, "link").symlink_to("/etc/passwd")
            git("add", "link")
            git("commit", "-qm", "link")
            with self.assertRaises(ValueError):
                box.snapshot(root)

    def test_task_names(self):
        for bad in ["", "-v", "../main", "x;y", "a\n", "a" * 32]:
            with self.assertRaises(ValueError):
                box.Box(bad, "/tmp/test")

    def test_provider(self):
        for name in ("claude", "codex"):
            self.assertEqual(box.provider(name, "--help; echo $HOME")[-2:], ["--", "--help; echo $HOME"])
        with self.assertRaises(ValueError):
            box.provider("shell", "x")

    def test_tailnet(self):
        state = {"BackendState": "Running", "Self": {"DNSName": "dev.tail.ts.net."},
                 "TailscaleIPs": ["100.64.0.1"]}
        result = box.caddy(state, 8443, 41414)
        for expected in ("bind 100.64.0.1", "127.0.0.1:41414", "admin off", "disable_redirects"):
            self.assertIn(expected, result)
        for bad in ("dev.example.com", "dev.\ntail.ts.net"):
            state["Self"]["DNSName"] = bad
            with self.assertRaises(ValueError):
                box.caddy(state, 8443, 41414)
        state["Self"]["DNSName"] = "dev.tail.ts.net."
        state["TailscaleIPs"] = ["0.0.0.0"]
        with self.assertRaises(ValueError):
            box.caddy(state, 8443, 41414)

    @patch("box.output", return_value='[{"Config":{"Labels":{}}}]')
    def test_foreign_container(self, out):
        with self.assertRaises(ValueError):
            box.Box("demo", "/tmp/test").destroy()
        self.assertEqual(out.call_count, 1)

    @patch("box.snapshot", return_value=("a"*40, b""))
    @patch("box.sp.run")
    @patch("box.output")
    def test_rollback(self, out, run, snapshot):
        out.side_effect = ["private", "uplink", "edge", "", "", RuntimeError()]
        with self.assertRaises(RuntimeError):
            box.Box("demo", "/tmp/test").create(".")
        self.assertEqual([c.args[0][-1] for c in run.call_args_list], ["edge", "uplink", "private"])
        cmd = out.call_args.args
        for flag in ("--read-only", "--cap-drop=ALL", "--security-opt=no-new-privileges",
                     "--user=1000:1000", "--network-alias=task-worker"):
            self.assertIn(flag, cmd)
        self.assertFalse(any("type=bind" in arg or arg == "--privileged" for arg in cmd))


class Network(unittest.IsolatedAsyncioTestCase):
    async def test_denied(self):
        for host in ["localhost:443", "api.openai.com:80", "github.com:443",
                     "api.openai.com.evil:443", "169.254.169.254:443", "api.openai.com:443@x"]:
            with self.assertRaises(ValueError):
                await gateway.destination(host)
        for ip in ["127.0.0.1", "10.0.0.1", "100.64.0.1", "169.254.169.254"]:
            with patch.object(asyncio.get_running_loop(), "getaddrinfo",
                              AsyncMock(return_value=[(0, 0, 0, "", (ip, 443))])):
                with self.assertRaises(ValueError):
                    await gateway.destination("api.openai.com:443")

    async def test_proxy(self):
        async with await asyncio.start_server(gateway.relay, "127.0.0.1", 0) as server:
            r, w = await asyncio.open_connection(*server.sockets[0].getsockname())
            w.write(b"CONNECT github.com:443 HTTP/1.1\r\n\r\n")
            self.assertIn(b"403 Forbidden", await r.read())
            w.close()
            await w.wait_closed()


if __name__ == "__main__":
    unittest.main()

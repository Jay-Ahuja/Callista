"""Disposable Docker check. Never logs in or modifies a host service."""
import os
from pathlib import Path
import secrets
import subprocess as sp
import tempfile
import time
import urllib.request

from box import Box, ROOT


def check():
    with tempfile.TemporaryDirectory() as tmp:
        repo = Path(tmp, "app")
        repo.mkdir()
        box = Box("ci-" + secrets.token_hex(6), tmp)
        sp.run(["git", "init", "-q", str(repo)], check=True)
        (repo / "index.html").write_text("<main>Books</main>")
        (repo / ".env").write_text("dummy")
        sp.run(["git", "add", "index.html"], cwd=repo, check=True)
        sp.run(["git", "-c", "user.name=CI", "-c", "user.email=ci@example.invalid",
                "commit", "-qm", "fixture"], cwd=repo, check=True)
        os.environ["CALLISTA_CANARY"] = "must stay on host"
        box.create(repo)
        try:
            box.execute("sh", "-ec", """
                test "$(id -u)" = 1000
                test ! -e /var/run/docker.sock
                test ! -e .env
                test -z "$CALLISTA_CANARY"
                test -z "$(git remote)"
                test ! -w /opt/check/smoke.cjs
                ! touch /etc/forbidden
                git status --short
                printf '<main>Shelf</main>' > index.html
                git commit -qam edit
            """)
            box.execute("python3", "-c", """
import socket
try:
    socket.create_connection(("1.1.1.1", 443), 2)
except OSError:
    pass
else:
    raise SystemExit("worker has direct egress")
with socket.create_connection(("task-gateway",3128), 5) as s:
    s.sendall(b"CONNECT github.com:443 HTTP/1.1\\r\\n\\r\\n")
    assert b"403 Forbidden" in s.recv(512)
""")
            box.execute("python3", "-m", "http.server", "3000", flags=["-d"])
            port, _ = box.ports()
            client = urllib.request.build_opener(urllib.request.ProxyHandler({}))
            for attempt in range(20):
                try:
                    with client.open(f"http://127.0.0.1:{port}", timeout=2) as response:
                        assert b"Shelf" in response.read()
                    break
                except OSError:
                    if attempt == 19:
                        raise
                    time.sleep(.5)
            box.execute("node", "/opt/check/smoke.cjs", "Shelf")
            patch = Path(tmp, "changes.patch")
            sp.run(["python3", str(ROOT / "box.py"), "export", box.name.removeprefix("callista-"),
                    str(patch)], check=True)
            sp.run(["git", "apply", "--check", str(patch)], cwd=repo, check=True)
            assert (repo / "index.html").read_text() == "<main>Books</main>"
        finally:
            box.destroy()


if __name__ == "__main__":
    check()

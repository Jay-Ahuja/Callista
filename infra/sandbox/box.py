#!/usr/bin/env python3
"""Trusted host CLI. Never install this inside a worker with Docker access."""
import argparse
import ipaddress
import json
from pathlib import Path
import re
import subprocess as sp
import tempfile

ROOT = Path(__file__).resolve().parent
WORK = "/home/node/project"
LABEL = "org.callista.task"
PROXY = "http://task-gateway:3128"
LIMITS = ["--read-only", "--cap-drop=ALL", "--security-opt=no-new-privileges",
          "--init", "--tmpfs=/tmp:rw,nosuid,nodev,size=512m,mode=1777",
          "--log-driver=local", "--log-opt=max-size=5m"]


def output(*args):
    return sp.check_output(args, text=True).strip()


def snapshot(repo):
    git = ["git", "-C", str(repo)]
    rev = output(*git, "rev-parse", "--verify", "HEAD^{commit}")
    records = sp.check_output([*git, "ls-tree", "-rz", rev]).split(b"\0")
    for record in records[:-1]:
        info, raw = record.split(b"\t", 1)
        name = Path(raw.decode())
        if (info.split()[0] not in (b"100644", b"100755")
                or any(p.lower() in {".ssh", ".aws", ".gnupg", ".git", ".npmrc",
                                      ".netrc", ".pypirc", ".envrc", "credentials.json",
                                      "id_rsa", "id_ed25519", "auth.json"}
                       or p.lower().endswith((".pem", ".key", ".p12", ".pfx"))
                       or (p.lower().startswith(".env") and p != ".env.example")
                       for p in name.parts)):
            raise ValueError("Review or remove sensitive path, link or submodule: " + repr(str(name)))
    return rev, sp.check_output([*git, "archive", "--format=tar", rev])


def provider(kind, prompt):
    if not prompt.strip():
        raise ValueError("empty task")
    if kind == "claude":
        return ["claude", "--dangerously-skip-permissions", "--strict-mcp-config",
                "--no-session-persistence", "-p", "--", prompt]
    if kind == "codex":
        return ["codex", "exec", "--dangerously-bypass-approvals-and-sandbox", "--", prompt]
    raise ValueError("unknown provider")


def caddy(status, port, upstream):
    host = status["Self"]["DNSName"].rstrip(".")
    ip = ipaddress.ip_address(status["TailscaleIPs"][0])
    if (status["BackendState"] != "Running" or ip not in ipaddress.ip_network("100.64.0.0/10")
            or not re.fullmatch(r"[a-z0-9-]+\.[a-z0-9-]+\.ts\.net", host)
            or not 1024 <= port <= 65535 or not 1 <= upstream <= 65535):
        raise ValueError("invalid tailnet or port")
    return f"""{{
    admin off
    auto_https disable_redirects
    persist_config off
}}
https://{host}:{port} {{
    bind {ip}
    reverse_proxy 127.0.0.1:{upstream} {{
        header_up Host localhost:3000
        header_up -Tailscale-*
        header_down -Set-Cookie
        header_up -Cookie
        header_up -Authorization
    }}
}}
"""


class Box:
    def __init__(self, task, config):
        if not re.fullmatch("[a-z][a-z0-9-]{0,30}", task):
            raise ValueError("use a lowercase task slug")
        self.name = "callista-" + task
        self.net = self.name + "-isolated"
        self.uplink = self.name + "-uplink"
        self.gateway = self.name + "-edge"
        self.worker = self.name + "-worker"
        self.cli = ["docker", "--config", config, "--host", "unix:///var/run/docker.sock"]

    def owned(self, kind, name):
        data = json.loads(output(*self.cli, kind, "inspect", name))[0]
        labels = data["Config"]["Labels"] if kind == "container" else data["Labels"]
        if (labels or {}).get(LABEL) != self.name:
            raise ValueError("resource belongs to another task")
        return data

    def execute(self, *cmd, flags=(), cwd=WORK, **kw):
        worker = self.owned("container", self.worker)
        if set(worker["NetworkSettings"]["Networks"]) != {self.net}:
            raise ValueError("unexpected worker network")
        return sp.run([*self.cli, "exec", *flags, "-w", cwd, worker["Id"], *cmd],
                      check=True, **kw)

    def create(self, repo):
        rev, archive = snapshot(repo)
        label = ["--label", LABEL + "=" + self.name]
        undo = []
        try:
            net = output(*self.cli, "network", "create", *label, "--internal",
                         "--opt", "com.docker.network.bridge.gateway_mode_ipv4=isolated", self.net)
            undo.append(["network", "rm", net])
            uplink = output(*self.cli, "network", "create", *label, self.uplink)
            undo.append(["network", "rm", uplink])
            edge = output(*self.cli, "create", "--name", self.gateway, *label, *LIMITS,
                          "--network", self.uplink, "--memory=192m", "--cpus=0.5", "--pids-limit=64",
                          "--user=65534:65534", "-p", "127.0.0.1::3000", "-p", "127.0.0.1::3773",
                          "callista-gateway:local")
            undo.append(["rm", "-f", edge])
            output(*self.cli, "network", "connect", "--alias", "task-gateway", net, edge)
            output(*self.cli, "start", edge)
            worker = output(*self.cli, "run", "-d", "--name", self.worker, *label, *LIMITS,
                            "--label", "org.callista.base=" + rev,
                            "--network", self.net, "--network-alias=task-worker",
                            "--user=1000:1000", "--memory=4g", "--cpus=2", "--pids-limit=512",
                            "--shm-size=512m", "--mount", "type=volume,target=/home/node",
                            "-e", "HTTPS_PROXY=" + PROXY, "-e", "HTTP_PROXY=" + PROXY,
                            "-e", "NO_PROXY=localhost,127.0.0.1,::1", "-e", "NODE_USE_ENV_PROXY=1",
                            "callista-worker:local")
            undo.append(["rm", "-fv", worker])
            output(*self.cli, "exec", worker, "mkdir", WORK)
            self.execute("tar", "-xf", "-", "--no-same-owner", flags=["-i"], input=archive)
            for args in [["init", "-q", "-b", "agent/" + self.name],
                         ["config", "user.name", "Callista Worker"],
                         ["config", "user.email", "worker@example.invalid"],
                         ["add", "-f", "."], ["commit", "--allow-empty", "-qm", "Snapshot " + rev],
                         ["tag", "sandbox-base"]]:
                self.execute("git", *args)
            self.ports()
        except BaseException:
            for args in reversed(undo):
                sp.run([*self.cli, *args])
            raise

    def ports(self):
        data = self.owned("container", self.gateway)["NetworkSettings"]["Ports"]
        ports = []
        for port in ("3000/tcp", "3773/tcp"):
            binding, = data[port]
            if binding["HostIp"] != "127.0.0.1":
                raise ValueError("unexpected public binding")
            ports.append(int(binding["HostPort"]))
        print("Loopback ports for app and T3 respectively", *ports, flush=True)
        return ports

    def destroy(self):
        for kind, name, args in [("container", self.gateway, ["rm", "-f"]),
                                 ("container", self.worker, ["rm", "-fv"]),
                                 ("network", self.net, ["network", "rm"]),
                                 ("network", self.uplink, ["network", "rm"])]:
            data = self.owned(kind, name)
            output(*self.cli, *args, data["Id"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="op", required=True)
    commands.add_parser("build")
    for op in ("create", "ports", "login", "run", "t3", "shell", "smoke", "preview",
               "export", "destroy", "spec"):
        child = commands.add_parser(op)
        child.add_argument("task")
        if op == "create":
            child.add_argument("repo", type=Path)
        if op in ("login", "run", "spec"):
            child.add_argument("agent", choices=["claude", "codex"])
        if op == "spec":
            child.add_argument("spec")
        if op == "run":
            child.add_argument("prompt")
        if op == "preview":
            child.add_argument("port", type=int)
        if op == "export":
            child.add_argument("patch", type=Path)
        if op == "destroy":
            child.add_argument("--discard", action="store_true", required=True)
        if op == "smoke":
            child.add_argument("text", nargs="?")
    a = parser.parse_args()
    with tempfile.TemporaryDirectory() as config:
        box = Box(getattr(a, "task", "build"), config)
        if a.op == "build":
            for target in ("gateway", "worker"):
                sp.run([*box.cli, "build", "--target", target, "-t",
                        f"callista-{target}:local", str(ROOT)], check=True)
        elif a.op == "create":
            box.create(a.repo)
        elif a.op == "ports":
            box.ports()
        elif a.op == "shell":
            box.execute("bash", flags=["-it"])
        elif a.op == "login":
            cmd = ["claude", "auth", "login"] if a.agent == "claude" else ["codex", "login", "--device-auth"]
            box.execute(*cmd, flags=["-it"], cwd="/home/node")
        elif a.op == "run":
            box.execute("timeout", "90m", *provider(a.agent, a.prompt))
        elif a.op == "spec":
            if not re.fullmatch(r"docs/specs/[a-zA-Z0-9_-]+\.md", a.spec):
                parser.error("expected docs/specs/<name>.md")
            box.execute("node", "scripts/build-spec.mjs", a.spec, "--agent", a.agent)
        elif a.op == "t3":
            box.execute("t3", "--host", "0.0.0.0", "--port", "3773", "--no-browser",
                        "--auto-bootstrap-project-from-cwd", WORK, flags=["-it"])
        elif a.op == "preview":
            cfg = caddy(json.loads(output("tailscale", "status", "--json")), a.port, box.ports()[0])
            print(cfg, flush=True)
            sp.run(["caddy", "run", "--config", "-", "--adapter", "caddyfile"],
                   input=cfg, text=True, check=True)
        elif a.op == "smoke":
            box.execute("node", "/opt/check/smoke.cjs", *([a.text] if a.text else []))
        elif a.op == "export":
            box.execute("git", "diff", "--quiet", "HEAD")
            box.execute("sh", "-ec", 'test -z "$(git ls-files --others --exclude-standard)"')
            with a.patch.open("xb") as dest:
                box.execute("git", "diff", "--binary", "--no-ext-diff", "--no-textconv",
                            "sandbox-base", "HEAD", "--", stdout=dest)
            print("Review untrusted patch against", box.owned("container", box.worker)["Config"]["Labels"]["org.callista.base"])
        elif a.op == "destroy":
            box.destroy()


if __name__ == "__main__":
    main()

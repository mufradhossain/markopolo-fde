"""A separate copy of the whole system for a test run: own project, database and mock."""

from __future__ import annotations

import http.cookiejar
import json
import os
import secrets
import subprocess
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def keys_from(path: Path) -> dict[str, str]:
    """The model keys out of an .env file. They are passed on and never printed."""
    found = {}
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            name, _, value = line.partition("=")
            if name.strip() in ("GEMINI_API_KEY", "OPENROUTER_API_KEY"):
                found[name.strip()] = value.strip().strip("\"'")
    return found


class Stack:
    def __init__(self, project: str, port: int, files: tuple[str, ...] = (), **env: str) -> None:
        self.project, self.url = project, f"http://127.0.0.1:{port}"
        self.files = ["-f", "compose.yaml", *(part for f in files for part in ("-f", f))]
        self.password = secrets.token_hex(12)
        self.env = {
            **os.environ,
            "APP_PORT": str(port),
            "POSTGRES_PASSWORD": secrets.token_hex(12),
            "APPROVER_SEED_PASSWORD": self.password,
            "GEMINI_API_KEY": "",
            "OPENROUTER_API_KEY": "",
            **env,
        }

    def compose(self, *args: str, stdin: str | None = None) -> str:
        done = subprocess.run(
            ["docker", "compose", "-p", self.project, *self.files, *args],
            cwd=ROOT,
            env=self.env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            input=stdin,
        )
        if done.returncode:
            raise SystemExit(f"docker compose {args[0]} failed:\n{done.stderr[-2000:]}")
        return done.stdout

    def up(self, *services: str) -> None:
        self.compose("up", "--detach", "--build", "--wait", *services)
        self.wait_until_up()

    def down(self) -> None:
        self.compose("down", "--volumes", "--remove-orphans")

    def wait_until_up(self) -> None:
        for _ in range(120):
            try:
                with urllib.request.urlopen(self.url + "/health", timeout=2):
                    return
            except (OSError, urllib.error.URLError):
                time.sleep(0.25)
        raise SystemExit("the service did not come up")

    def run_sql(self, script: str) -> str:
        return self.compose(
            "exec", "-T", "postgres", "psql", "-U", "fde", "-d", "fde", "-qtA",
            "-v", "ON_ERROR_STOP=1", stdin=script,
        )  # fmt: skip

    def rows(self, query: str) -> list[dict]:
        return json.loads(self.run_sql(f"SELECT coalesce(json_agg(q), '[]') FROM ({query}) q;"))

    def provider_refunds(self) -> list[dict]:
        out = self.compose(
            "exec", "-T", "app", "python", "-c",
            "import urllib.request as u;"
            "print(u.urlopen('http://payments:9000/refunds').read().decode())",
        )  # fmt: skip
        return json.loads(out)["refunds"]

    def session(self, email: str = "") -> Session:
        return Session(self, email)


class Session:
    """One HTTP client; signed in when it is given an approver's address."""

    def __init__(self, stack: Stack, email: str = "") -> None:
        self.stack = stack
        jar = http.cookiejar.CookieJar()
        self.opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))
        if email:
            form = urllib.parse.urlencode({"email": email, "password": stack.password})
            with self.opener.open(stack.url + "/login", form.encode(), timeout=30):
                pass

    def call(self, path: str, body: dict | None = None) -> tuple[int, dict]:
        data = None if body is None else json.dumps(body).encode()
        request = urllib.request.Request(
            self.stack.url + path, data, {"Content-Type": "application/json"}
        )
        try:
            with self.opener.open(request, timeout=60) as response:
                return response.status, json.loads(response.read())
        except urllib.error.HTTPError as error:
            raw = error.read()
            try:
                return error.code, json.loads(raw)
            except ValueError:
                return error.code, {"detail": raw.decode("utf-8", "replace")[:200]}

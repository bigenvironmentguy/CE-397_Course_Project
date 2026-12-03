#!/usr/bin/env python3
"""GitHub push webhook → tools/deploy_demo.sh for the CE-397 hosted demo."""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import subprocess
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SECRET_FILE = ROOT / ".deploy_webhook_secret"
DEPLOY_SCRIPT = ROOT / "tools" / "deploy_demo.sh"
PENDING_FILE = ROOT / "tools" / "pending_editors.json"
HOST = os.environ.get("CE397_DEPLOY_HOST", "127.0.0.1")
PORT = int(os.environ.get("CE397_DEPLOY_PORT", "5010"))
EXPECTED_REPO = os.environ.get("CE397_DEPLOY_REPO", "bigenvironmentguy/CE-397_Course_Project")


def load_secret() -> bytes:
    return SECRET_FILE.read_text().strip().encode()


def verify_signature(body: bytes, header: str | None, secret: bytes) -> bool:
    if not header or not header.startswith("sha256="):
        return False
    digest = hmac.new(secret, body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(header, "sha256=" + digest)


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt: str, *args) -> None:
        print(f"[ce397-deploy] {self.address_string()} - {fmt % args}")

    def _send(self, code: int, payload: dict) -> None:
        data = json.dumps(payload).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self) -> None:
        if self.path in ("/", "/health", "/api/ce397-deploy", "/api/ce397-deploy/"):
            self._send(200, {"ok": True, "service": "ce397-deploy"})
            return
        self._send(404, {"ok": False, "error": "not found"})

    def do_OPTIONS(self) -> None:
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "POST, GET, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, X-Hub-Signature-256, X-GitHub-Event")
        self.end_headers()

    def do_POST(self) -> None:
        if not self.path.startswith("/api/ce397-deploy"):
            self._send(404, {"ok": False, "error": "not found"})
            return

        length = int(self.headers.get("Content-Length", "0"))
        body = self.rfile.read(length)

        # Public claim form: invite allowlisted editors by GitHub username.
        if self.path.rstrip("/").endswith("/claim"):
            self._handle_claim(body)
            return

        secret = load_secret()
        signature = self.headers.get("X-Hub-Signature-256")
        if not verify_signature(body, signature, secret):
            self._send(401, {"ok": False, "error": "bad signature"})
            return

        event = self.headers.get("X-GitHub-Event", "")
        if event == "ping":
            self._send(200, {"ok": True, "pong": True})
            return
        if event != "push":
            self._send(200, {"ok": True, "ignored": event})
            return

        try:
            payload = json.loads(body.decode())
        except json.JSONDecodeError:
            self._send(400, {"ok": False, "error": "invalid json"})
            return

        repo = payload.get("repository", {}).get("full_name", "")
        ref = payload.get("ref", "")
        if repo != EXPECTED_REPO:
            self._send(200, {"ok": True, "ignored": f"repo {repo}"})
            return
        if ref != "refs/heads/main":
            self._send(200, {"ok": True, "ignored": f"ref {ref}"})
            return

        threading.Thread(target=run_deploy, daemon=True).start()
        self._send(202, {"ok": True, "deploying": True, "site": "https://lucasruda.works/ce397-demo/"})

    def _handle_claim(self, body: bytes) -> None:
        try:
            payload = json.loads(body.decode() or "{}")
        except json.JSONDecodeError:
            self._send(400, {"ok": False, "error": "invalid json"})
            return

        email = str(payload.get("email", "")).strip().lower()
        username = str(payload.get("username", "")).strip().lstrip("@")
        pending = json.loads(PENDING_FILE.read_text())
        allowed = {item.lower() for item in pending.get("allowed_emails", [])}
        repo = pending.get("repo", EXPECTED_REPO)

        if email not in allowed:
            self._send(403, {"ok": False, "error": "email not on invite list"})
            return
        if not username or any(ch for ch in username if not (ch.isalnum() or ch in "-_")):
            self._send(400, {"ok": False, "error": "invalid GitHub username"})
            return

        result = subprocess.run(
            [
                "gh", "api", "--method", "PUT",
                f"repos/{repo}/collaborators/{username}",
                "-f", "permission=push",
            ],
            capture_output=True,
            text=True,
        )
        if result.returncode != 0:
            detail = (result.stderr or result.stdout or "gh invite failed").strip()
            self._send(502, {"ok": False, "error": detail[:300]})
            return

        claims = pending.setdefault("claims", [])
        claims.append({"email": email, "username": username})
        PENDING_FILE.write_text(json.dumps(pending, indent=2) + "\n")
        self._send(200, {"ok": True, "invited": username, "repo": repo})


def run_deploy() -> None:
    print("[ce397-deploy] starting deploy_demo.sh")
    result = subprocess.run(["bash", str(DEPLOY_SCRIPT)], cwd=str(ROOT))
    print(f"[ce397-deploy] deploy exit={result.returncode}")


def main() -> None:
    if not SECRET_FILE.exists():
        raise SystemExit(f"Missing {SECRET_FILE}")
    if not DEPLOY_SCRIPT.exists():
        raise SystemExit(f"Missing {DEPLOY_SCRIPT}")
    DEPLOY_SCRIPT.chmod(DEPLOY_SCRIPT.stat().st_mode | 0o111)
    server = ThreadingHTTPServer((HOST, PORT), Handler)
    print(f"[ce397-deploy] listening on {HOST}:{PORT}")
    server.serve_forever()


if __name__ == "__main__":
    main()

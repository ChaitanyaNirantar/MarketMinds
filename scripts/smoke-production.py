"""Local HTTP smoke test of production startup; no real keys or inference calls.

Run after npm run build and collectstatic, using the backend virtualenv.
This uses disposable data and reports local timings, never Render measurements.
"""
import json
import os
from pathlib import Path
import re
import secrets
import socket
import subprocess
import sys
import tempfile
import time
from urllib.error import HTTPError, URLError
from urllib.request import ProxyHandler, Request, build_opener


def main():
    root = Path(__file__).resolve().parent.parent
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    with tempfile.TemporaryDirectory(prefix="marketminds-smoke-") as tmp:
        # Whitelist the environment so user credentials cannot reach the worker.
        env = {k: v for k, v in os.environ.items() if k in {"PATH", "HOME", "TMPDIR", "LANG", "SYSTEMROOT"}}
        env.update(PYTHONUNBUFFERED="1", DJANGO_DEBUG="0", DJANGO_SECRET_KEY=secrets.token_urlsafe(48),
                   NEXORA_LOGIN_PASSWORD=secrets.token_urlsafe(20),
                   MARKETMINDS_DATABASE=str(Path(tmp) / "test.sqlite3"),
                   MARKETMINDS_MEDIA_ROOT=str(Path(tmp) / "uploads"),
                   EMBED_PROVIDER="cloudflare", AI_CHAT_PROVIDER="groq",
                   ALLOWED_HOSTS="127.0.0.1", DJANGO_TRUST_PROXY="1", BIND_HOST="127.0.0.1", PORT=str(port))
        opener = build_opener(ProxyHandler({}))
        base = f"http://127.0.0.1:{port}"

        def get(path):
            req = Request(base + path, headers={"X-Forwarded-Proto": "https"})
            return opener.open(req, timeout=2)

        log_path = Path(tmp) / "startup.log"
        with log_path.open("w") as log:
            started = time.monotonic()
            process = subprocess.Popen([sys.executable, "scripts/start-production.py"], cwd=root,
                                       env=env, stdout=log, stderr=log)
            try:
                deadline = started + 45
                while time.monotonic() < deadline:
                    if process.poll() is not None:
                        raise RuntimeError("Startup exited before health check.")
                    try:
                        with get("/api/health") as reply:
                            if json.load(reply).get("ok") is True:
                                break
                    except (URLError, OSError):
                        time.sleep(0.2)
                else:
                    raise RuntimeError("Startup did not become healthy within 45 seconds.")
                local_ready = round(time.monotonic() - started, 3)
                for path in ["/", "/login", "/schedule", "/campaigns/123", "/accounts/login/", "/static/web/site.css"]:
                    with get(path) as reply:
                        assert reply.status == 200, path
                with get("/login") as reply:
                    html = reply.read().decode()
                asset = re.search(r'src="(/assets/[^\"]+)"', html).group(1)
                with get(asset) as reply:
                    assert reply.status == 200
                for path in ["/api/missing", "/private_uploads/secret.txt"]:
                    try:
                        get(path)
                    except HTTPError as exc:
                        assert exc.code == 404
                    else:
                        raise AssertionError(path + " should return 404")
                print(json.dumps({"result": "passed", "local_start_to_health_seconds": local_ready,
                                  "environment": "local subprocess, not Docker or Render",
                                  "ai_inference": "not tested; no provider keys used"}))
            finally:
                process.terminate()
                try:
                    process.wait(timeout=15)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()
            # Missing keys should fail jobs safely, not take down the worker.
            assert "MarketMinds AI worker ready" in log_path.read_text(), "Worker did not start."


if __name__ == "__main__":
    main()

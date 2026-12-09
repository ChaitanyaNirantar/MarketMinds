"""Run the web server and one AI worker together on the Render demo instance.

Exit when either child dies so the platform can restart the entire service.
Signals terminate both process groups, including Gunicorn's worker.
"""
import os
from pathlib import Path
import signal
import subprocess
import sys
import time


def main():
    os.environ.setdefault("DJANGO_DEBUG", "0")
    root = Path(__file__).resolve().parent.parent
    os.chdir(root / "backend")
    manage = [sys.executable, "manage.py"]
    subprocess.run(manage + ["check"], check=True)
    subprocess.run(manage + ["migrate", "--noinput"], check=True)
    # Sample workspaces are optional. Never create a public, known-password
    # account or rewrite sample business data on an ordinary production boot.
    if os.environ.get("MARKETMINDS_SEED_SAMPLES", "0") == "1":
        subprocess.run(manage + ["seed_demo", "--keep"], check=True, stdout=subprocess.DEVNULL)
        subprocess.run(manage + ["seed_nexora"], check=True)

    children = []
    stopping = False

    def stop(_signum, _frame):
        nonlocal stopping
        stopping = True

    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    try:
        commands = [
            manage + ["run_ai_worker"],
            [sys.executable, "-m", "gunicorn", "config.wsgi:application",
             "--bind", f"{os.environ.get('BIND_HOST', '0.0.0.0')}:{os.environ.get('PORT', '8000')}",
             "--workers", "1", "--threads", "4", "--timeout", "60",
             "--access-logfile", "-", "--error-logfile", "-"],
        ]
        for command in commands:
            children.append(subprocess.Popen(command, start_new_session=True))
        while not stopping and all(child.poll() is None for child in children):
            time.sleep(0.5)
        return 0 if stopping else 1
    finally:
        for child in children:
            if child.poll() is None:
                os.killpg(child.pid, signal.SIGTERM)
        deadline = time.monotonic() + 10
        for child in children:
            try:
                child.wait(timeout=max(0.1, deadline - time.monotonic()))
            except subprocess.TimeoutExpired:
                os.killpg(child.pid, signal.SIGKILL)
                child.wait()


if __name__ == "__main__":
    sys.exit(main())

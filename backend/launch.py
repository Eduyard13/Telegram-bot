"""Start the container's API and, on Railway, supervise one polling process."""

import os
import signal
import subprocess
import sys
import time
from pathlib import Path
from urllib.error import URLError
from urllib.request import urlopen


def port():
    try:
        value = int(os.getenv("PORT", "3000"))
        if 1 <= value <= 65535:
            return value
    except ValueError:
        pass
    raise SystemExit("PORT must be an integer between 1 and 65535")


def healthcheck():
    with urlopen(f"http://127.0.0.1:{port()}/api/health", timeout=3) as response:
        return response.status == 200


def drop_privileges():
    if os.getuid() != 0:
        return

    from pwd import getpwnam

    user = getpwnam("lumiere")
    data = Path("/data")
    # Railway mounts a new volume as root. Change only the mount directory.
    os.chown(data, user.pw_uid, user.pw_gid, follow_symlinks=False)
    os.initgroups(user.pw_name, user.pw_gid)
    os.setgid(user.pw_gid)
    os.setuid(user.pw_uid)


def supervise(web_command):
    stopping = False

    def request_shutdown(signum, frame):
        nonlocal stopping
        stopping = True

    signal.signal(signal.SIGTERM, request_shutdown)
    signal.signal(signal.SIGINT, request_shutdown)
    children = [subprocess.Popen(web_command)]
    try:
        # Let FastAPI finish SQLite migration before the bot opens the volume.
        while not stopping and children[0].poll() is None:
            try:
                if healthcheck():
                    break
            except (URLError, TimeoutError):
                pass
            time.sleep(0.25)

        if stopping:
            return 0
        if children[0].poll() is not None:
            return 1
        children.append(subprocess.Popen([sys.executable, "-m", "bot"]))
        while not stopping:
            if any(child.poll() is not None for child in children):
                return 1
            time.sleep(0.25)
        return 0
    finally:
        for child in children:
            if child.poll() is None:
                child.terminate()
        deadline = time.monotonic() + 8
        for child in children:
            try:
                child.wait(timeout=max(0, deadline - time.monotonic()))
            except subprocess.TimeoutExpired:
                child.kill()
                child.wait()


def main():
    if sys.argv[1:] == ["--healthcheck"]:
        try:
            return 0 if healthcheck() else 1
        except (URLError, TimeoutError):
            return 1

    web_command = [sys.executable, "-m", "uvicorn", "backend.main:app",
                   "--host", "0.0.0.0", "--port", str(port())]
    drop_privileges()
    if os.getenv("RUN_TELEGRAM_BOT", "0") == "1":
        from .settings import Settings

        settings = Settings()
        if settings.mode != "production" or not settings.token or not settings.app_url:
            raise SystemExit("Polling requires APP_MODE=production, BOT_TOKEN and HTTPS APP_URL")
        return supervise(web_command)
    os.execv(sys.executable, web_command)


if __name__ == "__main__":
    sys.exit(main())

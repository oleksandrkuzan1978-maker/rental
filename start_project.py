"""Start the local Rental servers and open a page with development links."""

from __future__ import annotations

import os
from pathlib import Path
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import time
from urllib.error import URLError
from urllib.request import urlopen
import webbrowser


ROOT = Path(__file__).resolve().parent
FRONTEND = ROOT.parent / "rental-frontend"
BACKEND_URL = "http://127.0.0.1:8000"
FRONTEND_URL = "http://127.0.0.1:5173"
STARTUP_TIMEOUT = 60

START_PAGE = """<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Rental — Development</title>
  <style>
    body { font: 18px/1.6 system-ui, sans-serif; background: #f5f2eb;
      color: #263d32; margin: 0; padding: 28px; }
    main { max-width: 640px; margin: 8vh auto; }
    a { display: block; padding: 20px; margin: 16px 0; border-radius: 12px;
      background: white; color: inherit; text-decoration: none; border: 1px solid #d5d9d2; }
    a:hover, a:focus-visible { outline: 3px solid #708b76; }
    small { display: block; overflow-wrap: anywhere; }
  </style>
</head>
<body><main>
  <h1>Rental</h1><p>Both development servers are running. Choose where to go.</p>
  <a href="http://127.0.0.1:5173"><strong>Website</strong><small>http://127.0.0.1:5173</small></a>
  <a href="http://127.0.0.1:8000"><strong>Backend</strong><small>http://127.0.0.1:8000</small></a>
  <a href="http://127.0.0.1:8000/swagger/"><strong>Swagger</strong><small>http://127.0.0.1:8000/swagger/</small></a>
  <p>Keep the terminal open. Press Ctrl+C there to stop both servers.</p>
</main></body></html>
"""


def require_free_port(port: int) -> None:
    """Reject occupied ports without interfering with an existing server."""
    with socket.socket() as connection:
        connection.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 0)
        try:
            connection.bind(("127.0.0.1", port))
        except OSError as error:
            raise RuntimeError(
                f"Port {port} is unavailable. Stop the existing server and try again."
            ) from error


def wait_until_ready(processes: list[subprocess.Popen], urls: list[str]) -> None:
    """Wait for HTTP readiness and stop waiting if either child exits."""
    pending = set(urls)
    deadline = time.monotonic() + STARTUP_TIMEOUT
    while pending:
        if any(process.poll() is not None for process in processes):
            raise RuntimeError("A server stopped during startup. Check its output above.")
        if time.monotonic() >= deadline:
            raise RuntimeError("Server startup timed out: " + ", ".join(sorted(pending)))
        for url in tuple(pending):
            try:
                with urlopen(url, timeout=1) as response:
                    if response.status == 200:
                        pending.remove(url)
            except (URLError, OSError):
                pass
        if pending:
            time.sleep(0.3)


def stop_server(process: subprocess.Popen) -> None:
    """Stop an owned process and its descendants without touching other servers."""
    if process.poll() is not None:
        return
    if os.name == "nt":
        subprocess.run(
            ["taskkill", "/PID", str(process.pid), "/T", "/F"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=subprocess.CREATE_NO_WINDOW,
            check=False,
        )
    else:
        try:
            os.killpg(process.pid, signal.SIGTERM)
        except ProcessLookupError:
            return
    try:
        process.wait(timeout=5)
    except subprocess.TimeoutExpired:
        if os.name != "nt":
            os.killpg(process.pid, signal.SIGKILL)
        else:
            process.kill()
        process.wait()


def main() -> int:
    """Launch Django and Vite, open the chooser, and supervise both servers."""
    processes: list[subprocess.Popen] = []
    try:
        python = ROOT / (".venv/Scripts/python.exe" if os.name == "nt" else ".venv/bin/python")
        vite = FRONTEND / "node_modules/vite/bin/vite.js"
        node = shutil.which("node")
        if not (ROOT / "manage.py").is_file() or not python.is_file():
            raise RuntimeError("Place this script in rental and create its .venv first.")
        if node is None or not vite.is_file():
            raise RuntimeError("Install Node.js and run npm install in rental-frontend first.")
        for port in (8000, 5173):
            require_free_port(port)

        options = (
            {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP}
            if os.name == "nt" else {"start_new_session": True}
        )
        processes.append(subprocess.Popen(
            [str(python), "manage.py", "runserver", "127.0.0.1:8000"],
            cwd=ROOT, **options,
        ))
        processes.append(subprocess.Popen(
            [node, str(vite), "--host", "127.0.0.1", "--port", "5173", "--strictPort"],
            cwd=FRONTEND,
            env={**os.environ, "BACKEND_TARGET": BACKEND_URL},
            **options,
        ))
        print("Waiting for Django and Vite...", flush=True)
        wait_until_ready(processes, [BACKEND_URL, FRONTEND_URL])

        with tempfile.TemporaryDirectory(prefix="rental-launcher-") as temporary:
            page = Path(temporary) / "index.html"
            page.write_text(START_PAGE, encoding="utf-8")
            print(f"Website: {FRONTEND_URL}\nBackend: {BACKEND_URL}\nSwagger: {BACKEND_URL}/swagger/", flush=True)
            if not webbrowser.open(page.as_uri(), new=2):
                print(f"Open the chooser manually: {page.as_uri()}", flush=True)
            print("Press Ctrl+C to stop both servers.", flush=True)
            while True:
                if any(process.poll() is not None for process in processes):
                    raise RuntimeError("A server stopped. Shutting down the other server.")
                time.sleep(0.5)
    except KeyboardInterrupt:
        print("\nStopping Rental...", flush=True)
        return 0
    except (OSError, RuntimeError) as error:
        print(f"Startup failed: {error}", file=sys.stderr)
        return 1
    finally:
        for process in reversed(processes):
            stop_server(process)


if __name__ == "__main__":
    raise SystemExit(main())

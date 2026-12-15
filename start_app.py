"""Launch the SAHA / EXO-SCOPE app and open it in a browser."""

from __future__ import annotations

import socket
import threading
import time
import urllib.error
import urllib.request
import webbrowser

import uvicorn

HOST = "127.0.0.1"
FIRST_PORT = 8000
LAST_PORT = 8010


def find_available_port() -> int:
    """Use port 8000 when available, otherwise choose the next free local port."""
    for port in range(FIRST_PORT, LAST_PORT + 1):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as server_socket:
            try:
                server_socket.bind((HOST, port))
            except OSError:
                continue
            return port
    raise RuntimeError(f"No available port between {FIRST_PORT} and {LAST_PORT}.")


def open_browser_when_ready(url: str) -> None:
    """Wait for FastAPI to respond before opening the frontend."""
    health_url = f"{url}/api/health"
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    for _ in range(50):
        try:
            with opener.open(health_url, timeout=1) as response:
                if response.status == 200:
                    webbrowser.open_new_tab(url)
                    return
        except (OSError, urllib.error.URLError):
            time.sleep(0.2)


if __name__ == "__main__":
    port = find_available_port()
    url = f"http://{HOST}:{port}/"
    print(f"Starting SAHA / EXO-SCOPE at {url}")
    threading.Thread(target=open_browser_when_ready, args=(url,), daemon=True).start()
    uvicorn.run("backend.app:app", host=HOST, port=port, reload=False)

"""Desktop entry point. The unmodified Daymark application owns every API route."""
import argparse
import ctypes
import os
from pathlib import Path
import socket
import sqlite3
import threading
from http.server import ThreadingHTTPServer
from server import Workbench, handler

TITLE = "Daymark Workbench"
MUTEX = r"Local\DaymarkWorkbench.Desktop.v1"


def desktop_lock():
    from ctypes import wintypes
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.CreateMutexW.argtypes = [ctypes.c_void_p, wintypes.BOOL, wintypes.LPCWSTR]
    k.CreateMutexW.restype = wintypes.HANDLE
    handle = k.CreateMutexW(None, False, MUTEX)
    if not handle:
        raise ctypes.WinError(ctypes.get_last_error())
    if ctypes.get_last_error() == 183:
        raise RuntimeError("Daymark is already running. Return to its browser tab, or open the local address printed in its Daymark console.")
    return handle  # held until this process exits


class PrivateServer(ThreadingHTTPServer):
    allow_reuse_address = os.name != "nt"
    def server_bind(self):
        if os.name == "nt":
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()


def run(args):
    os.environ.pop("DAYMARK_CONTAINER", None)
    if os.name == "nt":
        _mutex_handle = desktop_lock()
        ctypes.windll.kernel32.SetConsoleTitleW(TITLE + " | Close this window to stop")
    # Reserve the loopback socket first. An occupied port must not run jobs,
    # open a third-party tab or cause a connection to our data directory.
    preferred = args.port or 4867
    try:
        listener = PrivateServer(("127.0.0.1", preferred), None)
    except OSError as exc:
        unavailable = getattr(exc, "winerror", None) in {10048,10013} or exc.errno == 98
        if args.port is not None or not unavailable:
            raise
        # A closed Windows connection can keep its old port reserved. A new
        # loopback-only socket avoids send-to-stranger and restart races.
        listener = PrivateServer(("127.0.0.1", 0), None)
    with listener as http:
        app = Workbench(Path(args.data) / "workbench.sqlite3")
        http.RequestHandlerClass = handler(app)
        stop = threading.Event()
        def tick():
            while not stop.is_set():
                try:
                    app.tick()
                    for _ in range(4):
                        if app.queue.run_one() is None: break
                except sqlite3.Error:
                    pass
                stop.wait(3)
        worker = threading.Thread(target=tick, daemon=True)
        worker.start()
        url = f"http://127.0.0.1:{http.server_port}/"
        print("Daymark Workbench is ready: " + url, flush=True)
        print("Leave this window open for your routines. Close it or press Ctrl+C to stop.", flush=True)
        if not args.no_browser:
            try:
                os.startfile(url)
            except (OSError, AttributeError):
                print("Open the address above in your browser.", flush=True)
        try:
            http.serve_forever()
        finally:
            stop.set()
            worker.join(timeout=1)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--data", default=os.environ.get("DAYMARK_DATA", str(Path.home() / ".daymark-workbench")))
    p.add_argument("--port", type=int, help="require this exact port, otherwise prefer 4867")
    p.add_argument("--no-browser", action="store_true", help="Do not open a browser or show an error dialog")
    args = p.parse_args()
    if args.port is not None and not 1 <= args.port <= 65535:
        p.error("Choose a port from 1 to 65535.")
    try:
        run(args)
    except KeyboardInterrupt:
        return 0
    except (OSError, RuntimeError, sqlite3.Error) as exc:
        if isinstance(exc, OSError) and (getattr(exc, "winerror", None) in {10048,10013} or exc.errno == 98):
            text = f"Port {args.port or 4867} is unavailable. Close the other service or choose another port in the launcher."
        else:
            text = str(exc)
        print("Daymark could not start: " + text, flush=True)
        if os.name == "nt" and not args.no_browser:
            ctypes.windll.user32.MessageBoxW(None, text, TITLE, 0x10)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

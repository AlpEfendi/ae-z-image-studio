"""Start the Z-Image Studio server on 127.0.0.1 (never on other network interfaces).

Usage: python run_server.py [--port 7860]
Normally started by launcher.py (start-studio.bat), which also picks a free port.
"""
import argparse
import json
import os
import secrets
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

# pythonw.exe has no console: give the libraries somewhere harmless to write
if sys.stdout is None or sys.stderr is None:
    log_dir = HERE.parent / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    _f = open(log_dir / "server.out.log", "a", encoding="utf-8", buffering=1)
    sys.stdout = sys.stdout or _f
    sys.stderr = sys.stderr or _f


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=7860)
    ap.add_argument("--open-browser", action="store_true", help="open the default browser when the server is ready")
    a = ap.parse_args()
    token = os.environ.get("ZSTUDIO_TOKEN") or secrets.token_hex(16)
    os.environ["ZSTUDIO_TOKEN"] = token

    import atexit
    import logging
    import signal
    import uvicorn
    from zstudio.config import SERVER_STATE
    from zstudio.app import _setup_logging
    _setup_logging()
    lg = logging.getLogger("zstudio.server")
    lg.info("run_server pid %d port %d exe %s", os.getpid(), a.port, sys.executable)
    atexit.register(lambda: lg.info("run_server pid %d exiting", os.getpid()))
    for name in ("SIGINT", "SIGTERM", "SIGBREAK"):
        sig = getattr(signal, name, None)
        if sig is not None:
            try:
                prev = signal.getsignal(sig)
                def _h(signum, frame, _name=name, _prev=prev):
                    lg.warning("run_server received %s", _name)
                    if callable(_prev):
                        _prev(signum, frame)
                    else:
                        raise SystemExit(0)
                signal.signal(sig, _h)
            except (OSError, ValueError):
                pass

    SERVER_STATE.write_text(json.dumps({"pid": os.getpid(), "port": a.port, "token": token,
                                        "started": time.time(), "script": str(Path(__file__).resolve())}),
                            encoding="utf-8")
    if a.open_browser:
        import threading
        import urllib.request

        def _open_when_ready():
            url = "http://127.0.0.1:%d" % a.port
            opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
            for _ in range(120):
                try:
                    opener.open(url + "/api/health", timeout=1).read()
                    break
                except Exception:
                    time.sleep(0.5)
            try:
                from zstudio import appwindow
                from zstudio.config import settings as _settings
                how = appwindow.open_ui(url, bool(_settings.get("app_window")), lg.warning)
                lg.info("ui opened (%s): %s", how, url)
            except Exception as e:  # noqa: BLE001
                lg.warning("could not open the browser: %r", e)
        threading.Thread(target=_open_when_ready, daemon=True).start()

    try:
        uvicorn.run("zstudio.app:app", host="127.0.0.1", port=a.port, log_level="warning", access_log=False,
                    workers=1, reload=False, timeout_graceful_shutdown=5)
    finally:
        try:
            st = json.loads(SERVER_STATE.read_text(encoding="utf-8"))
            if st.get("pid") == os.getpid():
                SERVER_STATE.unlink()
        except (OSError, ValueError):
            pass


if __name__ == "__main__":
    main()

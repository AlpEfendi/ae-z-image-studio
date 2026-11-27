"""Open the Studio UI in its own app window (no tabs, no address bar) instead of a browser tab.

Uses the Chromium "--app=<url>" mode of Microsoft Edge (always present on Windows 10/11) or Google
Chrome. The URL is a fixed local address built by the caller; the browser is started with an argument
list (shell=False). If neither browser is found, the default browser opens the URL as before.
"""
from __future__ import annotations

import os
import subprocess
import webbrowser
from pathlib import Path


def _candidates():
    roots = [os.environ.get(k) for k in ("PROGRAMFILES(X86)", "PROGRAMFILES", "LOCALAPPDATA")]
    rels = [Path("Microsoft/Edge/Application/msedge.exe"), Path("Google/Chrome/Application/chrome.exe")]
    for rel in rels:                      # Edge first: it ships with Windows
        for root in roots:
            if root:
                yield Path(root) / rel


def find_app_browser():
    for p in _candidates():
        if p.is_file():
            return p
    return None


def open_ui(url: str, app_window: bool = True, log=None) -> str:
    """Return how the UI was opened: "app:<exe>", "default" or raise if nothing worked."""
    if not url.startswith("http://127.0.0.1:"):
        raise ValueError("only the local Studio URL may be opened")
    if app_window and os.name == "nt":
        exe = find_app_browser()
        if exe:
            try:
                flags = getattr(subprocess, "DETACHED_PROCESS", 0) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
                subprocess.Popen([str(exe), "--app=" + url, "--window-size=1500,950"],  # noqa: S603 (fixed args)
                                 shell=False, close_fds=True, creationflags=flags,
                                 stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                return "app:" + exe.name
            except OSError as e:
                if log:
                    log("app window failed (%r); falling back to the default browser" % (e,))
    if os.name == "nt":
        os.startfile(url)  # noqa: S606 (fixed local URL)
    else:
        webbrowser.open(url)
    return "default"

"""start / stop / status for Z-Image Studio (used by start-studio.bat and stop-studio.bat).

* start: one instance only. If a healthy Studio is already running, it just opens the browser.
         Port 7860 is preferred; if it is taken, the next free port up to 7899 is used and printed.
* stop:  asks the Studio to shut down (it cancels a running generation and waits for sd-cli.exe to exit).
         Falls back to ending only the process recorded in studio/data/server.json, after checking that its
         command line is this Studio's run_server.py. Other Python / Node programs are never touched.
"""
import json
import os
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
import webbrowser
from pathlib import Path

HERE = Path(__file__).resolve().parent
STUDIO = HERE.parent
STATE = STUDIO / "data" / "server.json"
SETTINGS = STUDIO / "config" / "settings.json"
LOGS = STUDIO / "logs"


# Never send local health checks through a system/HTTP proxy (Windows urllib reads the system proxy settings).
_LOCAL = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def say(msg):
    print(msg, flush=True)
    trace(msg)


def trace(msg):
    try:
        LOGS.mkdir(parents=True, exist_ok=True)
        with open(LOGS / "launcher.log", "a", encoding="utf-8") as f:
            f.write("%s [%d] %s\n" % (time.strftime("%Y-%m-%d %H:%M:%S"), os.getpid(), msg))
    except OSError:
        pass


def spawn_windows(cmd, cwd):
    """Start the server so that it does not belong to this console window.

    1) WMI Win32_Process.Create: the process is created by the WMI service, outside the window's job and console;
    2) CreateProcess with BREAKAWAY_FROM_JOB; 3) plain detached process (then the window must stay open).
    Returns 'wmi' | 'breakaway' | 'tied'.
    """
    line = subprocess.list2cmdline(cmd)
    ps = ("$r = Invoke-CimMethod -ClassName Win32_Process -MethodName Create -Arguments @{CommandLine=%s; CurrentDirectory=%s};"
          " Write-Output (\"{0} {1}\" -f $r.ReturnValue, $r.ProcessId)") % (_psq(line), _psq(cwd))
    try:
        r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", ps], capture_output=True,
                           text=True, timeout=30, creationflags=0x08000000)
        parts = (r.stdout or "").split()
        trace("wmi create: rc=%s out=%r err=%r" % (r.returncode, (r.stdout or "").strip(), (r.stderr or "").strip()[:300]))
        if r.returncode == 0 and parts and parts[0] == "0":
            return "wmi"
    except (OSError, subprocess.SubprocessError) as e:
        trace("wmi create failed: %r" % e)
    base = 0x00000008 | 0x00000200 | 0x08000000   # DETACHED_PROCESS | NEW_PROCESS_GROUP | NO_WINDOW
    try:
        subprocess.Popen(cmd, cwd=cwd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         creationflags=base | 0x01000000, close_fds=True)   # CREATE_BREAKAWAY_FROM_JOB
        return "breakaway"
    except OSError as e:
        trace("breakaway failed: %r" % e)
    subprocess.Popen(cmd, cwd=cwd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                     creationflags=base, close_fds=True)
    return "tied"


def _psq(text):
    return "'" + str(text).replace("'", "''") + "'"


def read_state():
    try:
        return json.loads(STATE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def settings():
    try:
        return json.loads(SETTINGS.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def health(port, timeout=1.5):
    try:
        with _LOCAL.open("http://127.0.0.1:%d/api/health" % port, timeout=timeout) as r:
            d = json.loads(r.read().decode("utf-8"))
            return d if d.get("app") == "Z-Image Studio" else None
    except (urllib.error.URLError, OSError, ValueError):
        return None


def port_free(port):
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    if os.name != "nt":                        # like uvicorn: a socket in TIME_WAIT does not block a new server
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    try:
        s.bind(("127.0.0.1", port))
        return True
    except OSError:
        return False
    finally:
        s.close()


def is_our_process(pid):
    try:
        import psutil
        p = psutil.Process(pid)
        cmd = " ".join(p.cmdline())
        return "run_server.py" in cmd and str(HERE).lower() in cmd.lower()
    except Exception:
        return False


def open_browser(url):
    """Open the UI in its own app window (Edge/Chrome --app), else the default browser; every attempt is logged."""
    if settings().get("app_window", True):
        try:
            sys.path.insert(0, str(HERE))
            from zstudio import appwindow
            how = appwindow.open_ui(url, True, trace)
            trace("open ui via %s" % how)
            say("Uygulama penceresi aciliyor / opening the app window: %s" % url)
            return True
        except Exception as e:                    # noqa: BLE001 - fall back to the plain browser below
            trace("app window failed: %r" % (e,))
    for name, fn in (("startfile", lambda: os.startfile(url)) if os.name == "nt" else ("webbrowser", lambda: webbrowser.open(url)),
                     ("explorer", lambda: subprocess.Popen(["explorer.exe", url])) if os.name == "nt" else ("none", lambda: None)):
        try:
            trace("open browser via %s" % name)
            fn()
            say("Tarayici aciliyor / opening browser: %s" % url)
            return True
        except Exception as e:                        # noqa: BLE001 - try the next way
            trace("open browser via %s failed: %r" % (name, e))
    say("Tarayiciyi acin / open in your browser: %s" % url)
    return False


def start(open_browser_after=True):
    st = read_state()
    if st and is_our_process(st["pid"]) and not health(st["port"]):
        for _ in range(30):                       # a Studio that is still starting up: wait for it, never start a second one
            time.sleep(0.5)
            if health(st["port"]):
                break
    if st and health(st["port"]) and is_our_process(st["pid"]):
        url = "http://127.0.0.1:%d" % st["port"]
        say("Z-Image Studio zaten calisiyor / already running: %s" % url)
        if open_browser_after and settings().get("open_browser", True):
            open_browser(url)
        return 0
    pref = int(settings().get("port", 7860))
    port = next((p for p in [pref] + list(range(7860, 7900)) if port_free(p)), None)
    if port is None:
        say("HATA / ERROR: 7860-7899 arasinda bos port yok. Bir portu bosaltip tekrar deneyin.")
        return 2
    if port != pref:
        say("BILGI: %d portu kullanimda; %d portu kullanilacak. / Port %d busy; using %d." % (pref, port, pref, port))
    LOGS.mkdir(parents=True, exist_ok=True)
    exe = Path(sys.executable)
    pyw = exe.with_name("pythonw.exe")
    runner = str(pyw if (os.name == "nt" and pyw.is_file()) else exe)
    cmd = [runner, str(HERE / "run_server.py"), "--port", str(port)]
    if os.name == "nt" and open_browser_after and settings().get("open_browser", True):
        cmd.append("--open-browser")              # the detached server opens the browser itself once it is ready
    tied = False
    how = None
    if os.name == "nt":
        how = spawn_windows(cmd, str(HERE))
        trace("server spawned via %s: %s" % (how, cmd))
        tied = how == "tied"
    else:
        out = open(LOGS / "server.out.log", "a", encoding="utf-8")
        subprocess.Popen(cmd, cwd=str(HERE), stdout=out, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                         start_new_session=True, close_fds=True)
    say("Baslatiliyor / starting on http://127.0.0.1:%d ..." % port)
    for _ in range(120):
        time.sleep(0.5)
        if health(port):
            url = "http://127.0.0.1:%d" % port
            say("HAZIR / READY: %s" % url)
            if open_browser_after and settings().get("open_browser", True) and (os.name != "nt" or how != "wmi"):
                open_browser(url)
            if tied:
                say("NOT: Bu pencere acik kalmali; kapatirsaniz Studio da kapanir. / Keep this window open.")
                return 3
            return 0
    say("HATA / ERROR: sunucu 60 saniyede yanit vermedi. Log: %s" % (LOGS / "server.out.log"))
    return 1


def stop():
    st = read_state()
    if not st:
        say("Z-Image Studio calismiyor / not running.")
        return 0
    pid, port = st.get("pid"), st.get("port")
    if health(port):
        try:
            req = urllib.request.Request("http://127.0.0.1:%d/api/shutdown" % port, data=b"{}", method="POST",
                                         headers={"X-Studio-Token": st.get("token", ""), "Content-Type": "application/json"})
            _LOCAL.open(req, timeout=5).read()
        except (urllib.error.URLError, OSError):
            pass
    for _ in range(60):
        if not is_our_process(pid):
            break
        time.sleep(0.5)
    if is_our_process(pid):
        import psutil
        p = psutil.Process(pid)
        for c in p.children(recursive=True):
            try:
                c.kill()
            except psutil.Error:
                pass
        p.kill()
        say("Sunucu zorla kapatildi / server process ended.")
    try:
        STATE.unlink()
    except OSError:
        pass
    say("Z-Image Studio durduruldu / stopped.")
    return 0


def start_after(pid):
    """Used by the in-app restart: wait until the old server has exited, then start a new one."""
    try:
        import psutil
        psutil.Process(int(pid)).wait(timeout=40)
    except Exception:
        pass
    for _ in range(40):                          # the port is released a moment after the process ends
        st = read_state()
        if not st or not is_our_process(st.get("pid", -1)):
            break
        time.sleep(0.5)
    pref = int(settings().get("port", 7860))
    for _ in range(60):                          # keep the same port: wait until the old socket is released
        if port_free(pref):
            break
        time.sleep(0.5)
    trace("restart: old server %s gone, starting" % pid)
    return start(open_browser_after=False)


def status():
    st = read_state()
    if st and health(st["port"]):
        say("RUNNING http://127.0.0.1:%d pid %s" % (st["port"], st["pid"]))
        return 0
    say("NOT RUNNING")
    return 1


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "start"
    if cmd == "serve":                            # desktop app (studio/desktop): start without opening a browser
        sys.exit(start(open_browser_after=False))
    if cmd == "start-after" and len(sys.argv) > 2:
        sys.exit(start_after(sys.argv[2]))
    sys.exit({"start": start, "stop": stop, "status": status}.get(cmd, status)())

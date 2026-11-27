//! Z-Image Studio desktop app: a native window (WebView2) around the local Studio server.
//! The Python server keeps doing all the work; this program only starts it with `launcher.py serve`,
//! shows it in a window, and stops it with `launcher.py stop` when the window closes, but only if it
//! started the server itself (a Studio started by start-studio.bat keeps running).
#![windows_subsystem = "windows"]

use std::os::windows::process::CommandExt;
use std::path::{Path, PathBuf};
use std::process::Command;
use std::sync::atomic::{AtomicBool, Ordering};

use tauri::{RunEvent, WebviewUrl, WebviewWindow, WebviewWindowBuilder};

const NO_WINDOW: u32 = 0x0800_0000;
static OWNED: AtomicBool = AtomicBool::new(false);

/// The repository folder: the exe lives in it (or below it, in target\release while developing).
fn root() -> Option<PathBuf> {
    let exe = std::env::current_exe().ok()?;
    exe.ancestors().map(Path::to_path_buf)
        .find(|d| d.join("studio").join("backend").join("launcher.py").is_file())
}

/// Run `launcher.py <cmd>` with the Studio's own Python, without a console window; returns the exit code.
fn launcher(root: &Path, cmd: &str) -> i32 {
    Command::new(root.join(r"studio\.venv\Scripts\pythonw.exe"))
        .arg(root.join(r"studio\backend\launcher.py"))
        .arg(cmd)
        .current_dir(root)
        .creation_flags(NO_WINDOW)
        .status()
        .map(|s| s.code().unwrap_or(1))
        .unwrap_or(-1)
}

fn port(root: &Path) -> u16 {
    std::fs::read_to_string(root.join(r"studio\data\server.json")).ok()
        .and_then(|t| serde_json::from_str::<serde_json::Value>(&t).ok())
        .and_then(|v| v["port"].as_u64())
        .map_or(7860, |p| p as u16)
}

fn show_error(win: &WebviewWindow, text: &str) {
    let js = format!("document.body.classList.add('err');document.getElementById('msg').textContent={};",
                     serde_json::Value::from(text));
    let _ = win.eval(&js);
}

fn bring_up(win: WebviewWindow, root: Option<PathBuf>) {
    let Some(root) = root else {
        return show_error(&win, "AE Z-Image Studio klasörü bulunamadı.\nUygulamayı depo klasöründen yeniden derleyin (build-desktop-app.bat).");
    };
    if !root.join(r"studio\.venv\Scripts\pythonw.exe").is_file() {
        return show_error(&win, "AE Z-Image Studio henüz kurulmamış.\nÖnce setup-studio.bat dosyasını çalıştırın.");
    }
    // status 0 = a healthy Studio is already running: show it, and leave it running when the window closes
    if launcher(&root, "status") != 0 {
        OWNED.store(true, Ordering::SeqCst);
        let rc = launcher(&root, "serve");
        if rc != 0 && rc != 3 {
            return show_error(&win, &format!("AE Z-Image Studio başlatılamadı (kod {rc}).\nLog: {}",
                                             root.join(r"studio\logs\studio.log").display()));
        }
    }
    let url = format!("http://127.0.0.1:{}/", port(&root));
    let _ = win.navigate(url.parse().expect("local url"));
    let _ = win.unminimize(); // started from a background program (the setup), Windows may open it minimised
    let _ = win.set_focus();
}

fn main() {
    let root = root();
    let app = tauri::Builder::default()
        .setup({
            let root = root.clone();
            move |app| {
                let mut b = WebviewWindowBuilder::new(app, "main", WebviewUrl::App("index.html".into()))
                    .title("AE Z-Image Studio")
                    .inner_size(1500.0, 950.0)
                    .min_inner_size(900.0, 600.0)
                    .center();
                // set the window icon itself: without it the taskbar shows Windows' cached icon of this exe path,
                // which kept the old "Z" logo
                if let Some(i) = app.default_window_icon() {
                    b = b.icon(i.clone())?;
                }
                if let Some(r) = &root {
                    // keep the WebView2 profile inside the Studio folder, like everything else
                    b = b.data_directory(r.join(r"studio\data\webview"));
                }
                let win = b.build()?;
                let root = root.clone();
                std::thread::spawn(move || bring_up(win, root));
                Ok(())
            }
        })
        .build(tauri::generate_context!())
        .expect("Z-Image Studio window");
    app.run(move |_, ev| {
        if let RunEvent::Exit = ev {
            if OWNED.load(Ordering::SeqCst) {
                if let Some(r) = &root {
                    launcher(r, "stop"); // cancels a running generation and waits for sd-cli to exit
                }
            }
        }
    });
}

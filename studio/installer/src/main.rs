//! AE Z-Image Studio setup wizard (Rust + Tauri).
//!
//! Downloads everything; nothing large is inside this exe:
//!   1. checks Git, Python 3.10+ and the Visual C++ runtime (installs missing ones with winget),
//!   2. clones the original repository (alexturkey/z-image-turbo-pascal-4gb) into <chosen>\z-image-turbo-pascal-4gb,
//!      or, when that folder already holds the repository, fast-forwards it and keeps everything already there,
//!   3. runs the original `scripts/setup.py` (models, and on Pascal also its engine and cuDNN; files with the right
//!      sha256 are skipped, half downloads resume),
//!   4. downloads the engine for newer NVIDIA cards and the Studio package from this app's GitHub release
//!      (addresses and sha256 pinned in release.json),
//!   5. prepares the Studio's own Python environment, writes its engine setting, makes one test picture,
//!      creates the desktop shortcut and opens the app.
#![windows_subsystem = "windows"]

use std::io::Read;
use std::os::windows::process::CommandExt;
use std::path::{Path, PathBuf};
use std::process::{Command, Stdio};
use std::sync::{Arc, Mutex};

use base64::Engine as _;
use serde::{Deserialize, Serialize};
use serde_json::{json, Value};
use sha2::{Digest, Sha256};
use tauri::{AppHandle, Emitter};
use tauri_plugin_dialog::DialogExt;

const UPSTREAM: &str = "https://github.com/alexturkey/z-image-turbo-pascal-4gb.git";
const FOLDER: &str = "z-image-turbo-pascal-4gb";
const APP_EXE: &str = "AE Z-Image Studio.exe";
const RELEASE: &str = include_str!("../release.json");
const NO_WINDOW: u32 = 0x0800_0000;

// ---------------------------------------------------------------- system info

#[derive(Serialize, Clone, Default)]
struct Plan {
    engine: String,   // pascal | sm120 | turing-ada | none
    tested: bool,
    note: String,     // short reason, shown to the user
    driver_ok: bool,
}

#[derive(Serialize, Default)]
struct Info {
    gpu: String,
    vram_mib: u64,
    cc: String,
    driver: String,
    cuda_max: String,
    cpu: String,
    ram_gb: u64,
    os: String,
    plan: Plan,
    default_parent: String,
    release_ready: bool,
}

fn out(cmd: &str, args: &[&str]) -> Option<String> {
    let o = Command::new(cmd).args(args).creation_flags(NO_WINDOW).stdin(Stdio::null()).output().ok()?;
    o.status.success().then(|| String::from_utf8_lossy(&o.stdout).into_owned())
}

fn ps(script: &str) -> Option<String> {
    out("powershell", &["-NoProfile", "-NonInteractive", "-Command", script])
}

fn num(s: &str) -> f32 {
    s.trim().parse().unwrap_or(0.0)
}

/// Which engine fits this card. Pascal (6.1) uses the original repository's engine; RTX 50 (12.x) the sm120 build
/// measured on the developer's RTX 5060 Laptop; Turing to Ada (7.5 to 8.9, and newer through PTX) one build that
/// was not tested on those cards.
fn plan_for(cc: f32, vram: u64, cuda_max: f32) -> Plan {
    let mut p = Plan { driver_ok: true, ..Default::default() };
    if (cc - 6.1).abs() < 0.01 {
        p.engine = "pascal".into();
        p.tested = vram >= 4096;
        p.note = "pascal".into();
    } else if (12.0..13.0).contains(&cc) {
        p.engine = "sm120".into();
        p.tested = true;
        p.note = "sm120".into();
        p.driver_ok = cuda_max >= 13.0;
    } else if cc >= 7.5 {
        p.engine = "turing-ada".into();
        p.note = "turing-ada".into();
        p.driver_ok = cuda_max >= 13.0;
    } else {
        p.engine = "none".into();
        p.note = if cc > 0.0 { "old-gpu".into() } else { "no-nvidia".into() };
    }
    p
}

#[tauri::command]
async fn system_info() -> Info {
    let mut i = Info::default();
    if let Some(s) = out("nvidia-smi", &["--query-gpu=name,memory.total,compute_cap,driver_version",
                                        "--format=csv,noheader,nounits"]) {
        let f: Vec<&str> = s.lines().next().unwrap_or("").split(',').map(str::trim).collect();
        if f.len() >= 4 {
            i.gpu = f[0].into();
            i.vram_mib = f[1].parse().unwrap_or(0);
            i.cc = f[2].into();
            i.driver = f[3].into();
        }
    }
    if let Some(s) = out("nvidia-smi", &[]) {
        // older drivers print "CUDA Version: 12.4", newer ones "CUDA UMD Version: 13.5"
        if let Some(v) = ["CUDA Version:", "CUDA UMD Version:"].iter().find_map(|m| s.split(m).nth(1)) {
            i.cuda_max = v.split_whitespace().next().unwrap_or("").into();
        }
    }
    if i.cuda_max.is_empty() && num(i.driver.split('.').next().unwrap_or("")) >= 580.0 {
        i.cuda_max = "13.0".into(); // R580 and newer drivers run CUDA 13
    }
    if let Some(s) = ps("$c=Get-CimInstance Win32_Processor|Select-Object -First 1;$s=Get-CimInstance Win32_ComputerSystem;\
                         $o=Get-CimInstance Win32_OperatingSystem;@{cpu=$c.Name.Trim();ram=[math]::Round($s.TotalPhysicalMemory/1GB);\
                         os=$o.Caption}|ConvertTo-Json -Compress") {
        if let Ok(v) = serde_json::from_str::<Value>(&s) {
            i.cpu = v["cpu"].as_str().unwrap_or("").into();
            i.ram_gb = v["ram"].as_u64().unwrap_or(0);
            i.os = v["os"].as_str().unwrap_or("").into();
        }
    }
    i.plan = plan_for(num(&i.cc), i.vram_mib, num(&i.cuda_max));
    i.default_parent = "C:\\".into();
    i.release_ready = release().map(|r| r["assets"].get("studio").is_some()).unwrap_or(false);
    i
}

// ---------------------------------------------------------------- folder

#[derive(Serialize)]
struct Target {
    dir: String,
    state: String, // new | repo | studio (repo with AE Studio already) | blocked
    free_gb: f64,
    models_found: bool, // <dir>\models already holds the model files: setup.py checks them and downloads nothing
}

/// The model files the original setup.py installs (names from its models.lock.json).
const MODEL_FILES: [&str; 3] = ["z_image_turbo-Q8_0.gguf", "Qwen3-4B-Instruct-2507-Q8_0.gguf", "ae.safetensors"];

/// The folder that holds all model files: the one given, or its `models` subfolder (people often pick the
/// install folder itself). None if neither has them, so nothing is downloaded into a folder the user did not mean.
fn find_models(p: &Path) -> Option<PathBuf> {
    [p.to_path_buf(), p.join("models")].into_iter().find(|d| MODEL_FILES.iter().all(|f| d.join(f).is_file()))
}

#[tauri::command]
fn check_models(dir: String) -> Option<String> {
    find_models(Path::new(dir.trim())).map(|d| d.to_string_lossy().into())
}

fn resolve(chosen: &str) -> PathBuf {
    let p = PathBuf::from(chosen.trim());
    let is_repo = p.join("scripts").join("setup.py").is_file();
    let named = p.file_name().map(|n| n.to_string_lossy().eq_ignore_ascii_case(FOLDER)).unwrap_or(false);
    if is_repo || named { p } else { p.join(FOLDER) }
}

fn free_gb(dir: &Path) -> f64 {
    let drive: String = dir.to_string_lossy().chars().take(1).collect();
    ps(&format!("(Get-PSDrive -Name '{}').Free", drive.replace('\'', "")))
        .map(|s| num(&s) as f64 / 1_073_741_824.0)
        .unwrap_or(0.0)
}

#[tauri::command]
async fn inspect(chosen: String) -> Target {
    let dir = resolve(&chosen);
    let state = if dir.join("scripts").join("setup.py").is_file() {
        if dir.join("studio").join("backend").join("launcher.py").is_file() { "studio" } else { "repo" }
    } else if dir.is_dir() && std::fs::read_dir(&dir).map(|mut d| d.next().is_some()).unwrap_or(false) {
        "blocked" // a folder with that name exists but is not the repository: never write into it
    } else {
        "new"
    };
    let models_found = state != "blocked" && MODEL_FILES.iter().all(|f| dir.join("models").join(f).is_file());
    Target { dir: dir.to_string_lossy().into(), state: state.into(), free_gb: free_gb(&dir), models_found }
}

#[tauri::command]
fn pick_folder(app: AppHandle) -> Option<String> {
    app.dialog().file().blocking_pick_folder().map(|p| p.to_string())
}

// ---------------------------------------------------------------- install

#[derive(Deserialize, Clone)]
struct Opts {
    dir: String,
    engine: String,
    cudnn: bool,
    models_dir: Option<String>,
    test_image: bool,
}

struct Ctx {
    app: AppHandle,
    dir: PathBuf,
}

impl Ctx {
    fn log(&self, line: &str) {
        let _ = self.app.emit("log", line);
    }
    fn step(&self, id: &str, state: &str, note: &str) {
        let _ = self.app.emit("step", json!({ "id": id, "state": state, "note": note }));
    }

    /// Run a program, stream its output lines (stdout and stderr, split on \r and \n) to the log;
    /// returns the exit code and the last lines.
    fn run(&self, prog: &str, args: &[&str], cwd: &Path) -> Result<(i32, Vec<String>), String> {
        self.log(&format!("> {} {}", prog, args.join(" ")));
        let mut child = Command::new(prog)
            .args(args)
            .current_dir(cwd)
            .env("PYTHONUNBUFFERED", "1")
            .env("PYTHONIOENCODING", "utf-8")
            .env("GIT_TERMINAL_PROMPT", "0")
            .creation_flags(NO_WINDOW)
            .stdin(Stdio::null())
            .stdout(Stdio::piped())
            .stderr(Stdio::piped())
            .spawn()
            .map_err(|e| format!("{prog}: {e}"))?;
        let tail = Arc::new(Mutex::new(Vec::<String>::new()));
        let pumps: Vec<_> = [child.stdout.take().map(|s| Box::new(s) as Box<dyn Read + Send>),
                             child.stderr.take().map(|s| Box::new(s) as Box<dyn Read + Send>)]
            .into_iter()
            .flatten()
            .map(|mut r| {
                let app = self.app.clone();
                let tail = tail.clone();
                std::thread::spawn(move || {
                    let mut buf = [0u8; 4096];
                    let mut line = Vec::new();
                    let flush = |line: &mut Vec<u8>| {
                        if !line.is_empty() {
                            let s = String::from_utf8_lossy(line).trim_end().to_string();
                            let _ = app.emit("log", &s);
                            let mut t = tail.lock().unwrap();
                            t.push(s);
                            if t.len() > 300 {
                                t.remove(0);
                            }
                            line.clear();
                        }
                    };
                    while let Ok(n) = r.read(&mut buf) {
                        if n == 0 {
                            break;
                        }
                        for &b in &buf[..n] {
                            if b == b'\n' || b == b'\r' { flush(&mut line) } else { line.push(b) }
                        }
                    }
                    flush(&mut line);
                })
            })
            .collect();
        let status = child.wait().map_err(|e| e.to_string())?;
        for p in pumps {
            let _ = p.join();
        }
        let t = tail.lock().unwrap().clone();
        Ok((status.code().unwrap_or(-1), t))
    }

    fn run_ok(&self, prog: &str, args: &[&str], cwd: &Path) -> Result<Vec<String>, String> {
        let (rc, t) = self.run(prog, args, cwd)?;
        if rc == 0 { Ok(t) } else { Err(format!("{prog} exit code {rc}")) }
    }
}

fn sys32(exe: &str) -> String {
    let win = std::env::var("WINDIR").unwrap_or_else(|_| "C:\\Windows".into());
    format!("{win}\\System32\\{exe}")
}

/// After winget installed something, read PATH again from the registry (this process still has the old one).
fn refresh_path() {
    if let Some(p) = ps("[Environment]::GetEnvironmentVariable('Path','Machine')+';'+[Environment]::GetEnvironmentVariable('Path','User')") {
        std::env::set_var("PATH", p.trim());
    }
}

fn python() -> Option<(String, Vec<String>)> {
    let check = "import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)";
    for (cmd, pre) in [("py", vec!["-3"]), ("python", vec![])] {
        let mut a: Vec<&str> = pre.clone();
        a.extend(["-c", check]);
        if out(cmd, &a).is_some() {
            return Some((cmd.into(), pre.iter().map(|s| s.to_string()).collect()));
        }
    }
    None
}

fn winget(c: &Ctx, id: &str) -> Result<(), String> {
    if out("winget", &["--version"]).is_none() {
        return Err(format!("winget not found; install {id} yourself and run setup again"));
    }
    c.run("winget", &["install", "--id", id, "-e", "--silent", "--accept-package-agreements",
                      "--accept-source-agreements"], &std::env::temp_dir())?;
    refresh_path();
    Ok(())
}

fn release() -> Result<Value, String> {
    // AE_RELEASE_JSON lets the developer test the setup against local files before publishing a release
    let text = match std::env::var("AE_RELEASE_JSON") {
        Ok(p) => std::fs::read_to_string(p).map_err(|e| e.to_string())?,
        Err(_) => RELEASE.to_string(),
    };
    serde_json::from_str(&text).map_err(|e| e.to_string())
}

fn sha256_file(p: &Path) -> Result<String, String> {
    let mut f = std::fs::File::open(p).map_err(|e| e.to_string())?;
    let mut h = Sha256::new();
    let mut buf = vec![0u8; 1 << 20];
    loop {
        let n = f.read(&mut buf).map_err(|e| e.to_string())?;
        if n == 0 {
            break;
        }
        h.update(&buf[..n]);
    }
    Ok(h.finalize().iter().map(|b| format!("{b:02x}")).collect())
}

/// Download a release asset (resumable), check its sha256 and unpack it into `into`.
/// A marker file with the sha256 skips the work next time.
fn fetch_asset(c: &Ctx, name: &str, into: &Path, marker: &Path) -> Result<(), String> {
    let rel = release()?;
    let a = &rel["assets"][name];
    let (url, sha) = (a["url"].as_str().unwrap_or(""), a["sha256"].as_str().unwrap_or("").to_lowercase());
    if url.is_empty() || sha.is_empty() {
        return Err(format!("release.json has no '{name}' asset yet"));
    }
    if std::fs::read_to_string(marker).map(|s| s.trim() == sha).unwrap_or(false) {
        c.log(&format!("{name}: already installed (sha256 {})", &sha[..12]));
        return Ok(());
    }
    let dl = c.dir.join("studio").join("_downloads");
    std::fs::create_dir_all(&dl).map_err(|e| e.to_string())?;
    let zip = dl.join(format!("{name}.zip"));
    let part = dl.join(format!("{name}.zip.part"));
    if !(zip.is_file() && sha256_file(&zip)? == sha) {
        let _ = std::fs::remove_file(&zip);
        c.run_ok(&sys32("curl.exe"), &["-L", "--fail", "--retry", "5", "--retry-delay", "3", "-C", "-",
                                       "--progress-bar", "-o", &part.to_string_lossy(), url], &dl)?;
        let got = sha256_file(&part)?;
        if got != sha {
            let _ = std::fs::remove_file(&part);
            return Err(format!("{name}: sha256 mismatch (expected {sha}, got {got}); the file was removed, run setup again"));
        }
        std::fs::rename(&part, &zip).map_err(|e| e.to_string())?;
    }
    std::fs::create_dir_all(into).map_err(|e| e.to_string())?;
    c.run_ok(&sys32("tar.exe"), &["-xf", &zip.to_string_lossy(), "-C", &into.to_string_lossy()], &dl)?;
    std::fs::write(marker, &sha).map_err(|e| e.to_string())?;
    let _ = std::fs::remove_file(&zip);
    let _ = std::fs::remove_dir(&dl);
    Ok(())
}

fn engine_bin(dir: &Path, engine: &str) -> PathBuf {
    match engine {
        "pascal" => dir.join("bin"),
        e => dir.join("engines").join(e).join("bin"),
    }
}

fn app_running() -> bool {
    out("tasklist", &["/FI", &format!("IMAGENAME eq {APP_EXE}"), "/NH"])
        .map(|s| s.contains(APP_EXE))
        .unwrap_or(false)
}

fn install_all(c: &Ctx, o: &Opts) -> Result<Value, String> {
    let dir = &c.dir;
    let s = |id: &str| c.step(id, "run", "");

    // 1. prerequisites
    s("prereq");
    if app_running() {
        return Err(format!("{APP_EXE} is open; close it and press Retry"));
    }
    if out("git", &["--version"]).is_none() {
        winget(c, "Git.Git")?;
    }
    if python().is_none() {
        winget(c, "Python.Python.3.12")?;
    }
    let vc = PathBuf::from(sys32("vcruntime140_1.dll"));
    if !vc.is_file() {
        winget(c, "Microsoft.VCRedist.2015+.x64")?;
    }
    let (py, pre) = python().ok_or("Python 3.10+ is still missing; install it and press Retry")?;
    if out("git", &["--version"]).is_none() {
        return Err("Git is still missing; install it and press Retry".into());
    }
    c.step("prereq", "ok", "");

    // 2. the original repository
    s("repo");
    if dir.join("scripts").join("setup.py").is_file() {
        let d = dir.to_string_lossy().to_string();
        let dirty = out("git", &["-C", &d, "status", "--porcelain", "--untracked-files=no"]).unwrap_or_default();
        let origin = out("git", &["-C", &d, "remote", "get-url", "origin"]).unwrap_or_default();
        if origin.trim().trim_end_matches(".git") != UPSTREAM.trim_end_matches(".git") {
            c.log(&format!("origin is '{}', not the original repository: not updating it", origin.trim()));
            c.step("repo", "ok", "kept");
        } else if !dirty.trim().is_empty() {
            c.log("the repository has local changes: not updating it, keeping your files");
            c.step("repo", "ok", "kept");
        } else if c.run("git", &["-C", &d, "pull", "--ff-only"], dir).map(|(rc, _)| rc == 0).unwrap_or(false) {
            c.step("repo", "ok", "updated");
        } else {
            // no network, or the folder has its own commits (it cannot fast-forward): git changed nothing
            c.log("could not update the original project (offline, or the folder has its own commits): keeping your files as they are");
            c.step("repo", "ok", "kept");
        }
    } else {
        let parent = dir.parent().ok_or("bad folder")?;
        std::fs::create_dir_all(parent).map_err(|e| e.to_string())?;
        c.run_ok("git", &["clone", "--progress", UPSTREAM, &dir.to_string_lossy()], parent)?;
        c.step("repo", "ok", "cloned");
    }
    // keep the original repository's `git status` clean: our files are not part of it
    let tracked = out("git", &["-C", &dir.to_string_lossy(), "ls-files", "studio"]).unwrap_or_default();
    if tracked.trim().is_empty() {
        let ex = dir.join(".git").join("info").join("exclude");
        let cur = std::fs::read_to_string(&ex).unwrap_or_default();
        if !cur.contains("# AE Z-Image Studio") {
            let add = "\n# AE Z-Image Studio (not part of the original repository)\n/studio/\n/engines/\n/AE Z-Image Studio.exe\n\
                       /setup-studio.bat\n/start-studio.bat\n/stop-studio.bat\n/create-shortcut.bat\n/build-desktop-app.bat\n/AE-NOTICE.md\n";
            let _ = std::fs::write(&ex, cur + add);
        }
    }

    // 3. models (and on Pascal the original engine) with the original setup.py
    s("models");
    let mut a: Vec<String> = pre.clone();
    a.push("scripts/setup.py".into());
    if o.engine != "pascal" {
        a.extend(["--only".into(), "models".into()]);
    } else if !o.cudnn {
        a.push("--no-cudnn".into());
    }
    let mdir = match o.models_dir.as_ref().filter(|m| !m.trim().is_empty()) {
        Some(m) => Some(find_models(Path::new(m.trim()))
            .ok_or(format!("the model files are not in {} or its models folder; nothing was downloaded", m.trim()))?),
        None => None,
    };
    if let Some(m) = &mdir {
        a.extend(["--models-dir".into(), m.to_string_lossy().into()]);
    }
    let a2: Vec<&str> = a.iter().map(String::as_str).collect();
    let tail = c.run_ok(&py, &a2, dir)?;
    let last = tail.iter().rev().find(|l| !l.trim().is_empty()).cloned().unwrap_or_default();
    if !(last.starts_with("SETUP_OK") || last.starts_with("SETUP_PART_OK")) {
        return Err(format!("setup.py did not finish: {last}"));
    }
    c.step("models", "ok", "");

    // 4. engine for cards newer than Pascal
    s("engine");
    if o.engine == "pascal" {
        c.step("engine", "ok", "original");
    } else {
        let into = dir.join("engines").join(&o.engine);
        fetch_asset(c, &format!("engine-{}", o.engine), &into, &into.join(".ae_sha256"))?;
        if !engine_bin(dir, &o.engine).join("sd-cli.exe").is_file() {
            return Err("sd-cli.exe missing after unpacking the engine".into());
        }
        c.step("engine", "ok", &o.engine);
    }

    // 5. the Studio package (interface, desktop app, start/stop scripts)
    s("studio");
    fetch_asset(c, "studio", dir, &dir.join("studio").join(".ae_sha256"))?;
    c.step("studio", "ok", "");

    // 6. the Studio's own Python environment
    s("venv");
    let vpy = dir.join("studio").join(".venv").join("Scripts").join("python.exe");
    if !vpy.is_file() {
        let mut a: Vec<String> = pre.clone();
        a.extend(["-m".into(), "venv".into(), "studio\\.venv".into()]);
        let a2: Vec<&str> = a.iter().map(String::as_str).collect();
        c.run_ok(&py, &a2, dir)?;
    }
    let v = vpy.to_string_lossy().to_string();
    // --no-cache-dir: leave no pip cache in the user profile; everything stays in the install folder
    c.run_ok(&v, &["-m", "pip", "install", "--disable-pip-version-check", "--no-cache-dir", "-q", "--upgrade", "pip"], dir)?;
    c.run_ok(&v, &["-m", "pip", "install", "--disable-pip-version-check", "--no-cache-dir", "-q", "-r",
                   "studio\\backend\\requirements.txt"], dir)?;
    c.step("venv", "ok", "");

    // 7. settings for this card
    s("settings");
    let bin = engine_bin(dir, &o.engine);
    let models = mdir.unwrap_or_else(|| dir.join("models"));
    let cfg = dir.join("studio").join("config");
    std::fs::create_dir_all(&cfg).map_err(|e| e.to_string())?;
    let sp = cfg.join("settings.json");
    let mut st: Value = std::fs::read_to_string(&sp).ok().and_then(|t| serde_json::from_str(&t).ok()).unwrap_or(json!({}));
    st["bin_dir"] = json!(bin.to_string_lossy());
    st["models_dir"] = json!(models.to_string_lossy());
    if st.get("default_width").is_none() {
        // 768x1344 is the size measured on both reference cards; the Studio's own default is not
        st["default_width"] = json!(768);
        st["default_height"] = json!(1344);
    }
    std::fs::write(&sp, serde_json::to_string_pretty(&st).unwrap()).map_err(|e| e.to_string())?;
    c.log(&format!("engine: {}", bin.display()));
    c.step("settings", "ok", "");

    // 8. one test picture: shows that the engine runs on this computer and how long a picture takes
    let mut result = json!({ "dir": dir.to_string_lossy() });
    if o.test_image {
        s("test");
        let mut a: Vec<String> = pre.clone();
        a.extend(["scripts/generate.py".into(), "--prompt-file".into(), "prompts/eiffel.txt".into(),
                  "--bin-dir".into(), bin.to_string_lossy().into(), "--models-dir".into(), models.to_string_lossy().into()]);
        let a2: Vec<&str> = a.iter().map(String::as_str).collect();
        let (rc, tail) = c.run(&py, &a2, dir)?;
        let img = tail.iter().rev().find_map(|l| l.strip_prefix("IMAGE_OK ")).map(str::trim).map(String::from);
        let secs = tail.iter().rev().find_map(|l| l.trim().strip_suffix(" s").and_then(|n| n.trim().parse::<f64>().ok()));
        match (rc, img) {
            (0, Some(p)) => {
                if let Ok(bytes) = std::fs::read(&p) {
                    result["image"] = json!(format!("data:image/png;base64,{}",
                                                    base64::engine::general_purpose::STANDARD.encode(bytes)));
                }
                result["seconds"] = json!(secs);
                c.step("test", "ok", &secs.map(|s| format!("{s:.0} s")).unwrap_or_default());
            }
            _ => {
                // the install itself is complete; the user sees the log and can try in the app
                c.step("test", "fail", "");
                result["test_failed"] = json!(true);
            }
        }
    } else {
        c.step("test", "skip", "");
    }

    // 9. shortcuts
    s("shortcut");
    // full path: cmd may not search the current folder (NoDefaultCurrentDirectoryInExePath)
    c.run_ok("cmd", &["/c", &dir.join("create-shortcut.bat").to_string_lossy(), "/quiet"], dir)?;
    c.step("shortcut", "ok", "");
    Ok(result)
}

#[tauri::command]
fn install(app: AppHandle, opts: Opts) {
    std::thread::spawn(move || {
        let c = Ctx { app: app.clone(), dir: PathBuf::from(&opts.dir) };
        match install_all(&c, &opts) {
            Ok(mut r) => {
                r["ok"] = json!(true);
                let _ = app.emit("finished", r);
            }
            Err(e) => {
                c.log(&format!("ERROR: {e}"));
                let _ = app.emit("finished", json!({ "ok": false, "error": e }));
            }
        }
    });
}

#[tauri::command]
fn launch(dir: String) -> Result<(), String> {
    Command::new(Path::new(&dir).join(APP_EXE))
        .current_dir(&dir)
        .env_remove("AE_RELEASE_JSON")
        .env_remove("WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS")
        .spawn()
        .map(|_| ())
        .map_err(|e| e.to_string())
}

#[tauri::command]
fn quit(app: tauri::AppHandle) {
    app.exit(0);
}

#[tauri::command]
fn open_url(url: String) {
    if url.starts_with("https://") {
        let _ = Command::new("explorer").arg(url).spawn();
    }
}

fn main() {
    if tauri::webview_version().is_err() {
        // without the WebView2 runtime no window can open: send the user to Microsoft's installer page
        let _ = Command::new("explorer").arg("https://go.microsoft.com/fwlink/p/?LinkId=2124703").spawn();
        return;
    }
    tauri::Builder::default()
        .plugin(tauri_plugin_dialog::init())
        .invoke_handler(tauri::generate_handler![system_info, inspect, check_models, pick_folder, install, launch, quit, open_url])
        .run(tauri::generate_context!())
        .expect("AE Z-Image Studio Setup");
}

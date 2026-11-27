"""Z-Image Studio HTTP API (FastAPI). Bound to 127.0.0.1 only; see run_server.py."""
from __future__ import annotations

import asyncio
import json
import logging
import mimetypes
import os
import secrets
import subprocess
import webbrowser
from contextlib import asynccontextmanager
from logging.handlers import RotatingFileHandler
from pathlib import Path
from statistics import mean

from fastapi import Body, FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles

from . import db, estimator, exporter, gallery, metrics
from .config import APP_NAME, APP_VERSION, FRONTEND_DIST, LOG_DIR, PROJECT_ROOT, settings
from .engine import VAE_MODES, engine_info, list_engines, resolve_engine, runner, validate_params
from .prompts_seed import BUILTIN, CATEGORIES

# The Windows registry can map .js to text/plain, which breaks the service worker and module scripts.
mimetypes.add_type("application/javascript", ".js")
mimetypes.add_type("application/manifest+json", ".webmanifest")

SERVER_TOKEN = os.environ.get("ZSTUDIO_TOKEN") or secrets.token_hex(16)

log = logging.getLogger("zstudio")


def _setup_logging():
    root = logging.getLogger("zstudio")
    if root.handlers:
        return
    root.setLevel(logging.INFO)
    h = RotatingFileHandler(LOG_DIR / "studio.log", maxBytes=2_000_000, backupCount=3, encoding="utf-8")
    h.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    root.addHandler(h)


# ---------------- presets ----------------
PRESETS = {
    "fast": [("1:1", 768, 768), ("9:16", 576, 1024), ("16:9", 1024, 576), ("4:5", 704, 880), ("5:4", 880, 704),
             ("2:3", 640, 960), ("3:2", 960, 640), ("3:4", 672, 896), ("4:3", 896, 672)],
    "standard": [("1:1", 1024, 1024), ("9:16", 720, 1280), ("9:16", 768, 1344), ("16:9", 1280, 720),
                 ("16:9", 1344, 768), ("4:5", 1024, 1280), ("5:4", 1280, 1024), ("2:3", 768, 1152),
                 ("3:2", 1152, 768), ("3:4", 768, 1024), ("4:3", 1024, 768)],
    "high": [("1:1", 1536, 1536), ("9:16", 1152, 2048), ("16:9", 2048, 1152), ("4:5", 1536, 1920),
             ("5:4", 1920, 1536), ("2:3", 1280, 1920), ("3:2", 1920, 1280), ("3:4", 1536, 2048), ("4:3", 2048, 1536)],
    "ultra": [("1:1", 2048, 2048)],
}


def tested_sizes() -> dict:
    out = {}
    for r in db.rows("SELECT width,height,seconds,vae_mode FROM images WHERE vae_mode='legacy'"):
        k = "%dx%d" % (r["width"], r["height"])
        out.setdefault(k, []).append(r["seconds"])
    return {k: {"runs": len(v), "best_s": min(x for x in v if x is not None) if any(v) else None} for k, v in out.items()}


def seed_prompts():
    if db.meta_get("prompts_seeded"):
        return
    t = db.now()
    for cat, title, text in BUILTIN:
        db.execute("INSERT INTO prompts(title,text,category,builtin,created_at,updated_at) VALUES(?,?,?,?,?,?)",
                   (title, text, cat, 1, t, t))
    db.meta_set("prompts_seeded", True)


@asynccontextmanager
async def lifespan(app: FastAPI):
    _setup_logging()
    db.init()
    seed_prompts()
    try:
        res = gallery.scan()
        log.info("gallery scan: %s", res)
    except Exception:
        log.exception("gallery scan failed")
    runner.start()
    metrics.sampler.start()
    from . import winperf
    winperf.disable_throttling(os.getpid())
    log.info("%s %s started (project %s)", APP_NAME, APP_VERSION, PROJECT_ROOT)
    yield
    log.info("lifespan shutdown")
    runner.shutdown()
    metrics.sampler.stop()


app = FastAPI(title=APP_NAME, version=APP_VERSION, lifespan=lifespan, docs_url=None, redoc_url=None)


@app.middleware("http")
async def local_only(request: Request, call_next):
    """Reject non-local hosts (DNS rebinding) and cross-site writes (CSRF from other web pages)."""
    host = (request.headers.get("host") or "").split(":")[0].strip("[]").lower()
    if host not in ("127.0.0.1", "localhost", "::1", "testserver"):
        return JSONResponse({"error": "forbidden_host"}, status_code=403)
    client = request.client.host if request.client else ""
    if client not in ("127.0.0.1", "::1", "localhost", "testclient", ""):
        return JSONResponse({"error": "forbidden_client"}, status_code=403)
    if request.method not in ("GET", "HEAD", "OPTIONS"):
        origin = request.headers.get("origin")
        if origin:
            o = origin.split("://", 1)[-1].split(":")[0].lower()
            if o not in ("127.0.0.1", "localhost", "[::1]"):
                return JSONResponse({"error": "forbidden_origin"}, status_code=403)
    resp = await call_next(request)
    if request.url.path.startswith("/assets/"):
        resp.headers["Cache-Control"] = "no-cache"      # stable file names: always revalidate (cheap 304)
    resp.headers.setdefault("X-Content-Type-Options", "nosniff")
    resp.headers.setdefault("Referrer-Policy", "no-referrer")
    return resp


def _bad(code: str, status: int = 400, **extra):
    raise HTTPException(status_code=status, detail={"error": code, **extra})


# ---------------- system ----------------
@app.get("/api/health")
def health():
    return {"ok": True, "app": APP_NAME, "version": APP_VERSION, "pid": os.getpid()}


def models_status() -> dict:
    md = Path(settings.get("models_dir"))
    files = {"diffusion": "z_image_turbo-Q8_0.gguf", "llm": "Qwen3-4B-Instruct-2507-Q8_0.gguf", "vae": "ae.safetensors"}
    out = {}
    for k, f in files.items():
        p = md / f
        out[k] = {"file": f, "present": p.is_file(), "size_bytes": p.stat().st_size if p.is_file() else None}
    return out


@app.get("/api/status")
def status():
    g = metrics.sampler.latest.get("gpu") if metrics.sampler.latest else None
    counts = {r["status"]: r["n"] for r in db.rows("SELECT status, COUNT(*) n FROM jobs GROUP BY status")}
    models = models_status()
    available = [{"id": "z-image-turbo-q8_0", "name": "Z-Image-Turbo Q8_0",
                  "ready": all(m["present"] for m in models.values())}]
    return {"app": APP_NAME, "version": APP_VERSION, "engine": engine_info(), "models": models,
            "model_list": available, "gpu": g, "queue": counts, "paused": runner.paused,
            "generate_script": (PROJECT_ROOT / "scripts" / "generate.py").is_file(), "project_root": str(PROJECT_ROOT)}


@app.get("/api/settings")
def get_settings():
    return settings.all()


@app.put("/api/settings")
def put_settings(changes: dict = Body(...)):
    old_thumb = settings.get("thumbnail_size")
    data, errors = settings.update(changes)
    if errors:
        _bad("invalid_settings", errors=errors)
    if "output_dir" in changes:
        gallery.scan()
    if data["thumbnail_size"] != old_thumb:
        log.info("thumbnail size changed to %s", data["thumbnail_size"])
    return data


@app.get("/api/profiles")
def profiles():
    return [
        {"id": "stable", "available": True, "vae_modes": ["legacy"],
         "config": {"vae": "legacy", "overlap": True, "engine": engine_info()["engine_package"]}},
        {"id": "balanced", "available": False, "reason": "no_benchmarked_config"},
        {"id": "performance", "available": True, "vae_modes": ["legacy"],
         "config": {"vae": "legacy", "overlap": True, "engine": "sd-server.exe (persistent)"}},
        {"id": "quality", "available": True, "vae_modes": ["legacy"],
         "config": {"vae": "GPU one piece up to 768x1344, CPU float32 one piece above", "overlap": True}},
        {"id": "experimental", "available": True, "vae_modes": list(VAE_MODES),
         "config": {"vae": "auto / tiled (cuDNN)", "overlap": "optional"}, "warning": "auto_vae_failed_here"},
    ]


@app.get("/api/presets")
def presets():
    tested = tested_sizes()
    out = {}
    for tier, items in PRESETS.items():
        out[tier] = [{"ratio": r, "width": w, "height": h, "tested": ("%dx%d" % (w, h)) in tested,
                      "tested_runs": tested.get("%dx%d" % (w, h), {}).get("runs", 0)} for r, w, h in items]
    return {"tiers": out, "tested": tested}


@app.get("/api/estimate")
def estimate(width: int, height: int, vae_mode: str = "legacy"):
    return estimator.estimate(width, height, vae_mode)


# ---------------- generation / queue ----------------
@app.post("/api/generate")
def generate(body: dict = Body(...)):
    params, errs = validate_params(body)
    if errs:
        _bad(errs[0], errors=errs)
    seed_mode = body.get("seed_mode", "random")
    if seed_mode not in ("random", "fixed"):
        _bad("bad_seed_mode")
    if seed_mode == "fixed" and params["seed"] is None:
        _bad("bad_seed")
    count = body.get("count", 1)
    try:
        count = int(count)
    except (TypeError, ValueError):
        _bad("bad_count")
    if not 1 <= count <= 64:
        _bad("bad_count")
    ids = runner.enqueue(params, count, seed_mode)
    return {"job_ids": ids}


@app.get("/api/jobs")
def jobs(limit: int = 200):
    rs = db.rows("SELECT * FROM jobs ORDER BY CASE status WHEN 'running' THEN 0 WHEN 'pending' THEN 1 ELSE 2 END,"
                 " CASE WHEN status IN ('running','pending') THEN position END, finished_at DESC, id DESC LIMIT ?",
                 (max(1, min(limit, 1000)),))
    return {"jobs": [runner.job_api(r) for r in rs], "paused": runner.paused, "version": runner.version}


@app.get("/api/jobs/{job_id}")
def job(job_id: int):
    r = db.one("SELECT * FROM jobs WHERE id=?", (job_id,))
    if not r:
        _bad("not_found", 404)
    return runner.job_api(r)


@app.post("/api/jobs/{job_id}/cancel")
def cancel(job_id: int):
    return {"ok": runner.cancel(job_id)}


@app.post("/api/jobs/{job_id}/retry")
def retry(job_id: int):
    nid = runner.retry(job_id)
    if nid is None:
        _bad("cannot_retry")
    return {"job_id": nid}


@app.delete("/api/jobs/{job_id}")
def remove_job(job_id: int):
    if not runner.remove(job_id):
        _bad("cannot_remove")
    return {"ok": True}


@app.post("/api/jobs/{job_id}/move")
def move_job(job_id: int, body: dict = Body(...)):
    return {"ok": runner.move(job_id, body.get("direction", ""))}


@app.post("/api/queue/cancel_all")
def cancel_all():
    return {"cancelled": runner.cancel_all()}


@app.post("/api/queue/pause")
def pause(body: dict = Body(...)):
    runner.set_paused(bool(body.get("paused")))
    return {"paused": runner.paused}


@app.post("/api/queue/clear")
def clear_queue():
    return {"removed": runner.clear_finished()}


@app.get("/api/live/log")
def live_log(n: int = 300):
    return {"lines": runner.log_tail(max(10, min(n, 400))), "job_id": runner.current["job_id"] if runner.current else None}


def _snapshot() -> dict:
    cur = None
    if runner.current:
        r = db.one("SELECT * FROM jobs WHERE id=?", (runner.current["job_id"],))
        cur = runner.job_api(r) if r else None
    counts = {r["status"]: r["n"] for r in db.rows("SELECT status, COUNT(*) n FROM jobs GROUP BY status")}
    return {"version": runner.version, "current": cur, "counts": counts, "paused": runner.paused}


@app.get("/api/events")
async def events(request: Request):
    async def gen():
        last = -1
        ticks = 0
        while True:
            if await request.is_disconnected():
                break
            v = runner.version
            if v != last or (runner.current and ticks % 4 == 0):
                last = v
                yield "data: %s\n\n" % json.dumps(_snapshot())
            elif ticks % 40 == 0:
                yield ": ping\n\n"
            ticks += 1
            await asyncio.sleep(0.25)
    return StreamingResponse(gen(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


# ---------------- gallery ----------------
@app.get("/api/images")
def images(q: str = "", sort: str = "newest", favorite: bool = False, ratio: str = "", size: str = "",
           model: str = "", limit: int = 500, offset: int = 0):
    order = "created_at ASC, id ASC" if sort == "oldest" else "created_at DESC, id DESC"
    sql, args = "SELECT * FROM images WHERE 1=1", []
    if q.strip():
        sql += " AND (prompt LIKE ? OR title LIKE ?)"
        args += ["%" + q.strip() + "%"] * 2
    if favorite:
        sql += " AND favorite=1"
    if model:
        sql += " AND model=?"
        args.append(model)
    if size:
        try:
            w, h = (int(x) for x in size.lower().split("x"))
            sql += " AND width=? AND height=?"
            args += [w, h]
        except ValueError:
            pass
    items = [gallery.to_api(r) for r in db.rows(sql + " ORDER BY " + order, args)]
    if ratio:
        items = [i for i in items if i["ratio"] == ratio]
    total = len(items)
    facets = db.rows("SELECT width, height, model, COUNT(*) n FROM images GROUP BY width, height, model")
    return {"total": total, "items": items[offset:offset + max(1, min(limit, 2000))],
            "facets": {"sizes": sorted({"%dx%d" % (f["width"], f["height"]) for f in facets}),
                       "ratios": sorted({gallery.ratio_label(f["width"], f["height"]) for f in facets}),
                       "models": sorted({f["model"] for f in facets if f["model"]})}}


def _img(image_id: int) -> dict:
    r = gallery.image_row(image_id)
    if not r:
        _bad("not_found", 404)
    return r


@app.get("/api/images/{image_id}")
def image(image_id: int):
    return gallery.to_api(_img(image_id))


@app.patch("/api/images/{image_id}")
def patch_image(image_id: int, body: dict = Body(...)):
    _img(image_id)
    if "title" in body:
        t = (body.get("title") or "").strip()[:120] or None
        db.execute("UPDATE images SET title=? WHERE id=?", (t, image_id))
    if "favorite" in body:
        db.execute("UPDATE images SET favorite=? WHERE id=?", (1 if body["favorite"] else 0, image_id))
    return gallery.to_api(_img(image_id))


@app.post("/api/images/favorite")
def favorite_many(body: dict = Body(...)):
    ids = [int(i) for i in body.get("ids", [])]
    v = 1 if body.get("value", True) else 0
    for i in ids:
        db.execute("UPDATE images SET favorite=? WHERE id=?", (v, i))
    return {"ok": True, "count": len(ids)}


@app.delete("/api/images/{image_id}")
def delete_image(image_id: int):
    res = gallery.delete_image(image_id)
    if not res.get("ok"):
        _bad(res.get("error", "delete_failed"))
    return res


@app.post("/api/images/delete")
def delete_many(body: dict = Body(...)):
    return {"results": [{"id": int(i), **gallery.delete_image(int(i))} for i in body.get("ids", [])]}


@app.get("/api/images/{image_id}/file")
def image_file(image_id: int):
    p = gallery.image_path(image_id)
    if p is None:
        _bad("not_found", 404)
    return FileResponse(p, media_type="image/png", headers={"Cache-Control": "private, max-age=86400"})


@app.get("/api/images/{image_id}/thumb")
def image_thumb(image_id: int):
    p = gallery.thumbnail(image_id)
    if p is None:
        _bad("not_found", 404)
    return FileResponse(p, media_type="image/webp", headers={"Cache-Control": "private, max-age=86400"})


@app.get("/api/images/{image_id}/log")
def image_log(image_id: int):
    r = _img(image_id)
    p = Path(r["folder"]) / "log.txt"
    try:
        text = p.read_text(encoding="utf-8", errors="replace")
    except OSError:
        text = ""
    return {"text": text[-200_000:]}


@app.get("/api/images/{image_id}/download")
def download(image_id: int, fmt: str = "png", quality: int = 0, width: int = 0, height: int = 0,
             keep_aspect: bool = True, metadata: bool = True):
    q = quality or (settings.get("jpeg_quality") if fmt == "jpeg" else settings.get("webp_quality"))
    try:
        data, name, mime = exporter.render(image_id, fmt, q, width or None, height or None, keep_aspect, metadata)
    except FileNotFoundError:
        _bad("not_found", 404)
    except ValueError as e:
        _bad(str(e))
    return Response(data, media_type=mime, headers={"Content-Disposition": 'attachment; filename="%s"' % name})


@app.post("/api/export")
def export(body: dict = Body(...)):
    ids = body.get("ids") or []
    if not ids:
        _bad("no_images")
    fmt = body.get("fmt", "png")
    q = body.get("quality") or (settings.get("jpeg_quality") if fmt == "jpeg" else settings.get("webp_quality"))
    folder = body.get("folder") or settings.get("export_dir")
    try:
        return exporter.export_many(ids, folder, fmt=fmt, quality=int(q), width=body.get("width") or None,
                                    height=body.get("height") or None, keep_aspect=bool(body.get("keep_aspect", True)),
                                    metadata=bool(body.get("metadata", True)))
    except ValueError as e:
        _bad(str(e))


@app.post("/api/pick_folder")
def pick_folder():
    return {"folder": exporter.pick_folder()}


def _open_in_explorer(path: Path, select: bool):
    if os.name != "nt":
        _bad("only_windows")
    no_window = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    if select:
        subprocess.Popen(["explorer", "/select,", str(path)], creationflags=no_window)
    else:
        os.startfile(str(path))  # noqa: S606  (a folder recorded by the Studio, never user text)


@app.post("/api/images/{image_id}/open_folder")
def open_folder(image_id: int):
    p = gallery.image_path(image_id)
    if p is None:
        _bad("not_found", 404)
    _open_in_explorer(p, True)
    return {"ok": True}


LINKS = {"repo": "https://github.com/AlpEfendi/ae-z-image-studio",
         "upstream": "https://github.com/alexturkey/z-image-turbo-pascal-4gb"}


@app.post("/api/open_link")
def open_link(body: dict = Body(...)):
    # fixed addresses only: the desktop window (WebView2) does not open links in the system browser itself
    url = LINKS.get(body.get("which"))
    if url is None:
        _bad("bad_link")
    webbrowser.open(url)
    return {"ok": True}


@app.post("/api/open_dir")
def open_dir(body: dict = Body(...)):
    which = body.get("which")
    allowed = {"output": settings.get("output_dir"), "export": settings.get("export_dir"),
               "models": settings.get("models_dir"), "engine": settings.get("bin_dir"),
               "logs": str(LOG_DIR)}
    if which not in allowed:
        _bad("bad_dir")
    p = Path(allowed[which])
    if not p.is_dir():
        _bad("not_found", 404)
    _open_in_explorer(p, False)
    return {"ok": True}


@app.post("/api/gallery/rescan")
def rescan():
    return gallery.scan()


# ---------------- prompts ----------------
@app.get("/api/prompts")
def prompts_list():
    return {"categories": CATEGORIES,
            "items": db.rows("SELECT * FROM prompts ORDER BY favorite DESC, updated_at DESC, id DESC")}


def _prompt_body(body: dict) -> tuple[str, str, str]:
    title = (body.get("title") or "").strip()[:120]
    text = (body.get("text") or "").strip()[:8000]
    cat = body.get("category") or "custom"
    if cat not in CATEGORIES and cat != "custom":
        cat = "custom"
    if not text:
        _bad("prompt_empty")
    return title or text[:48], text, cat


@app.post("/api/prompts")
def prompt_create(body: dict = Body(...)):
    title, text, cat = _prompt_body(body)
    t = db.now()
    pid = db.execute("INSERT INTO prompts(title,text,category,favorite,created_at,updated_at) VALUES(?,?,?,?,?,?)",
                     (title, text, cat, 1 if body.get("favorite") else 0, t, t))
    return db.one("SELECT * FROM prompts WHERE id=?", (pid,))


@app.put("/api/prompts/{pid}")
def prompt_update(pid: int, body: dict = Body(...)):
    if not db.one("SELECT id FROM prompts WHERE id=?", (pid,)):
        _bad("not_found", 404)
    title, text, cat = _prompt_body(body)
    db.execute("UPDATE prompts SET title=?, text=?, category=?, favorite=?, updated_at=? WHERE id=?",
               (title, text, cat, 1 if body.get("favorite") else 0, db.now(), pid))
    return db.one("SELECT * FROM prompts WHERE id=?", (pid,))


@app.post("/api/prompts/{pid}/favorite")
def prompt_fav(pid: int, body: dict = Body(...)):
    db.execute("UPDATE prompts SET favorite=? WHERE id=?", (1 if body.get("value") else 0, pid))
    return db.one("SELECT * FROM prompts WHERE id=?", (pid,))


@app.delete("/api/prompts/{pid}")
def prompt_delete(pid: int):
    db.execute("DELETE FROM prompts WHERE id=?", (pid,))
    return {"ok": True}


@app.get("/api/prompts/export")
def prompts_export():
    items = db.rows("SELECT title, text, category, favorite FROM prompts ORDER BY id")
    data = json.dumps({"format": "z-image-studio-prompts", "version": 1, "prompts": items}, indent=2, ensure_ascii=False)
    return Response(data.encode("utf-8"), media_type="application/json",
                    headers={"Content-Disposition": 'attachment; filename="z-image-studio-prompts.json"'})


@app.post("/api/prompts/import")
def prompts_import(body: dict = Body(...)):
    items = body.get("prompts") if isinstance(body, dict) else None
    if not isinstance(items, list):
        _bad("bad_file")
    existing = {(r["text"]) for r in db.rows("SELECT text FROM prompts")}
    added = 0
    t = db.now()
    for it in items[:5000]:
        if not isinstance(it, dict):
            continue
        text = str(it.get("text") or "").strip()[:8000]
        if not text or text in existing:
            continue
        cat = it.get("category") if it.get("category") in CATEGORIES else "custom"
        db.execute("INSERT INTO prompts(title,text,category,favorite,created_at,updated_at) VALUES(?,?,?,?,?,?)",
                   (str(it.get("title") or text[:48])[:120], text, cat, 1 if it.get("favorite") else 0, t, t))
        existing.add(text)
        added += 1
    return {"added": added}


# ---------------- metrics / stats ----------------
@app.get("/api/metrics")
def metrics_now(history: bool = True):
    h = list(metrics.sampler.history) if history else []
    return {"latest": metrics.sampler.latest or {"t": None, "gpu": metrics.query_gpu(), "sys": metrics.query_system()},
            "history": h[-150:], "interval_s": settings.get("monitor_interval_s")}


@app.get("/api/stats")
def stats():
    imgs = db.rows("SELECT seconds, run_json, width, height FROM images")
    runs = [json.loads(r["run_json"] or "{}") for r in imgs]
    def avg(key):
        v = [(r.get("stages") or {}).get(key) for r in runs]
        v = [x for x in v if isinstance(x, (int, float))]
        return round(mean(v), 2) if v else None
    secs = [r["seconds"] for r in imgs if r["seconds"]]
    jobs_c = {r["status"]: r["n"] for r in db.rows("SELECT status, COUNT(*) n FROM jobs GROUP BY status")}
    last = db.one("SELECT * FROM images ORDER BY created_at DESC LIMIT 1")
    return {"images": len(imgs), "avg_seconds": round(mean(secs), 1) if secs else None,
            "avg_sampling_s": avg("sampling_s"), "avg_vae_s": avg("vae_decode_s"), "avg_text_s": avg("text_encode_s"),
            "jobs": jobs_c, "by_size": estimator.history(),
            "last": gallery.to_api(last) if last else None}


# ---------------- benchmarks ----------------
BENCH_PROMPT_FILE = PROJECT_ROOT / "prompts" / "eiffel.txt"


@app.get("/api/benchmarks")
def benchmarks():
    rs = db.rows("SELECT * FROM benchmarks ORDER BY created_at DESC")
    for r in rs:
        for k in ("config", "engine", "stages"):
            r[k] = json.loads(r[k]) if r.get(k) else None
    try:
        default_prompt = BENCH_PROMPT_FILE.read_text(encoding="utf-8").strip()
    except OSError:
        default_prompt = "A realistic travel photograph of the Eiffel Tower at golden hour."
    return {"items": rs, "default_prompt": default_prompt, "default_seed": 42,
            "presets": [[768, 1344], [1024, 1024], [1152, 2048], [2048, 2048]]}


@app.post("/api/benchmarks/run")
def bench_run(body: dict = Body(...)):
    try:
        default_prompt = BENCH_PROMPT_FILE.read_text(encoding="utf-8").strip()
    except OSError:
        default_prompt = "A realistic travel photograph of the Eiffel Tower at golden hour."
    p = {"prompt": body.get("prompt") or default_prompt, "width": body.get("width"), "height": body.get("height"),
         "seed": body.get("seed", 42), "vae_mode": body.get("vae_mode", "legacy"),
         "overlap": body.get("overlap", True), "name": "bench_%sx%s" % (body.get("width"), body.get("height"))}
    params, errs = validate_params(p)
    if errs:
        _bad(errs[0], errors=errs)
    try:
        bin_dir = resolve_engine(body.get("engine"))
    except ValueError:
        _bad("unknown_engine")
    mode = body.get("mode") or "cli"
    if mode not in ("cli", "server", "cpuvae"):
        _bad("bad_mode")
    extra = {"engine_id": body.get("engine") or "default", "mode": mode}
    if bin_dir:
        extra["bin_dir"] = bin_dir
    ids = runner.enqueue(params, 1, seed_mode="fixed", kind="benchmark", extra=extra)
    return {"job_id": ids[0]}


@app.get("/api/engines")
def engines():
    return list_engines()


@app.get("/api/compare")
def compare(a: int, b: int):
    """How far apart two pictures are (same size): PSNR, mean and max absolute difference per channel."""
    from . import compare as cmp
    try:
        return cmp.metrics(a, b)
    except FileNotFoundError:
        _bad("not_found", 404)
    except ValueError as e:
        _bad(str(e))


@app.get("/api/compare/diff")
def compare_diff(a: int, b: int, gain: int = 8):
    from . import compare as cmp
    try:
        data = cmp.diff_png(a, b, max(1, min(gain, 64)))
    except FileNotFoundError:
        _bad("not_found", 404)
    except ValueError as e:
        _bad(str(e))
    return Response(data, media_type="image/png")


@app.delete("/api/benchmarks/{bid}")
def bench_delete(bid: int):
    db.execute("DELETE FROM benchmarks WHERE id=?", (bid,))
    return {"ok": True}


# ---------------- lifecycle ----------------
@app.post("/api/shutdown")
def shutdown(request: Request):
    if request.headers.get("x-studio-token") != SERVER_TOKEN:
        _bad("forbidden", 403)
    runner.shutdown()

    def _exit():
        import time as _t
        end = _t.time() + 25
        _t.sleep(0.5)
        while runner.current is not None and _t.time() < end:   # let the worker kill the engine tree first
            _t.sleep(0.25)
        metrics.sampler.stop()
        log.info("shutdown requested via /api/shutdown (stop-studio); exiting")
        _t.sleep(0.3)
        os._exit(0)
    import threading
    threading.Thread(target=_exit, daemon=True).start()
    return {"ok": True}


@app.post("/api/restart")
def restart(request: Request):
    """Restart the Studio server (new settings such as the port, or an update). Same-origin requests only."""
    origin = (request.headers.get("origin") or "").split("://", 1)[-1].split(":")[0].lower()
    if origin not in ("127.0.0.1", "localhost", "[::1]"):
        _bad("forbidden", 403)
    import sys as _sys
    from pathlib import Path as _P
    launcher = _P(__file__).resolve().parents[1] / "launcher.py"
    cmd = [_sys.executable, str(launcher), "start-after", str(os.getpid())]
    try:
        if os.name == "nt":
            _sys.path.insert(0, str(launcher.parent))
            import launcher as _l
            how = _l.spawn_windows(cmd, str(launcher.parent))
        else:
            subprocess.Popen(cmd, cwd=str(launcher.parent), start_new_session=True,
                             stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            how = "popen"
    except Exception as e:  # noqa: BLE001
        log.exception("restart spawn failed")
        _bad("restart_failed", 500, detail=str(e)[:200])
    log.info("restart requested; helper started via %s", how)
    runner.shutdown()

    def _exit():
        import time as _t
        end = _t.time() + 25
        _t.sleep(0.5)
        while runner.current is not None and _t.time() < end:
            _t.sleep(0.25)
        metrics.sampler.stop()
        log.info("exiting for restart")
        os._exit(0)
    import threading
    threading.Thread(target=_exit, daemon=True).start()
    return {"ok": True}


# ---------------- frontend ----------------
if (FRONTEND_DIST / "assets").is_dir():
    app.mount("/assets", StaticFiles(directory=str(FRONTEND_DIST / "assets")), name="assets")


@app.get("/{path:path}", include_in_schema=False)
def spa(path: str):
    if path.startswith("api/"):
        _bad("not_found", 404)
    index = FRONTEND_DIST / "index.html"
    candidate = (FRONTEND_DIST / path).resolve()
    if path and candidate.is_file():
        try:
            candidate.relative_to(FRONTEND_DIST.resolve())
            nc = {"Cache-Control": "no-cache"} if candidate.name in ("sw.js", "manifest.webmanifest") else None
            return FileResponse(candidate, headers=nc)
        except ValueError:
            pass
    if index.is_file():
        return FileResponse(index, headers={"Cache-Control": "no-cache"})
    return JSONResponse({"error": "frontend_not_built", "hint": "run setup-studio.bat"}, status_code=503)

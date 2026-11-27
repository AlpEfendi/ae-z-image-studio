"""Studio backend tests. No GPU needed: tests/fake_generate.py stands in for scripts/generate.py.

Run:  studio\\.venv\\Scripts\\python -m pytest studio\\tests -q
"""
import json
import os
import shutil
import sys
import time
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
REAL_ROOT = HERE.parents[1]


@pytest.fixture(scope="module")
def env(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("studio")
    root = tmp / "project"
    (root / "outputs").mkdir(parents=True)
    (root / "models").mkdir()
    (root / "bin").mkdir()
    (root / "prompts").mkdir()
    (root / "prompts" / "eiffel.txt").write_text("Eiffel tower test prompt", encoding="utf-8")
    # real finished runs from this project, when available (gallery import test)
    src = REAL_ROOT / "outputs"
    copied = 0
    if src.is_dir():
        for d in sorted(src.iterdir()):
            if (d / "run.json").is_file():
                shutil.copytree(d, root / "outputs" / d.name)
                copied += 1
    os.environ["ZSTUDIO_HOME"] = str(tmp / "home")
    os.environ["ZSTUDIO_PROJECT_ROOT"] = str(root)
    os.environ["ZSTUDIO_GENERATE_SCRIPT"] = str(HERE / "fake_generate.py")
    os.environ["FAKE_DELAY"] = "0.02"
    sys.path.insert(0, str(REAL_ROOT / "studio" / "backend"))
    from fastapi.testclient import TestClient
    from zstudio.app import app
    with TestClient(app) as c:
        yield {"client": c, "root": root, "copied": copied}


def wait_jobs(c, ids, timeout=30):
    end = time.time() + timeout
    while time.time() < end:
        js = {j["id"]: j for j in c.get("/api/jobs").json()["jobs"]}
        if all(js.get(i, {}).get("status") in ("done", "failed", "cancelled") for i in ids):
            return [js[i] for i in ids]
        time.sleep(0.1)
    raise AssertionError("jobs did not finish: %s" % ids)


def test_health_and_status(env):
    c = env["client"]
    assert c.get("/api/health").json()["ok"]
    s = c.get("/api/status").json()
    assert s["app"] == "Z-Image Studio"
    assert set(s["models"]) == {"diffusion", "llm", "vae"}


def test_gallery_import_only_successful(env):
    c = env["client"]
    items = c.get("/api/images").json()["items"]
    ok_dirs = [d for d in (env["root"] / "outputs").iterdir()
               if json.loads((d / "run.json").read_text()).get("result") == "OK" and (d / "image.png").is_file()]
    assert len(items) == len(ok_dirs)
    for i in items:
        assert i["vae_mode"] == "legacy"
        assert c.get("/api/images/%d/thumb" % i["id"]).status_code == 200


def test_presets_mark_tested(env):
    c = env["client"]
    p = c.get("/api/presets").json()
    if env["copied"]:
        assert "768x1344" in p["tested"] and "2048x2048" in p["tested"]
        ultra = p["tiers"]["ultra"][0]
        assert ultra["width"] == 2048 and ultra["tested"]
    assert any(not x["tested"] for x in p["tiers"]["high"])


def test_estimate(env):
    c = env["client"]
    e = c.get("/api/estimate", params={"width": 1152, "height": 2048}).json()
    if env["copied"]:
        assert e["method"] == "same_size" and abs(e["seconds"] - 84.4) < 0.01
        e2 = c.get("/api/estimate", params={"width": 1536, "height": 1536}).json()
        assert e2["method"] == "interpolated" and 84 < e2["seconds"] < 213


def test_validation(env):
    c = env["client"]
    assert c.post("/api/generate", json={"prompt": "", "width": 768, "height": 1344}).status_code == 400
    assert c.post("/api/generate", json={"prompt": "x", "width": 770, "height": 1344}).status_code == 400
    assert c.post("/api/generate", json={"prompt": "x", "width": 4096, "height": 1344}).status_code == 400
    r = c.post("/api/generate", json={"prompt": "x", "width": 768, "height": 1344, "vae_mode": "auto"})
    assert r.status_code == 400 and r.json()["detail"]["error"] == "vae_requires_experimental"


def test_generate_random_seed_and_turkish(env):
    c = env["client"]
    prompt = "Çay bahçesinde ışık, İstanbul — ğüşöç test"
    r = c.post("/api/generate", json={"prompt": prompt, "width": 768, "height": 1344, "seed_mode": "random"})
    jid = r.json()["job_ids"][0]
    j = wait_jobs(c, [jid])[0]
    assert j["status"] == "done", j
    img = c.get("/api/images/%d" % j["image_id"]).json()
    assert img["prompt"] == prompt
    assert img["seed"] == j["params"]["seed"]          # backend-chosen seed is recorded
    assert c.get("/api/images/%d/file" % j["image_id"]).status_code == 200


def test_batch_sequential(env):
    c = env["client"]
    r = c.post("/api/generate", json={"prompt": "batch", "width": 512, "height": 512, "seed": 100,
                                      "seed_mode": "fixed", "count": 4})
    ids = r.json()["job_ids"]
    js = wait_jobs(c, ids, 60)
    assert [j["params"]["seed"] for j in js] == [100, 101, 102, 103]
    # sequential: each starts after the previous finished
    for a, b in zip(js, js[1:]):
        assert b["started_at"] >= a["finished_at"]


def test_cancel_then_generate_again(env):
    c = env["client"]
    os.environ["FAKE_MODE"] = "slow"
    try:
        jid = c.post("/api/generate", json={"prompt": "slow", "width": 512, "height": 512}).json()["job_ids"][0]
        for _ in range(100):
            j = c.get("/api/jobs/%d" % jid).json()
            if j["status"] == "running" and j.get("live", {}).get("stage") == "sampling":
                break
            time.sleep(0.1)
        assert c.post("/api/jobs/%d/cancel" % jid).json()["ok"]
        j = wait_jobs(c, [jid], 40)[0]
        assert j["status"] == "cancelled"
        assert j["error"]["code"] == "CANCELLED"
    finally:
        os.environ["FAKE_MODE"] = "ok"
    jid2 = c.post("/api/generate", json={"prompt": "after cancel", "width": 512, "height": 512}).json()["job_ids"][0]
    assert wait_jobs(c, [jid2])[0]["status"] == "done"


def test_failure_is_friendly(env):
    c = env["client"]
    os.environ["FAKE_MODE"] = "cudnn"
    try:
        jid = c.post("/api/generate", json={"prompt": "fail", "width": 512, "height": 512}).json()["job_ids"][0]
        j = wait_jobs(c, [jid])[0]
    finally:
        os.environ["FAKE_MODE"] = "ok"
    assert j["status"] == "failed" and j["error"]["code"] == "VAE_CUDNN"
    nid = c.post("/api/jobs/%d/retry" % jid).json()["job_id"]
    nj = wait_jobs(c, [nid])[0]
    assert nj["status"] == "done" and nj["params"]["vae_mode"] == "legacy"


def test_queue_reorder_and_remove(env):
    c = env["client"]
    c.post("/api/queue/pause", json={"paused": True})
    ids = c.post("/api/generate", json={"prompt": "q", "width": 512, "height": 512, "count": 3}).json()["job_ids"]
    assert c.post("/api/jobs/%d/move" % ids[2], json={"direction": "top"}).json()["ok"]
    pend = [j["id"] for j in c.get("/api/jobs").json()["jobs"] if j["status"] == "pending"]
    assert pend[:3] == [ids[2], ids[0], ids[1]]
    assert c.delete("/api/jobs/%d" % ids[0]).json()["ok"]
    assert c.post("/api/queue/cancel_all").json()["cancelled"] >= 2
    c.post("/api/queue/pause", json={"paused": False})


def test_export_formats(env, tmp_path):
    c = env["client"]
    iid = c.get("/api/images").json()["items"][0]["id"]
    from PIL import Image
    import io
    for fmt, magic in (("png", b"\x89PNG"), ("jpeg", b"\xff\xd8"), ("webp", b"RIFF")):
        r = c.get("/api/images/%d/download" % iid, params={"fmt": fmt, "quality": 80, "width": 256})
        assert r.status_code == 200 and r.content[:4].startswith(magic[:4])
        im = Image.open(io.BytesIO(r.content))
        assert im.size[0] == 256
    r = c.post("/api/export", json={"ids": [iid], "fmt": "webp", "folder": str(tmp_path / "ex"), "metadata": False})
    assert len(r.json()["written"]) == 1


def test_original_untouched_by_export(env):
    c = env["client"]
    img = c.get("/api/images").json()["items"][0]
    p = Path(env["root"] / "outputs" / img["folder_name"] / "image.png")
    before = (p.stat().st_mtime, p.stat().st_size)
    c.get("/api/images/%d/download" % img["id"], params={"fmt": "jpeg", "width": 300})
    assert (p.stat().st_mtime, p.stat().st_size) == before


def test_favorites_and_rename_persist(env):
    c = env["client"]
    iid = c.get("/api/images").json()["items"][0]["id"]
    c.patch("/api/images/%d" % iid, json={"favorite": True, "title": "Başlık ğ"})
    favs = c.get("/api/images", params={"favorite": True}).json()["items"]
    assert any(i["id"] == iid and i["title"] == "Başlık ğ" for i in favs)


def test_prompts_crud_import_export(env):
    c = env["client"]
    lib = c.get("/api/prompts").json()
    assert len(lib["categories"]) == 13
    assert all(any(p["category"] == cat for p in lib["items"]) for cat in lib["categories"])
    p = c.post("/api/prompts", json={"title": "Benim", "text": "my prompt ş", "category": "portrait"}).json()
    c.put("/api/prompts/%d" % p["id"], json={"title": "Edit", "text": "edited", "category": "food", "favorite": True})
    exp = json.loads(c.get("/api/prompts/export").content)
    assert any(x["text"] == "edited" for x in exp["prompts"])
    c.delete("/api/prompts/%d" % p["id"])
    assert c.post("/api/prompts/import", json=exp).json()["added"] == 1


def test_settings_persist(env):
    c = env["client"]
    r = c.put("/api/settings", json={"language": "en", "jpeg_quality": 77})
    assert r.status_code == 200
    from zstudio.config import Settings, SETTINGS_PATH
    s2 = Settings(SETTINGS_PATH)
    assert s2.get("language") == "en" and s2.get("jpeg_quality") == 77
    assert c.put("/api/settings", json={"port": 80}).status_code == 400
    c.put("/api/settings", json={"language": "tr"})


def test_local_only(env):
    c = env["client"]
    assert c.get("/api/health", headers={"host": "evil.example.com"}).status_code == 403
    assert c.post("/api/generate", headers={"origin": "https://evil.example.com"},
                  json={"prompt": "x", "width": 512, "height": 512}).status_code == 403
    assert c.post("/api/shutdown").status_code == 403


def test_path_traversal(env):
    c = env["client"]
    assert c.get("/api/images/99999/file").status_code == 404
    r = c.get("/../../etc/passwd")
    assert r.status_code in (404, 503) or b"root:" not in r.content
    assert c.post("/api/open_dir", json={"which": "C:/Windows"}).status_code == 400


def test_benchmark(env):
    c = env["client"]
    jid = c.post("/api/benchmarks/run", json={"width": 1024, "height": 1024}).json()["job_id"]
    assert wait_jobs(c, [jid])[0]["status"] == "done"
    b = c.get("/api/benchmarks").json()["items"][0]
    assert b["status"] == "ok" and b["config"]["vae_mode"] == "legacy" and b["seed"] == 42


def test_log_parser_on_real_log():
    sys.path.insert(0, str(REAL_ROOT / "studio" / "backend"))
    from zstudio.logparse import ProgressTracker
    p = REAL_ROOT / "outputs" / "20261126_160938_highres_test" / "log.txt"
    if not p.is_file():
        pytest.skip("real log not present")
    t = ProgressTracker(8)
    text = p.read_text(encoding="utf-8", errors="replace")
    stages = []
    for i in range(0, len(text), 300):
        t.feed(text[i:i + 300])
        if not stages or stages[-1] != t.stage:
            stages.append(t.stage)
    assert stages == ["preparing", "loading", "text_encoding", "sampling", "vae_decoding", "saving"]
    assert t.step == 8 and t.times["sampling"] == 74.93


def test_engines_and_compare(env):
    c = env["client"]
    eng = c.get("/api/engines").json()
    assert eng[0]["id"] == "default"
    assert c.post("/api/benchmarks/run", json={"width": 512, "height": 512, "engine": "engines/../../x"}).status_code == 400
    ids = [i["id"] for i in c.get("/api/images", params={"size": "512x512"}).json()["items"][:2]]
    m = c.get("/api/compare", params={"a": ids[0], "b": ids[0]}).json()
    assert m["identical"] and m["psnr_db"] is None
    m2 = c.get("/api/compare", params={"a": ids[0], "b": ids[1]}).json()
    assert "psnr_db" in m2
    assert c.get("/api/compare/diff", params={"a": ids[0], "b": ids[1]}).status_code == 200


def test_performance_profile_routes_to_server(env):
    c = env["client"]
    c.put("/api/settings", json={"profile": "performance"})
    c.post("/api/queue/pause", json={"paused": True})
    jid = c.post("/api/generate", json={"prompt": "p", "width": 512, "height": 512}).json()["job_ids"][0]
    assert c.get("/api/jobs/%d" % jid).json()["params"]["mode"] == "server"
    c.post("/api/jobs/%d/cancel" % jid)
    c.post("/api/queue/pause", json={"paused": False})
    c.put("/api/settings", json={"profile": "stable"})


def test_quality_profile_routes_large_sizes_to_cpu_vae(env):
    c = env["client"]
    c.put("/api/settings", json={"profile": "quality"})
    c.post("/api/queue/pause", json={"paused": True})
    small = c.post("/api/generate", json={"prompt": "p", "width": 768, "height": 1344}).json()["job_ids"][0]
    big = c.post("/api/generate", json={"prompt": "p", "width": 2048, "height": 2048}).json()["job_ids"][0]
    assert "mode" not in c.get("/api/jobs/%d" % small).json()["params"]
    assert c.get("/api/jobs/%d" % big).json()["params"]["mode"] == "cpuvae"
    c.post("/api/queue/cancel_all")
    c.post("/api/queue/pause", json={"paused": False})
    c.put("/api/settings", json={"profile": "stable"})

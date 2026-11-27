import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  AlertTriangle, ArrowLeftRight, BookmarkPlus, CheckCircle2, ChevronDown, Copy, Dice5, History, ImagePlus, Lock,
  LockOpen, Sparkles, Trash2, LayoutTemplate, Link2, Link2Off, Search,
} from "lucide-react";
import { api, imgUrl, thumbUrl, type Estimate, type ImageItem, type Presets, type PromptItem } from "../api";
import { useApp } from "../store";
import { cls, copyText, fmtSecs, RATIOS, snap16, validSize } from "../util";
import { AspectIcon, Empty, Toggle } from "../components/ui";
import { Viewer } from "../components/Viewer";
import { InfoPanel } from "../components/InfoPanel";
import { LiveProgress } from "../components/LiveProgress";

type Tier = "fast" | "standard" | "high" | "ultra" | "custom";
const TIERS: Tier[] = ["fast", "standard", "high", "ultra", "custom"];
const COUNTS = [1, 2, 4, 8, 16];
const FORM_KEY = "zs-form";

type Form = {
  prompt: string; tier: Tier; ratio: string; width: number; height: number; seedMode: "random" | "fixed"; seed: number;
  seedLocked: boolean; count: number; vae: string; overlap: boolean; lockRatio: boolean;
};

function loadForm(): Partial<Form> {
  try { return JSON.parse(localStorage.getItem(FORM_KEY) || "{}"); } catch { return {}; }
}

function tierOf(presets: Presets | null, w: number, h: number): Tier {
  if (!presets) return "standard";
  for (const t of ["fast", "standard", "high", "ultra"] as Tier[]) if (presets.tiers[t]?.some((p) => p.width === w && p.height === h)) return t;
  return "custom";
}

export default function Generate() {
  const { t, lang, settings, toast, errText, draft, setDraft, snap, imagesVersion, go } = useApp();
  const saved = useMemo(loadForm, []);
  const [f, setF] = useState<Form>({
    prompt: saved.prompt ?? "", tier: saved.tier ?? "standard", ratio: saved.ratio ?? settings?.default_aspect ?? "9:16",
    width: saved.width ?? settings?.default_width ?? 720, height: saved.height ?? settings?.default_height ?? 1280,
    seedMode: saved.seedMode ?? settings?.default_seed_mode ?? "random", seed: saved.seed ?? 42, seedLocked: saved.seedLocked ?? false,
    count: saved.count ?? 1, vae: saved.vae ?? settings?.default_vae_mode ?? "legacy", overlap: saved.overlap ?? true,
    lockRatio: saved.lockRatio ?? true,
  });
  const set = (p: Partial<Form>) => setF((x) => ({ ...x, ...p }));
  const [presets, setPresets] = useState<Presets | null>(null);
  const [est, setEst] = useState<Estimate | null>(null);
  const [recent, setRecent] = useState<ImageItem[]>([]);
  const [focus, setFocus] = useState<ImageItem | null>(null);
  const [lastSeed, setLastSeed] = useState<number | null>(null);
  const [adv, setAdv] = useState(false);
  const [tplOpen, setTplOpen] = useState(false);
  const [customCount, setCustomCount] = useState(false);
  const [busy, setBusy] = useState(false);
  const firstLoad = useRef(true);
  const experimental = settings?.profile === "experimental";

  useEffect(() => { localStorage.setItem(FORM_KEY, JSON.stringify(f)); }, [f]);
  useEffect(() => { api.get<Presets>("/api/presets").then((p) => { setPresets(p); if (!saved.tier) set({ tier: tierOf(p, f.width, f.height) }); }); }, [imagesVersion]); // eslint-disable-line
  useEffect(() => { if (!experimental && f.vae !== "legacy") set({ vae: "legacy" }); }, [experimental]); // eslint-disable-line

  // reuse prompt / settings handed over from gallery or library
  useEffect(() => {
    if (!draft) return;
    const p: Partial<Form> = {};
    if (draft.prompt !== undefined) p.prompt = draft.prompt;
    if (draft.width && draft.height) {
      p.width = draft.width; p.height = draft.height; p.tier = tierOf(presets, draft.width, draft.height);
      const r = RATIOS.find(([, a, b]) => Math.abs(draft.width! / draft.height! - a / b) < 0.02);
      if (r) p.ratio = r[0];
    }
    if (draft.seed !== undefined) { p.seed = draft.seed; p.seedMode = "fixed"; }
    if (draft.vae_mode) p.vae = experimental ? draft.vae_mode : "legacy";
    set(p);
    setDraft(null);
  }, [draft]); // eslint-disable-line

  const loadRecent = useCallback(async () => {
    const r = await api.get<{ items: ImageItem[] }>("/api/images?limit=40");
    setRecent(r.items);
    setFocus((cur) => {
      if (firstLoad.current || !cur) { firstLoad.current = false; return r.items[0] ?? null; }
      const newest = r.items[0];
      if (newest && newest.source === "studio" && newest.created_at > (cur.created_at ?? 0)) return newest;
      return r.items.find((i) => i.id === cur.id) ?? r.items[0] ?? null;
    });
    if (r.items[0]?.source === "studio") setLastSeed(r.items[0].seed);
  }, []);
  useEffect(() => { loadRecent(); }, [loadRecent, imagesVersion]);

  const sizeOk = validSize(f.width) && validSize(f.height);
  useEffect(() => {
    if (!sizeOk) { setEst(null); return; }
    const h = setTimeout(() => api.get<Estimate>(`/api/estimate?width=${f.width}&height=${f.height}&vae_mode=${f.vae}`).then(setEst).catch(() => setEst(null)), 150);
    return () => clearTimeout(h);
  }, [f.width, f.height, f.vae, sizeOk, imagesVersion]);

  const tierPresets = f.tier === "custom" ? [] : presets?.tiers[f.tier] ?? [];
  const ratiosInTier = new Set(tierPresets.map((p) => p.ratio));
  const sizesForRatio = tierPresets.filter((p) => p.ratio === f.ratio);
  const tested = presets?.tested[`${f.width}x${f.height}`];

  const pickTier = (tier: Tier) => {
    if (tier === "custom") return set({ tier });
    const list = presets?.tiers[tier] ?? [];
    const p = list.find((x) => x.ratio === f.ratio) ?? list[0];
    if (p) set({ tier, ratio: p.ratio, width: p.width, height: p.height });
    else set({ tier });
  };
  const pickRatio = (ratio: string) => {
    if (f.tier === "custom") {
      const [, a, b] = RATIOS.find((r) => r[0] === ratio)!;
      const long = Math.max(f.width, f.height);
      const w = a >= b ? long : snap16((long * a) / b), h = a >= b ? snap16((long * b) / a) : long;
      return set({ ratio, width: w, height: h });
    }
    const p = tierPresets.find((x) => x.ratio === ratio);
    if (p) set({ ratio, width: p.width, height: p.height });
  };
  const setW = (w: number) => {
    if (f.lockRatio && f.width && f.height) set({ width: w, height: snap16((w * f.height) / f.width) });
    else set({ width: w });
  };
  const setH = (h: number) => {
    if (f.lockRatio && f.width && f.height) set({ height: h, width: snap16((h * f.width) / f.height) });
    else set({ height: h });
  };

  const current = snap?.current;
  const pending = snap?.counts?.pending ?? 0;
  const randomSeed = () => Math.floor(Math.random() * 2147483647);

  const generate = async () => {
    if (!f.prompt.trim()) return toast(t("err.prompt_empty"), "err");
    if (!sizeOk) return toast(t("gen.size_err"), "err");
    setBusy(true);
    try {
      const r = await api.post<{ job_ids: number[] }>("/api/generate", {
        prompt: f.prompt, width: f.width, height: f.height, seed_mode: f.seedMode,
        seed: f.seedMode === "fixed" ? f.seed : null, count: f.count, vae_mode: f.vae, overlap: f.overlap,
      });
      if (current || r.job_ids.length > 1) toast(t("gen.queued", { n: r.job_ids.length }), "info");
    } catch (e) { toast(errText(e), "err"); } finally { setBusy(false); }
  };

  const savePrompt = async () => {
    if (!f.prompt.trim()) return;
    try { await api.post("/api/prompts", { title: f.prompt.split(/\s+/).slice(0, 6).join(" "), text: f.prompt, category: "custom" }); toast(t("gen.saved_prompt")); }
    catch (e) { toast(errText(e), "err"); }
  };

  const idx = focus ? recent.findIndex((r) => r.id === focus.id) : -1;
  const updateImage = (i: ImageItem) => { setFocus(i); setRecent((r) => r.map((x) => (x.id === i.id ? i : x))); };
  const onKey = (e: React.KeyboardEvent) => { if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) generate(); };

  return (
    <div className="flex h-full min-h-0">
      {/* ---------- left: settings ---------- */}
      <aside className="w-[352px] shrink-0 border-r border-line bg-panel flex flex-col min-h-0">
        <div className="flex-1 overflow-auto px-4 py-4 space-y-5">
          <section>
            <div className="label mb-2">{t("gen.model")}</div>
            <div className="relative">
              <select className="input appearance-none pr-8" value="z-image-turbo-q8_0" onChange={() => {}}>
                <option value="z-image-turbo-q8_0">Z-Image-Turbo · Q8_0 GGUF</option>
              </select>
              <ChevronDown size={14} className="absolute right-3 top-1/2 -translate-y-1/2 text-faint pointer-events-none" />
            </div>
          </section>

          <section>
            <div className="flex items-center justify-between mb-2">
              <span className="label">{t("gen.prompt")}</span>
              <div className="flex items-center -mr-1.5">
                <div className="relative">
                  <button className="icon-btn h-7 w-7" title={t("gen.templates")} onClick={() => setTplOpen((v) => !v)}><LayoutTemplate size={14} /></button>
                  {tplOpen && <Templates onPick={(p) => { set({ prompt: p }); setTplOpen(false); }} onClose={() => setTplOpen(false)} />}
                </div>
                <button className="icon-btn h-7 w-7" title={t("gen.save")} onClick={savePrompt}><BookmarkPlus size={14} /></button>
                <button className="icon-btn h-7 w-7" title={t("gen.copy")} onClick={async () => { await copyText(f.prompt); toast(t("info.copied"), "info"); }}><Copy size={14} /></button>
                <button className="icon-btn h-7 w-7" title={t("gen.clear")} onClick={() => set({ prompt: "" })}><Trash2 size={14} /></button>
              </div>
            </div>
            <textarea
              value={f.prompt} onChange={(e) => set({ prompt: e.target.value })} onKeyDown={onKey}
              placeholder={t("gen.prompt_ph")} spellCheck={false}
              className="w-full min-h-[150px] max-h-[340px] resize-y bg-raised border border-line rounded-xl p-3 leading-relaxed outline-none focus:border-accent/60 placeholder:text-faint transition-colors"
            />
            <div className="flex justify-between text-[11px] text-faint mt-1 tabular-nums">
              <span>Ctrl + Enter</span><span>{t("gen.chars", { n: f.prompt.length })}</span>
            </div>
          </section>

          <section>
            <div className="label mb-2">{t("gen.resolution")}</div>
            <div className="seg mb-3">
              {TIERS.map((x) => <button key={x} className={f.tier === x ? "on" : ""} onClick={() => pickTier(x)}>{t(`gen.tier.${x}`)}</button>)}
            </div>
            <div className="grid grid-cols-5 gap-1.5">
              {RATIOS.map(([r, a, b]) => {
                const disabled = f.tier !== "custom" && !ratiosInTier.has(r);
                const on = f.ratio === r;
                return (
                  <button key={r} disabled={disabled} onClick={() => pickRatio(r)} title={r}
                    className={cls("h-14 rounded-lg border flex flex-col items-center justify-center gap-1 transition disabled:opacity-25",
                      on ? "border-accent/60 bg-accent/10 text-fg" : "border-line bg-raised text-muted hover:text-fg")}>
                    <AspectIcon w={a} h={b} active={on} />
                    <span className="text-[10.5px] tabular-nums">{r}</span>
                  </button>
                );
              })}
            </div>

            {f.tier !== "custom" ? (
              <div className="mt-3 space-y-1.5">
                {sizesForRatio.map((p) => {
                  const on = p.width === f.width && p.height === f.height;
                  return (
                    <button key={`${p.width}x${p.height}`} onClick={() => set({ width: p.width, height: p.height })}
                      className={cls("w-full flex items-center justify-between h-9 px-3 rounded-lg border text-[12.5px] transition",
                        on ? "border-accent/60 bg-accent/10" : "border-line bg-raised hover:bg-line/40")}>
                      <span className="tabular-nums">{p.width} × {p.height}</span>
                      {p.tested
                        ? <span className="badge bg-ok/10 text-ok"><CheckCircle2 size={11} />{t("gen.tested")}</span>
                        : <span className="badge bg-line/60 text-faint">{t("gen.untested")}</span>}
                    </button>
                  );
                })}
              </div>
            ) : (
              <div className="mt-3 flex items-end gap-2 animate-fadein">
                <label className="flex-1"><span className="text-[11px] text-faint">{t("gen.width")}</span>
                  <input className={cls("input mt-1 tabular-nums", !validSize(f.width) && "!border-bad/60")} type="number" step={16} min={256} max={2048}
                    value={f.width} onChange={(e) => setW(+e.target.value)} onBlur={() => set({ width: snap16(f.width) })} /></label>
                <button className="icon-btn mb-0.5" title={t("gen.swap")} onClick={() => set({ width: f.height, height: f.width })}><ArrowLeftRight size={15} /></button>
                <label className="flex-1"><span className="text-[11px] text-faint">{t("gen.height")}</span>
                  <input className={cls("input mt-1 tabular-nums", !validSize(f.height) && "!border-bad/60")} type="number" step={16} min={256} max={2048}
                    value={f.height} onChange={(e) => setH(+e.target.value)} onBlur={() => set({ height: snap16(f.height) })} /></label>
                <button className={cls("icon-btn mb-0.5", f.lockRatio && "text-accent")} title={t("gen.lock")} onClick={() => set({ lockRatio: !f.lockRatio })}>
                  {f.lockRatio ? <Link2 size={15} /> : <Link2Off size={15} />}
                </button>
              </div>
            )}
            {f.tier === "custom" && !sizeOk && <p className="text-[11.5px] text-bad mt-2">{t("gen.size_err")}</p>}
            {sizeOk && !tested && (
              <div className="mt-2.5 flex gap-2 text-[11.5px] text-warn/95 leading-relaxed"><AlertTriangle size={13} className="shrink-0 mt-0.5" />{t("gen.untested_warn")}</div>
            )}
          </section>

          <section>
            <div className="label mb-2">{t("gen.seed")}</div>
            <div className="seg mb-2">
              <button className={f.seedMode === "random" ? "on" : ""} disabled={f.seedLocked} onClick={() => set({ seedMode: "random" })}>{t("gen.seed_random")}</button>
              <button className={f.seedMode === "fixed" ? "on" : ""} onClick={() => set({ seedMode: "fixed" })}>{t("gen.seed_fixed")}</button>
            </div>
            <div className="flex gap-1.5">
              <input className="input tabular-nums" type="number" min={0} max={2147483647} disabled={f.seedMode === "random" || f.seedLocked}
                value={f.seedMode === "random" ? "" : f.seed} placeholder={t("gen.seed_random")}
                onChange={(e) => set({ seed: Math.max(0, Math.min(2147483647, Math.floor(+e.target.value || 0))) })} />
              <button className="icon-btn h-9 w-9 border border-line bg-raised" title={t("gen.seed_new")} disabled={f.seedLocked}
                onClick={() => set({ seed: randomSeed(), seedMode: "fixed" })}><Dice5 size={15} /></button>
              <button className="icon-btn h-9 w-9 border border-line bg-raised" title={t("gen.seed_last")} disabled={lastSeed == null || f.seedLocked}
                onClick={() => lastSeed != null && set({ seed: lastSeed, seedMode: "fixed" })}><History size={15} /></button>
              <button className="icon-btn h-9 w-9 border border-line bg-raised" title={t("gen.seed_copy")} disabled={f.seedMode === "random"}
                onClick={async () => { await copyText(String(f.seed)); toast(t("info.copied"), "info"); }}><Copy size={15} /></button>
              <button className={cls("icon-btn h-9 w-9 border border-line bg-raised", f.seedLocked && "text-accent border-accent/50")} title={t("gen.seed_lock")}
                onClick={() => set({ seedLocked: !f.seedLocked, seedMode: "fixed" })}>{f.seedLocked ? <Lock size={15} /> : <LockOpen size={15} />}</button>
            </div>
            <p className="text-[11px] text-faint mt-1.5">{f.seedMode === "random" ? t("gen.seed_random_note") : f.count > 1 ? t("gen.seed_batch_note") : " "}</p>
          </section>

          <section>
            <div className="label mb-2">{t("gen.count")}</div>
            <div className="flex gap-1.5">
              <div className="seg flex-1">
                {COUNTS.map((n) => <button key={n} className={!customCount && f.count === n ? "on" : ""} onClick={() => { setCustomCount(false); set({ count: n }); }}>{n}</button>)}
                <button className={customCount ? "on" : ""} onClick={() => setCustomCount(true)}>{t("gen.custom")}</button>
              </div>
              {customCount && <input className="input w-16 tabular-nums" type="number" min={1} max={64} value={f.count}
                onChange={(e) => set({ count: Math.max(1, Math.min(64, Math.floor(+e.target.value || 1))) })} />}
            </div>
          </section>

          <section>
            <div className="label mb-2">{t("gen.vae")}</div>
            <div className="seg">
              {["legacy", "auto", "tiled"].map((m) => (
                <button key={m} className={f.vae === m ? "on" : ""} disabled={m !== "legacy" && !experimental} onClick={() => set({ vae: m })}>
                  <span className="capitalize">{m}</span>
                </button>
              ))}
            </div>
            <p className="text-[11px] text-faint mt-1.5 leading-relaxed">
              {f.vae === "legacy" ? t("gen.vae_legacy_safe") : <span className="text-warn">{t("gen.vae_exp")} · {f.vae === "auto" ? t("gen.vae_auto_warn") : t("gen.untested")}</span>}
              {!experimental && <> · {t("gen.vae_locked")}</>}
            </p>
          </section>

          <section>
            <button className="flex items-center gap-1.5 label hover:text-fg" onClick={() => setAdv((v) => !v)}>
              <ChevronDown size={13} className={cls("transition-transform", !adv && "-rotate-90")} />{t("gen.advanced")}
            </button>
            {adv && (
              <div className="mt-3 space-y-3 animate-fadein">
                <label className="flex items-start justify-between gap-3">
                  <span><span className="block">{t("gen.overlap")}</span><span className="text-[11px] text-faint">{t("gen.overlap_note")}</span></span>
                  <Toggle on={f.overlap} onChange={(v) => set({ overlap: v })} />
                </label>
                <div className="rounded-lg border border-line bg-raised/50 px-3 py-2">
                  <div className="text-[11px] text-faint mb-1">{t("gen.fixed_params")}</div>
                  {[["Steps", "8"], ["CFG Scale", "1.0"], ["Sampler", "Euler"], ["Scheduler", "Simple"], ["Flash Attention", "On"], ["Offload / mmap / eager-load", "On"]].map(([k, v]) => (
                    <div key={k} className="flex justify-between text-[12px] py-0.5"><span className="text-muted">{k}</span><span className="tabular-nums">{v}</span></div>
                  ))}
                </div>
              </div>
            )}
          </section>
        </div>

        <div className="p-4 border-t border-line space-y-2.5">
          <div className="text-[11.5px] text-muted flex items-center justify-between gap-2 min-h-[16px]">
            {est?.seconds != null ? (
              <>
                <span className="tabular-nums">{t("gen.est", { t: fmtSecs(est.seconds * f.count, lang) })}</span>
                <span className="text-faint truncate">
                  {est.method === "same_size" || est.method === "rotated_size" ? t("gen.est_basis_same", { n: est.runs })
                    : est.method === "interpolated" ? t("gen.est_basis_fit", { n: est.runs }) : t("gen.est_basis_extra")}
                </span>
              </>
            ) : <span className="text-faint">{sizeOk ? t("gen.est_none") : ""}</span>}
          </div>
          <button className="btn-primary w-full h-11 text-[14px] rounded-xl" onClick={generate} disabled={busy || !f.prompt.trim() || !sizeOk}>
            <Sparkles size={16} />
            {current || pending ? t("gen.add_queue") : f.count > 1 ? t("gen.generate_n", { n: f.count }) : t("gen.generate")}
            <span className="ml-1 text-[11px] opacity-60 tabular-nums">{f.width}×{f.height}</span>
          </button>
        </div>
      </aside>

      {/* ---------- center: preview ---------- */}
      <main className="flex-1 min-w-0 flex flex-col min-h-0 bg-bg">
        <div className="flex-1 min-h-0 p-4 relative">
          {focus ? (
            <Viewer key={focus.id} src={imgUrl(focus.id)} thumb={thumbUrl(focus.id)} width={focus.width} height={focus.height}
              onPrev={idx > 0 ? () => setFocus(recent[idx - 1]) : undefined}
              onNext={idx >= 0 && idx < recent.length - 1 ? () => setFocus(recent[idx + 1]) : undefined} />
          ) : (
            <div className="h-full checker rounded-xl2 flex items-center justify-center">
              <Empty icon={<ImagePlus size={20} />} title={t("gen.empty_title")} body={t("gen.empty_body")} />
            </div>
          )}
          {current && (
            <div className="absolute top-7 left-1/2 -translate-x-1/2 w-[min(640px,calc(100%-64px))] z-10">
              <LiveProgress job={current} />
              {pending > 0 && (
                <button onClick={() => go("queue")} className="mt-2 mx-auto block text-[11.5px] text-muted hover:text-fg">{t("top.queue", { n: pending })} →</button>
              )}
            </div>
          )}
        </div>
        {recent.length > 0 && (
          <div className="h-[84px] shrink-0 border-t border-line px-4 flex items-center gap-2 overflow-x-auto">
            {recent.map((r) => (
              <button key={r.id} onClick={() => setFocus(r)}
                className={cls("h-[60px] shrink-0 rounded-md overflow-hidden border-2 transition", focus?.id === r.id ? "border-accent" : "border-transparent opacity-70 hover:opacity-100")}
                style={{ aspectRatio: `${r.width}/${r.height}` }}>
                <img src={thumbUrl(r.id)} loading="lazy" className="h-full w-full object-cover" alt="" />
              </button>
            ))}
          </div>
        )}
      </main>

      {/* ---------- right: info ---------- */}
      <InfoPanel img={focus} onChange={updateImage} onReuse={(mode, i) => {
        if (mode === "prompt") set({ prompt: i.prompt });
        else set({ prompt: i.prompt, width: i.width, height: i.height, seed: i.seed, seedMode: "fixed", tier: tierOf(presets, i.width, i.height),
                   ratio: RATIOS.find(([, a, b]) => Math.abs(i.width / i.height - a / b) < 0.02)?.[0] ?? f.ratio,
                   vae: experimental ? i.vae_mode : "legacy" });
      }} />
    </div>
  );
}

function Templates({ onPick, onClose }: { onPick: (p: string) => void; onClose: () => void }) {
  const { t } = useApp();
  const [items, setItems] = useState<PromptItem[]>([]);
  const [cats, setCats] = useState<string[]>([]);
  const [cat, setCat] = useState("all");
  const [q, setQ] = useState("");
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => { api.get<{ items: PromptItem[]; categories: string[] }>("/api/prompts").then((r) => { setItems(r.items); setCats(r.categories); }); }, []);
  useEffect(() => {
    const f = (e: MouseEvent) => ref.current && !ref.current.contains(e.target as Node) && onClose();
    setTimeout(() => window.addEventListener("mousedown", f));
    return () => window.removeEventListener("mousedown", f);
  }, [onClose]);
  const list = items.filter((p) => (cat === "all" || p.category === cat) && (!q || (p.title + p.text).toLowerCase().includes(q.toLowerCase())));
  return (
    <div ref={ref} className="absolute left-0 top-8 z-30 w-[420px] card shadow-2xl animate-fadein flex flex-col max-h-[460px]">
      <div className="p-2.5 border-b border-line space-y-2">
        <div className="relative">
          <Search size={13} className="absolute left-2.5 top-1/2 -translate-y-1/2 text-faint" />
          <input className="input h-8 pl-8" autoFocus placeholder={t("pr.search")} value={q} onChange={(e) => setQ(e.target.value)} />
        </div>
        <div className="flex gap-1 overflow-x-auto pb-0.5">
          <button className={cls("chip h-6", cat === "all" && "chip-on")} onClick={() => setCat("all")}>{t("pr.all")}</button>
          {cats.map((c) => <button key={c} className={cls("chip h-6", cat === c && "chip-on")} onClick={() => setCat(c)}>{t(`cat.${c}`)}</button>)}
        </div>
      </div>
      <div className="overflow-auto p-1.5">
        {list.map((p) => (
          <button key={p.id} onClick={() => onPick(p.text)} className="w-full text-left rounded-lg px-2.5 py-2 hover:bg-raised">
            <div className="flex items-center gap-2"><span className="text-[12.5px] font-medium truncate">{p.title}</span><span className="text-[10.5px] text-faint shrink-0">{t(`cat.${p.category}`)}</span></div>
            <div className="text-[11.5px] text-muted line-clamp-2 mt-0.5">{p.text}</div>
          </button>
        ))}
        {!list.length && <div className="text-center text-faint py-8">{t("pr.empty")}</div>}
      </div>
    </div>
  );
}

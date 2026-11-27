import { useCallback, useEffect, useState } from "react";
import { CheckCircle2, ChevronDown, GitCompare, Lock, Play, Trash2, Timer } from "lucide-react";
import { api, thumbUrl } from "../api";
import { useApp } from "../store";
import { cls, fmtDate, fmtMiB, fmtSecs, validSize } from "../util";
import { Modal, PageHeader } from "../components/ui";

type Bench = {
  id: number; job_id: number; created_at: number; width: number; height: number; seed: number; prompt: string; status: string;
  seconds: number | null; config: { vae_mode: string; overlap: boolean; profile: string; no_throttle?: boolean; engine_id?: string; mode?: string; server_request_index?: number | null } | null;
  engine: { package: string | null } | null; stages: Record<string, number | boolean | null> | null; image_id: number | null;
};
type Engine = { id: string; name: string; engine_package: string | null; bin_dir: string };
type Cmp = { identical: boolean; psnr_db: number | null; mean_abs: number; max_abs: number; pixels_changed_pct: number; pixels_over_8_pct: number };
type Profile = { id: string; available: boolean; reason?: string };
type SizeStat = { width: number; height: number; vae_mode: string; runs: number; median_s: number; min_s: number; max_s: number };

export default function Benchmark() {
  const { t, lang, toast, errText, settings, saveSettings, snap, go } = useApp();
  const [items, setItems] = useState<Bench[]>([]);
  const [presets, setPresets] = useState<number[][]>([]);
  const [prompt, setPrompt] = useState("");
  const [seed, setSeed] = useState(42);
  const [size, setSize] = useState<[number, number]>([768, 1344]);
  const [custom, setCustom] = useState(false);
  const [profiles, setProfiles] = useState<Profile[]>([]);
  const [baseline, setBaseline] = useState<SizeStat[]>([]);
  const [engines, setEngines] = useState<Engine[]>([]);
  const [engine, setEngine] = useState("default");
  const [mode, setMode] = useState<"cli" | "server" | "cpuvae">("cli");
  const [vae, setVae] = useState("legacy");
  const [pick, setPick] = useState<number[]>([]);
  const [cmp, setCmp] = useState<{ a: Bench; b: Bench; m: Cmp | null; err?: string } | null>(null);

  const load = useCallback(() => {
    api.get<{ items: Bench[]; default_prompt: string; presets: number[][] }>("/api/benchmarks").then((r) => {
      setItems(r.items); setPresets(r.presets); setPrompt((p) => p || r.default_prompt);
    });
    api.get<{ by_size: SizeStat[] }>("/api/stats").then((r) => setBaseline(r.by_size));
  }, []);
  useEffect(() => { load(); }, [load, snap?.counts?.done]);
  useEffect(() => { api.get<Profile[]>("/api/profiles").then(setProfiles); api.get<Engine[]>("/api/engines").then(setEngines); }, []);
  const togglePick = (id: number) => setPick((p) => (p.includes(id) ? p.filter((x) => x !== id) : [...p.slice(-1), id]));
  const openCompare = async () => {
    const [a, b] = pick.map((id) => items.find((x) => x.id === id)!);
    if (!a?.image_id || !b?.image_id) return;
    setCmp({ a, b, m: null });
    try { setCmp({ a, b, m: await api.get<Cmp>(`/api/compare?a=${a.image_id}&b=${b.image_id}`) }); }
    catch (e) { setCmp({ a, b, m: null, err: errText(e) }); }
  };

  const run = async () => {
    try {
      await api.post("/api/benchmarks/run", { width: size[0], height: size[1], prompt, seed, vae_mode: mode === "cli" ? vae : "legacy", engine, mode });
      toast(t("bm.queued"), "info");
    } catch (e) { toast(errText(e), "err"); }
  };
  const groups = items.reduce<Record<string, Bench[]>>((acc, b) => { (acc[`${b.width}x${b.height}`] ||= []).push(b); return acc; }, {});
  const ok = validSize(size[0]) && validSize(size[1]);

  return (
    <div className="flex flex-col h-full min-h-0">
      <PageHeader title={t("bm.title")} sub={t("bm.intro")} />
      <div className="flex-1 overflow-auto p-6 space-y-6 max-w-[1200px] w-full mx-auto">
        <section>
          <div className="label mb-3">{t("bm.profiles")}</div>
          <div className="grid gap-3 grid-cols-[repeat(auto-fill,minmax(240px,1fr))]">
            {profiles.map((p) => {
              const active = settings?.profile === p.id;
              return (
                <button key={p.id} disabled={!p.available} onClick={() => p.available && saveSettings({ profile: p.id as "stable", ...(p.id !== "experimental" ? { default_vae_mode: "legacy" } : {}) })}
                  className={cls("card p-4 text-left transition disabled:opacity-55 disabled:cursor-not-allowed", active ? "border-accent/60 bg-accent/[0.06]" : p.available && "hover:border-faint/50")}>
                  <div className="flex items-center gap-2">
                    <span className="font-medium">{t(`prof.${p.id}`)}</span>
                    {active ? <span className="badge bg-accent/15 text-accent ml-auto"><CheckCircle2 size={11} />{t("prof.active")}</span>
                      : !p.available && <span className="badge bg-line/60 text-faint ml-auto"><Lock size={10} />{t("prof.unavailable")}</span>}
                  </div>
                  <p className="text-[12px] text-muted mt-2 leading-relaxed">{t(`prof.${p.id}_d`)}</p>
                </button>
              );
            })}
          </div>
        </section>

        <section className="card p-5">
          <div className="grid gap-5 lg:grid-cols-[1fr_320px]">
            <div>
              <div className="label mb-2">{t("bm.prompt")}</div>
              <textarea className="w-full min-h-[110px] bg-raised border border-line rounded-lg p-3 leading-relaxed outline-none focus:border-accent/60 text-[12.5px]" value={prompt} onChange={(e) => setPrompt(e.target.value)} />
            </div>
            <div className="space-y-3">
              <div className="label">{t("gen.resolution")}</div>
              <div className="grid grid-cols-2 gap-1.5">
                {presets.map(([w, h]) => (
                  <button key={`${w}x${h}`} className={cls("chip h-8 justify-center tabular-nums", !custom && size[0] === w && size[1] === h && "chip-on")} onClick={() => { setCustom(false); setSize([w, h]); }}>{w}×{h}</button>
                ))}
                <button className={cls("chip h-8 justify-center col-span-2", custom && "chip-on")} onClick={() => setCustom(true)}>{t("bm.custom")}</button>
              </div>
              {custom && (
                <div className="flex gap-2">
                  <input className="input tabular-nums" type="number" step={16} value={size[0]} onChange={(e) => setSize([+e.target.value, size[1]])} />
                  <input className="input tabular-nums" type="number" step={16} value={size[1]} onChange={(e) => setSize([size[0], +e.target.value])} />
                </div>
              )}
              <label className="flex items-center gap-2"><span className="text-muted w-12 shrink-0">{t("bm.engine")}</span>
                <div className="relative flex-1">
                  <select className="input appearance-none pr-8" value={engine} onChange={(e) => setEngine(e.target.value)}>
                    {engines.map((e) => <option key={e.id} value={e.id}>{e.name}{e.engine_package ? ` — ${e.engine_package.replace(".zip", "")}` : ""}</option>)}
                  </select>
                  <ChevronDown size={14} className="absolute right-3 top-1/2 -translate-y-1/2 text-faint pointer-events-none" />
                </div></label>
              <div className="seg">
                <button className={mode === "cli" ? "on" : ""} onClick={() => setMode("cli")}>sd-cli</button>
                <button className={mode === "server" ? "on" : ""} onClick={() => setMode("server")}>{t("bm.server")}</button>
                <button className={mode === "cpuvae" ? "on" : ""} onClick={() => setMode("cpuvae")}>{t("bm.cpuvae")}</button>
              </div>
              {mode === "cli" && (
                <div className="seg">
                  {["legacy", "auto", "tiled"].map((m) => (
                    <button key={m} className={vae === m ? "on" : ""} disabled={m !== "legacy" && settings?.profile !== "experimental"} onClick={() => setVae(m)}>VAE {m}</button>
                  ))}
                </div>
              )}
              {mode === "cpuvae" && <p className="text-[11px] text-muted leading-relaxed">{t("bm.cpuvae_note")}</p>}
              {mode === "server" && <p className="text-[11px] text-warn/90 leading-relaxed">{t("bm.server_note")}</p>}
              <label className="flex items-center gap-2"><span className="text-muted w-12">{t("bm.seed")}</span>
                <input className="input tabular-nums" type="number" value={seed} onChange={(e) => setSeed(Math.max(0, Math.floor(+e.target.value || 0)))} /></label>
              <button className="btn-primary w-full" disabled={!ok || !prompt.trim()} onClick={run}><Play size={14} />{t("bm.run")}</button>
              {snap?.current?.kind === "benchmark" && <button className="text-[12px] text-accent" onClick={() => go("queue")}>{t(`stage.${snap.current.live?.stage ?? "preparing"}`)} →</button>}
            </div>
          </div>
        </section>

        <section>
          <div className="label mb-3">{t("bm.baseline")}</div>
          <div className="card overflow-hidden">
            <table className="w-full text-[12.5px]">
              <thead><tr className="text-left text-faint border-b border-line"><th className="px-4 py-2 font-medium">{t("bm.col_res")}</th><th className="font-medium">VAE</th><th className="font-medium">{t("bm.col_runs")}</th><th className="font-medium text-right px-4">{t("bm.col_total")} (median / min / max)</th></tr></thead>
              <tbody>
                {baseline.map((b) => (
                  <tr key={`${b.width}x${b.height}${b.vae_mode}`} className="border-b border-line/50 last:border-0">
                    <td className="px-4 py-2 tabular-nums">{b.width}×{b.height}</td><td className="capitalize">{b.vae_mode}</td><td className="tabular-nums">{b.runs}</td>
                    <td className="px-4 text-right tabular-nums">{fmtSecs(b.median_s, lang)} <span className="text-faint">/ {fmtSecs(b.min_s, lang)} / {fmtSecs(b.max_s, lang)}</span></td>
                  </tr>
                ))}
                {!baseline.length && <tr><td colSpan={4} className="text-center text-faint py-6">N/A</td></tr>}
              </tbody>
            </table>
          </div>
        </section>

        <section>
          <div className="label mb-1">{t("bm.compare")}</div>
          <div className="flex items-center gap-3 mb-3">
            <p className="text-[12px] text-faint flex-1">{t("bm.compare_note")} {t("bm.pick_two")}</p>
            <button className="btn h-8 shrink-0" disabled={pick.length !== 2} onClick={openCompare}><GitCompare size={14} />{t("bm.compare_btn")}</button>
          </div>
          {items.length === 0 ? (
            <div className="card py-10 text-center text-faint flex flex-col items-center gap-2"><Timer size={18} />{t("bm.empty")}</div>
          ) : Object.entries(groups).map(([res, list]) => (
            <div key={res} className="card overflow-hidden mb-3">
              <div className="px-4 py-2.5 border-b border-line font-medium tabular-nums">{res.replace("x", "×")}</div>
              <table className="w-full text-[12.5px]">
                <thead><tr className="text-left text-faint border-b border-line/70">
                  <th className="w-8" />
                  {["bm.col_date", "bm.col_cfg", "bm.col_engine", "bm.col_total", "bm.col_sampling", "bm.col_vae", "bm.col_vram", "bm.col_status"].map((k) => <th key={k} className="px-4 py-2 font-medium">{t(k)}</th>)}
                  <th />
                </tr></thead>
                <tbody>
                  {list.map((b) => (
                    <tr key={b.id} className="border-b border-line/50 last:border-0">
                      <td className="pl-4"><input type="checkbox" disabled={!b.image_id} checked={pick.includes(b.id)} onChange={() => togglePick(b.id)} className="accent-[rgb(var(--accent))]" /></td>
                      <td className="px-4 py-2 whitespace-nowrap">{fmtDate(b.created_at, lang)}</td>
                      <td className="px-4"><span className="text-fg">{b.config?.engine_id ?? "default"}</span>{b.config?.mode === "server" && <span className="text-warn"> · server #{b.config.server_request_index ?? "?"}</span>}{b.config?.mode === "cpuvae" && <span className="text-ok"> · CPU VAE ref</span>} · <span className="capitalize">{b.config?.vae_mode}</span> · overlap {b.config?.overlap ? "on" : "off"} · {b.config?.profile}{b.config?.no_throttle !== undefined && ` · no-throttle ${b.config.no_throttle ? "on" : "off"}`}</td>
                      <td className="px-4 text-faint truncate max-w-[220px]" title={b.engine?.package ?? ""}>{b.engine?.package?.replace(".zip", "") ?? "N/A"}</td>
                      <td className="px-4 tabular-nums">{fmtSecs(b.seconds, lang)}</td>
                      <td className="px-4 tabular-nums">{fmtSecs(b.stages?.sampling_s as number, lang)}</td>
                      <td className="px-4 tabular-nums">{fmtSecs(b.stages?.vae_decode_s as number, lang)}</td>
                      <td className="px-4 tabular-nums">{fmtMiB(b.stages?.vram_peak_mib as number)}</td>
                      <td className="px-4"><span className={cls("badge", b.status === "ok" ? "bg-ok/10 text-ok" : "bg-bad/10 text-bad")}>{b.status === "ok" ? t("q.done") : t("q.failed")}</span></td>
                      <td className="pr-2"><button className="icon-btn h-7 w-7" onClick={async () => { await api.del(`/api/benchmarks/${b.id}`); load(); }}><Trash2 size={13} /></button></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ))}
        </section>
      </div>
      <Modal open={!!cmp} onClose={() => setCmp(null)} title={t("bm.compare_title")} width={980}>
        {cmp && (
          <div className="space-y-4">
            <div className="grid grid-cols-3 gap-3">
              {[cmp.a, cmp.b].map((x) => (
                <div key={x.id}>
                  {x.image_id && <img src={thumbUrl(x.image_id)} className="w-full rounded-lg" alt="" />}
                  <div className="text-[11.5px] text-muted mt-1.5">{x.config?.engine_id ?? "default"} · {fmtSecs(x.seconds, lang)}</div>
                </div>
              ))}
              <div>
                {cmp.a.image_id && cmp.b.image_id && <img src={`/api/compare/diff?a=${cmp.a.image_id}&b=${cmp.b.image_id}&gain=8`} className="w-full rounded-lg bg-black" alt="" />}
                <div className="text-[11.5px] text-muted mt-1.5">{t("bm.diff")}</div>
              </div>
            </div>
            {cmp.err && <div className="text-bad text-[12.5px]">{cmp.err}</div>}
            {cmp.m && (
              <div className="grid grid-cols-3 gap-3 text-[12.5px]">
                <div className="card p-3"><div className="text-faint text-[11px]">PSNR</div><div className="text-[18px] font-semibold tabular-nums">{cmp.m.identical ? t("bm.identical") : `${cmp.m.psnr_db} dB`}</div></div>
                <div className="card p-3"><div className="text-faint text-[11px]">{t("bm.mean_abs")}</div><div className="text-[18px] font-semibold tabular-nums">{cmp.m.mean_abs} <span className="text-[12px] text-faint">/ max {cmp.m.max_abs}</span></div></div>
                <div className="card p-3"><div className="text-faint text-[11px]">{t("bm.changed")}</div><div className="text-[18px] font-semibold tabular-nums">{cmp.m.pixels_changed_pct}% <span className="text-[12px] text-faint">(&gt;8: {cmp.m.pixels_over_8_pct}%)</span></div></div>
              </div>
            )}
            <p className="text-[11.5px] text-faint leading-relaxed">{t("bm.cmp_note")}</p>
          </div>
        )}
      </Modal>
    </div>
  );
}

import { useEffect, useState, type ReactNode } from "react";
import { ChevronDown, FolderOpen, ShieldCheck, ExternalLink, RotateCw } from "lucide-react";
import { api, type Settings as S } from "../api";
import { useApp } from "../store";
import { RATIOS } from "../util";
import { PageHeader, Toggle } from "../components/ui";

function Row({ label, hint, children }: { label: string; hint?: string; children: ReactNode }) {
  return (
    <div className="flex items-center justify-between gap-6 py-3 border-b border-line/60 last:border-0">
      <div className="min-w-0"><div>{label}</div>{hint && <div className="text-[11.5px] text-faint mt-0.5">{hint}</div>}</div>
      <div className="shrink-0 flex items-center gap-2">{children}</div>
    </div>
  );
}

function Sel({ value, onChange, options }: { value: string; onChange: (v: string) => void; options: [string, string][] }) {
  return (
    <div className="relative">
      <select className="input h-8 pr-8 appearance-none w-[200px]" value={value} onChange={(e) => onChange(e.target.value)}>
        {options.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
      </select>
      <ChevronDown size={14} className="absolute right-2.5 top-1/2 -translate-y-1/2 text-faint pointer-events-none" />
    </div>
  );
}

export default function Settings() {
  const { t, settings, saveSettings, toast, errText } = useApp();
  const [form, setForm] = useState<S | null>(settings);
  const [restarting, setRestarting] = useState(false);
  const restart = async () => {
    setRestarting(true);
    try {
      const old = (await api.get<{ pid: number }>("/api/health")).pid;
      await api.post("/api/restart");
      for (let i = 0; i < 90; i++) {
        await new Promise((r) => setTimeout(r, 1000));
        try {
          const h = await api.get<{ pid: number }>("/api/health");
          if (h.pid !== old) { location.reload(); return; }
        } catch { /* still restarting */ }
      }
      toast(t("err.offline"), "err");
    } catch (e) { toast(errText(e), "err"); }
    setRestarting(false);
  };
  useEffect(() => setForm(settings), [settings]);
  if (!form) return null;

  const save = async (p: Partial<S>) => {
    setForm({ ...form, ...p });
    try { await saveSettings(p); toast(t("set.saved")); }
    catch (e) {
      const d = (e as { detail?: { errors?: string[] } }).detail;
      toast(d?.errors?.join(", ") || errText(e), "err");
      setForm(settings);
    }
  };
  const num = (k: keyof S, v: string) => setForm({ ...form, [k]: v === "" ? "" : Number(v) } as S);
  const dirField = (k: "output_dir" | "models_dir" | "bin_dir" | "export_dir", which: string) => (
    <div className="flex gap-2 w-[520px]">
      <input className="input h-8 text-[12.5px]" value={form[k]} onChange={(e) => setForm({ ...form, [k]: e.target.value })}
        onBlur={() => form[k] !== settings?.[k] && save({ [k]: form[k] })} />
      <button className="btn h-8 shrink-0" onClick={async () => { const r = await api.post<{ folder: string | null }>("/api/pick_folder"); if (r.folder) save({ [k]: r.folder }); }}>{t("set.browse")}</button>
      <button className="icon-btn h-8 w-8 shrink-0" title={t("set.open")} onClick={() => api.post("/api/open_dir", { which }).catch((e) => toast(errText(e), "err"))}><FolderOpen size={14} /></button>
    </div>
  );
  const sizes = [[720, 1280], [768, 1344], [1024, 1024], [1280, 720], [1344, 768], [1152, 2048], [2048, 2048]];

  return (
    <div className="flex flex-col h-full min-h-0">
      <PageHeader title={t("set.title")} />
      <div className="flex-1 overflow-auto p-6">
        <div className="max-w-[860px] mx-auto space-y-6">
          <div className="rounded-lg border border-ok/25 bg-ok/[0.06] px-4 py-2.5 text-[12.5px] flex items-center gap-2"><ShieldCheck size={15} className="text-ok" />{t("set.localhost")}</div>

          <section className="card px-5 py-2">
            <div className="label pt-3 pb-1">{t("set.general")}</div>
            <Row label={t("set.language")}><Sel value={form.language} onChange={(v) => save({ language: v as S["language"] })} options={[["tr", "Türkçe"], ["en", "English"]]} /></Row>
            <Row label={t("set.theme")}><Sel value={form.theme} onChange={(v) => save({ theme: v as S["theme"] })} options={[["dark", t("set.dark")], ["light", t("set.light")]]} /></Row>
          </section>

          <section className="card px-5 py-2">
            <div className="label pt-3 pb-1">{t("set.generation")}</div>
            <Row label={t("gen.aspect")}><Sel value={form.default_aspect} onChange={(v) => save({ default_aspect: v })} options={RATIOS.map(([r]) => [r, r])} /></Row>
            <Row label={t("set.def_res")}>
              <Sel value={`${form.default_width}x${form.default_height}`} onChange={(v) => { const [w, h] = v.split("x").map(Number); save({ default_width: w, default_height: h }); }}
                options={(sizes.some(([w, h]) => w === form.default_width && h === form.default_height) ? sizes : [[form.default_width, form.default_height], ...sizes]).map(([w, h]) => [`${w}x${h}`, `${w} × ${h}`])} />
            </Row>
            <Row label={t("set.def_seed")}><Sel value={form.default_seed_mode} onChange={(v) => save({ default_seed_mode: v as S["default_seed_mode"] })} options={[["random", t("gen.seed_random")], ["fixed", t("gen.seed_fixed")]]} /></Row>
            <Row label={t("set.def_vae")} hint={form.profile !== "experimental" ? t("gen.vae_locked") : undefined}>
              <Sel value={form.default_vae_mode} onChange={(v) => save({ default_vae_mode: v })}
                options={form.profile === "experimental" ? [["legacy", "Legacy"], ["auto", "Auto"], ["tiled", "Tiled"]] : [["legacy", "Legacy"]]} />
            </Row>
            <Row label={t("set.profile")}><Sel value={form.profile} onChange={(v) => save({ profile: v, ...(v === "stable" ? { default_vae_mode: "legacy" } : {}) })} options={[["stable", "Stable"], ["quality", "Quality"], ["performance", "Performance"], ["experimental", "Experimental"]]} /></Row>
          </section>

          <section className="card px-5 py-2">
            <div className="label pt-3 pb-1">{t("set.paths")}</div>
            <Row label={t("set.output")}>{dirField("output_dir", "output")}</Row>
            <Row label={t("set.models")}>{dirField("models_dir", "models")}</Row>
            <Row label={t("set.engine")}>{dirField("bin_dir", "engine")}</Row>
            <Row label={t("set.export_dir")}>{dirField("export_dir", "export")}</Row>
          </section>

          <section className="card px-5 py-2">
            <div className="label pt-3 pb-1">{t("set.export")}</div>
            {([["thumbnail_size", "set.thumb", 128, 1024], ["jpeg_quality", "set.jpeg", 10, 100], ["webp_quality", "set.webp", 10, 100]] as const).map(([k, l, lo, hi]) => (
              <Row key={k} label={t(l)}>
                <input className="input h-8 w-[100px] tabular-nums" type="number" min={lo} max={hi} value={form[k] as number}
                  onChange={(e) => num(k, e.target.value)} onBlur={() => form[k] !== settings?.[k] && save({ [k]: form[k] })} />
              </Row>
            ))}
          </section>

          <section className="card px-5 py-2">
            <div className="label pt-3 pb-1">{t("set.system")}</div>
            <Row label={t("set.interval")}>
              <input className="input h-8 w-[100px] tabular-nums" type="number" min={1} max={30} value={form.monitor_interval_s}
                onChange={(e) => num("monitor_interval_s", e.target.value)} onBlur={() => form.monitor_interval_s !== settings?.monitor_interval_s && save({ monitor_interval_s: form.monitor_interval_s })} />
            </Row>
            <Row label={t("set.port")} hint={t("set.port_note")}>
              <input className="input h-8 w-[100px] tabular-nums" type="number" min={1024} max={65535} value={form.port}
                onChange={(e) => num("port", e.target.value)} onBlur={() => form.port !== settings?.port && save({ port: form.port })} />
            </Row>
            <Row label={t("set.nothrottle")} hint={t("set.nothrottle_note")}><Toggle on={form.engine_no_throttle} onChange={(v) => save({ engine_no_throttle: v })} /></Row>
            <Row label={t("set.browser")}><Toggle on={form.open_browser} onChange={(v) => save({ open_browser: v })} /></Row>
            <Row label={t("set.app_window")} hint={t("set.app_window_d")}><Toggle on={form.app_window} onChange={(v) => save({ app_window: v })} /></Row>
            <Row label={t("set.restart")} hint={t("set.restart_note")}>
              <button className="btn h-8" disabled={restarting} onClick={restart}><RotateCw size={14} className={restarting ? "animate-spin" : ""} />{restarting ? t("set.restarting") : t("set.restart")}</button>
            </Row>
            <Row label="studio.log"><button className="btn h-8" onClick={() => api.post("/api/open_dir", { which: "logs" })}><ExternalLink size={14} />{t("set.open")}</button></Row>
          </section>
        </div>
      </div>
    </div>
  );
}

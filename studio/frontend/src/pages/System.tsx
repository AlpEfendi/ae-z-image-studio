import { useEffect, useState, type ReactNode } from "react";
import { Cpu, Gauge, HardDrive, MemoryStick, Thermometer, Zap, MonitorCog } from "lucide-react";
import { api, type ImageItem, type Sample } from "../api";
import { useApp } from "../store";
import { fmtMiB, fmtSecs } from "../util";
import { Meter, PageHeader, Sparkline } from "../components/ui";
import { StageBreakdown } from "../components/InfoPanel";

type Stats = {
  images: number; avg_seconds: number | null; avg_sampling_s: number | null; avg_vae_s: number | null; avg_text_s: number | null;
  jobs: Record<string, number>; by_size: { width: number; height: number; vae_mode: string; runs: number; median_s: number; min_s: number; max_s: number }[];
  last: ImageItem | null;
};

function Card({ icon, title, value, sub, children }: { icon: ReactNode; title: string; value: ReactNode; sub?: ReactNode; children?: ReactNode }) {
  return (
    <div className="card p-4 flex flex-col animate-fadein">
      <div className="flex items-center gap-2 text-muted text-[12px]">{icon}{title}</div>
      <div className="text-[22px] font-semibold tracking-tight tabular-nums mt-2 leading-none">{value}</div>
      {sub && <div className="text-[11.5px] text-faint mt-1.5 tabular-nums">{sub}</div>}
      {children && <div className="mt-3">{children}</div>}
    </div>
  );
}

export default function System() {
  const { t, lang } = useApp();
  const [latest, setLatest] = useState<Sample | null>(null);
  const [hist, setHist] = useState<Sample[]>([]);
  const [interval, setIv] = useState(2);
  const [stats, setStats] = useState<Stats | null>(null);

  useEffect(() => {
    let stop = false;
    const tick = () => api.get<{ latest: Sample; history: Sample[]; interval_s: number }>("/api/metrics").then((r) => {
      if (stop) return; setLatest(r.latest); setHist(r.history); setIv(r.interval_s);
    }).catch(() => {});
    tick();
    const iv = setInterval(tick, 2000);
    api.get<Stats>("/api/stats").then(setStats);
    return () => { stop = true; clearInterval(iv); };
  }, []);

  const g = latest?.gpu, s = latest?.sys;
  const series = (f: (x: Sample) => number | null | undefined) => hist.map((x) => f(x) ?? null);
  const v = (x: number | null | undefined, u = "") => (x == null ? "N/A" : `${Math.round(x)}${u}`);
  const maxMed = Math.max(1, ...(stats?.by_size.map((b) => b.median_s) ?? [1]));

  return (
    <div className="flex flex-col h-full min-h-0">
      <PageHeader title={t("sys.title")} sub={t("sys.interval", { s: interval })} />
      <div className="flex-1 overflow-auto p-6 space-y-6">
        <div className="card p-4 flex items-center gap-4">
          <div className="h-10 w-10 rounded-xl bg-raised border border-line flex items-center justify-center text-muted"><MonitorCog size={18} /></div>
          <div className="min-w-0">
            <div className="font-medium">{g?.name ?? "N/A"}</div>
            <div className="text-[12px] text-faint">{t("sys.driver")} {g?.driver ?? "N/A"} · {s ? `${s.cpu_count} CPU threads` : ""}</div>
          </div>
          <div className="ml-auto text-[11.5px] text-faint max-w-[340px] text-right">{t("sys.na_note")}</div>
        </div>

        <div className="grid gap-3 grid-cols-[repeat(auto-fill,minmax(230px,1fr))]">
          <Card icon={<Gauge size={14} />} title={t("sys.util")} value={v(g?.util_pct, "%")}>
            <Sparkline data={series((x) => x.gpu?.util_pct)} max={100} />
          </Card>
          <Card icon={<MemoryStick size={14} />} title={t("sys.vram")} value={fmtMiB(g?.vram_used_mib)}
            sub={`${fmtMiB(g?.vram_free_mib)} ${t("sys.free")} · ${fmtMiB(g?.vram_total_mib)} ${t("sys.total")}`}>
            <Sparkline data={series((x) => x.gpu?.vram_used_mib)} max={g?.vram_total_mib ?? undefined} />
          </Card>
          <Card icon={<Thermometer size={14} />} title={t("sys.temp")} value={v(g?.temp_c, " °C")}>
            <Sparkline data={series((x) => x.gpu?.temp_c)} max={100} />
          </Card>
          <Card icon={<Zap size={14} />} title={t("sys.power")} value={g?.power_w != null ? `${g.power_w.toFixed(0)} W` : "N/A"}
            sub={g?.power_limit_w != null ? `limit ${g.power_limit_w.toFixed(0)} W` : undefined}>
            <Sparkline data={series((x) => x.gpu?.power_w)} max={g?.power_limit_w ?? undefined} />
          </Card>
          <Card icon={<Cpu size={14} />} title={t("sys.cpu")} value={v(s?.cpu_pct, "%")}>
            <Sparkline data={series((x) => x.sys?.cpu_pct)} max={100} />
          </Card>
          <Card icon={<MemoryStick size={14} />} title={t("sys.ram")} value={fmtMiB(s?.ram_used_mib)}
            sub={`${fmtMiB(s?.ram_free_mib)} ${t("sys.free")} · ${fmtMiB(s?.ram_total_mib)} ${t("sys.total")}`}>
            <Sparkline data={series((x) => x.sys?.ram_used_mib)} max={s?.ram_total_mib} />
          </Card>
          <Card icon={<HardDrive size={14} />} title={t("sys.disk")} value={s?.disk_free_gb != null ? `${s.disk_free_gb} GB` : "N/A"}
            sub={s?.disk_total_gb != null ? `${s.disk_total_gb} GB ${t("sys.total")}` : undefined}>
            <Meter value={s?.disk_total_gb != null && s.disk_free_gb != null ? s.disk_total_gb - s.disk_free_gb : null} max={s?.disk_total_gb} />
          </Card>
        </div>

        <div className="grid gap-3 lg:grid-cols-[1fr_1.2fr]">
          <div className="card p-5">
            <div className="label mb-4">{t("sys.gen_stats")}</div>
            <div className="grid grid-cols-2 gap-4">
              {[
                [t("sys.success"), stats?.images ?? "N/A"],
                [t("sys.avg_total"), fmtSecs(stats?.avg_seconds, lang)],
                [t("sys.avg_sampling"), fmtSecs(stats?.avg_sampling_s, lang)],
                [t("sys.avg_vae"), fmtSecs(stats?.avg_vae_s, lang)],
                [t("sys.avg_text"), fmtSecs(stats?.avg_text_s, lang)],
                [t("q.failed"), stats?.jobs?.failed ?? 0],
              ].map(([k, val]) => (
                <div key={k as string}><div className="text-[11.5px] text-faint">{k}</div><div className="text-[18px] font-semibold tabular-nums mt-0.5">{val}</div></div>
              ))}
            </div>
            {stats?.last && (
              <div className="mt-5 pt-4 border-t border-line">
                <div className="text-[11.5px] text-faint mb-2.5">{t("sys.last")} · {stats.last.width}×{stats.last.height}</div>
                <StageBreakdown a={stats.last.analytics} lang={lang} />
              </div>
            )}
          </div>
          <div className="card p-5">
            <div className="label mb-4">{t("sys.by_size")}</div>
            <div className="space-y-3">
              {stats?.by_size.length ? stats.by_size.map((b) => (
                <div key={`${b.width}x${b.height}-${b.vae_mode}`}>
                  <div className="flex justify-between text-[12.5px] mb-1.5">
                    <span className="tabular-nums">{b.width}×{b.height} <span className="text-faint">· <span className="capitalize">{b.vae_mode}</span> · {t("sys.runs", { n: b.runs })}</span></span>
                    <span className="tabular-nums">{fmtSecs(b.median_s, lang)}</span>
                  </div>
                  <Meter value={b.median_s} max={maxMed} />
                </div>
              )) : <div className="text-faint">N/A</div>}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}

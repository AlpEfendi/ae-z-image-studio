import { useEffect, useRef, useState } from "react";
import { Check, Square, Terminal } from "lucide-react";
import { api, type Job } from "../api";
import { useApp } from "../store";
import { cls, fmtSecs } from "../util";
import { Indeterminate, Meter } from "./ui";

const ORDER = ["preparing", "loading", "text_encoding", "sampling", "vae_decoding", "saving"];

export function LogPanel({ open }: { open: boolean }) {
  const { t } = useApp();
  const [lines, setLines] = useState<string[]>([]);
  const ref = useRef<HTMLPreElement>(null);
  useEffect(() => {
    if (!open) return;
    let stop = false;
    const tick = () => api.get<{ lines: string[] }>("/api/live/log?n=250").then((r) => !stop && setLines(r.lines)).catch(() => {});
    tick();
    const iv = setInterval(tick, 1000);
    return () => { stop = true; clearInterval(iv); };
  }, [open]);
  useEffect(() => { if (ref.current) ref.current.scrollTop = ref.current.scrollHeight; }, [lines]);
  if (!open) return null;
  return (
    <pre ref={ref} className="mt-3 h-44 overflow-auto rounded-lg bg-black/60 border border-line p-3 text-[10.5px] leading-[1.55] font-mono text-[#b9c0cc] whitespace-pre-wrap break-all">
      {lines.length ? lines.join("\n") : t("live.no_log")}
    </pre>
  );
}

export function LiveProgress({ job, compact }: { job: Job; compact?: boolean }) {
  const { t, lang, toast, errText } = useApp();
  const [showLog, setShowLog] = useState(false);
  const l = job.live;
  const stage = l?.waiting_external ? "waiting_external" : l?.stage ?? "preparing";
  const idx = ORDER.indexOf(l?.stage ?? "preparing");
  const stop = () => api.post(`/api/jobs/${job.id}/cancel`).catch((e) => toast(errText(e), "err"));

  return (
    <div className={cls("card shadow-xl animate-fadein", compact ? "p-3" : "p-4")}>
      <div className="flex items-center gap-3">
        <span className="h-2 w-2 rounded-full bg-accent animate-pulseDot shrink-0" />
        <div className="min-w-0 flex-1">
          <div className="flex items-baseline gap-2">
            <span className="font-medium">{t(`stage.${stage}`)}</span>
            {l?.stage === "sampling" && l.step > 0 && <span className="text-muted tabular-nums text-[12.5px]">{t("live.step", { k: l.step, n: l.steps })}</span>}
            {l?.stage === "vae_decoding" && l.vae_tile && <span className="text-muted tabular-nums text-[12.5px]">{t("live.tile", { k: l.vae_tile[0], n: l.vae_tile[1] })}</span>}
          </div>
          <div className="text-[11.5px] text-faint tabular-nums mt-0.5 flex gap-3 flex-wrap">
            <span>{t("live.elapsed")} {fmtSecs(l?.elapsed_s ?? 0, lang)}</span>
            {l?.remaining_s != null && <span>{t("live.remaining")} {fmtSecs(l.remaining_s, lang)}</span>}
            {l?.remaining_s == null && l?.estimate?.seconds != null && <span>{t("gen.est", { t: fmtSecs(l.estimate.seconds, lang) })}</span>}
            {l?.step_rate_s != null && l?.stage === "sampling" && <span>{t("live.rate", { r: l.step_rate_s.toFixed(2) })}</span>}
            <span>{job.params.width}×{job.params.height} · seed {job.params.seed}</span>
          </div>
        </div>
        <button className="icon-btn" title={showLog ? t("live.hide_log") : t("live.log")} onClick={() => setShowLog((v) => !v)}><Terminal size={15} /></button>
        <button className="btn h-8 px-3 text-[12px]" onClick={stop} disabled={l?.cancelling}>
          <Square size={12} fill="currentColor" />{l?.cancelling ? t("gen.cancelling") : t("gen.stop")}
        </button>
      </div>
      <div className="mt-3">
        {l?.stage === "sampling" && l.step > 0
          ? <Meter value={l.step} max={l.steps} />
          : l?.stage === "vae_decoding" && l.vae_tile ? <Meter value={l.vae_tile[0]} max={l.vae_tile[1]} tone="warn" />
          : <Indeterminate />}
      </div>
      {!compact && (
        <div className="flex items-center gap-1 mt-3">
          {ORDER.map((s, i) => (
            <div key={s} className="flex items-center gap-1 flex-1 min-w-0">
              <span className={cls("h-4 w-4 rounded-full flex items-center justify-center shrink-0 border text-[9px]",
                i < idx ? "bg-accent/20 border-accent/50 text-accent" : i === idx ? "border-accent text-accent" : "border-line text-faint")}>
                {i < idx ? <Check size={9} strokeWidth={3} /> : i + 1}
              </span>
              <span className={cls("text-[10.5px] truncate", i === idx ? "text-fg" : "text-faint")}>{t(`stage.${s}`)}</span>
            </div>
          ))}
        </div>
      )}
      <LogPanel open={showLog} />
    </div>
  );
}

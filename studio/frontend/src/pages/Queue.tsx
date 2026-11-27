import { useCallback, useEffect, useState } from "react";
import {
  ArrowDown, ArrowUp, ChevronsUp, CircleSlash, ListX, Pause, Play, RotateCw, Square, Trash2, ListOrdered, Timer,
} from "lucide-react";
import { api, thumbUrl, type Job } from "../api";
import { useApp } from "../store";
import { cls, fmtDate, fmtMiB, fmtSecs } from "../util";
import { LiveProgress } from "../components/LiveProgress";
import { Confirm, Empty, PageHeader } from "../components/ui";

const STATUS_STYLE: Record<string, string> = {
  pending: "bg-line/60 text-muted", running: "bg-accent/15 text-accent", done: "bg-ok/10 text-ok",
  failed: "bg-bad/10 text-bad", cancelled: "bg-faint/15 text-faint",
};

export default function Queue() {
  const { t, lang, snap, toast, errText, go, setFocusImage } = useApp();
  const [jobs, setJobs] = useState<Job[]>([]);
  const [paused, setPaused] = useState(false);
  const [confirmAll, setConfirmAll] = useState(false);

  const load = useCallback(() => api.get<{ jobs: Job[]; paused: boolean }>("/api/jobs").then((r) => { setJobs(r.jobs); setPaused(r.paused); }), []);
  useEffect(() => { load(); }, [load, snap?.version]);

  const act = async (fn: () => Promise<unknown>) => { try { await fn(); load(); } catch (e) { toast(errText(e), "err"); } };
  const running = jobs.find((j) => j.status === "running");
  const live = snap?.current && running && snap.current.id === running.id ? snap.current : running;
  const pend = jobs.filter((j) => j.status === "pending");
  const fin = jobs.filter((j) => ["done", "failed", "cancelled"].includes(j.status));

  const row = (j: Job, i?: number) => (
    <div key={j.id} className="flex items-center gap-3 px-4 py-2.5 border-b border-line/60 last:border-0 hover:bg-raised/40 animate-fadein">
      <div className="w-12 h-12 rounded-md overflow-hidden bg-raised shrink-0 flex items-center justify-center text-faint">
        {j.image_id ? <img src={thumbUrl(j.image_id)} className="w-full h-full object-cover" loading="lazy" alt="" />
          : j.kind === "benchmark" ? <Timer size={16} /> : <span className="text-[11px] tabular-nums">#{j.id}</span>}
      </div>
      <div className="min-w-0 flex-1">
        <div className="text-[12.5px] truncate">{j.params.prompt}</div>
        <div className="text-[11.5px] text-faint tabular-nums mt-0.5 flex gap-2.5 flex-wrap">
          <span>{j.params.width}×{j.params.height}</span><span>seed {j.params.seed}</span><span className="capitalize">{j.params.vae_mode}</span>
          {j.kind === "benchmark" && <span className="text-accent">{t("q.benchmark")}</span>}
          {j.seconds != null && <span>{fmtSecs(j.seconds, lang)}</span>}
          {j.finished_at && <span>{fmtDate(j.finished_at, lang)}</span>}
        </div>
        {j.error && j.status === "failed" && (
          <div className="text-[11.5px] text-bad mt-1">{t(`err.${j.error.code}`)}{j.error.exit_code != null && <span className="text-faint"> · exit {j.error.exit_code}</span>}</div>
        )}
        {j.error && j.status === "cancelled" && j.error.engine_exited !== undefined && (
          <div className="text-[11px] text-faint mt-1">{t("q.cancel_info", { e: j.error.engine_exited ? t("c.yes") : t("c.no"), v: fmtMiB(j.error.vram_used_after_mib) })}</div>
        )}
      </div>
      <span className={cls("badge shrink-0", STATUS_STYLE[j.status])}>{t(`q.${j.status}`)}</span>
      <div className="flex gap-0.5 shrink-0 w-[132px] justify-end">
        {j.status === "pending" && i !== undefined && <>
          <button className="icon-btn" title={t("q.top")} disabled={i === 0} onClick={() => act(() => api.post(`/api/jobs/${j.id}/move`, { direction: "top" }))}><ChevronsUp size={15} /></button>
          <button className="icon-btn" title={t("q.up")} disabled={i === 0} onClick={() => act(() => api.post(`/api/jobs/${j.id}/move`, { direction: "up" }))}><ArrowUp size={15} /></button>
          <button className="icon-btn" title={t("q.down")} disabled={i === pend.length - 1} onClick={() => act(() => api.post(`/api/jobs/${j.id}/move`, { direction: "down" }))}><ArrowDown size={15} /></button>
          <button className="icon-btn" title={t("q.remove")} onClick={() => act(() => api.del(`/api/jobs/${j.id}`))}><Trash2 size={15} /></button>
        </>}
        {(j.status === "failed" || j.status === "cancelled") && (
          <button className="icon-btn" title={t("q.retry")} onClick={() => act(() => api.post(`/api/jobs/${j.id}/retry`))}><RotateCw size={15} /></button>
        )}
        {["done", "failed", "cancelled"].includes(j.status) && (
          <button className="icon-btn" title={t("q.remove")} onClick={() => act(() => api.del(`/api/jobs/${j.id}`))}><Trash2 size={15} /></button>
        )}
        {j.status === "done" && j.image_id && (
          <button className="icon-btn" title={t("nav.gallery")} onClick={async () => { setFocusImage(null); go("gallery"); }}><ListOrdered size={15} /></button>
        )}
      </div>
    </div>
  );

  return (
    <div className="flex flex-col h-full min-h-0">
      <PageHeader title={t("q.title")} sub={t("q.sequential")}>
        <button className="btn h-8" onClick={() => act(() => api.post("/api/queue/pause", { paused: !paused }))}>
          {paused ? <><Play size={14} />{t("q.resume")}</> : <><Pause size={14} />{t("q.pause")}</>}
        </button>
        <button className="btn h-8" disabled={!fin.length} onClick={() => act(() => api.post("/api/queue/clear"))}><ListX size={14} />{t("q.clear")}</button>
        <button className="btn-danger h-8" disabled={!running && !pend.length} onClick={() => setConfirmAll(true)}><CircleSlash size={14} />{t("q.stop_all")}</button>
      </PageHeader>
      <div className="flex-1 overflow-auto p-6 space-y-6 max-w-[1100px] w-full mx-auto">
        {paused && <div className="rounded-lg border border-warn/30 bg-warn/[0.07] px-4 py-2.5 text-[12.5px] text-warn flex items-center gap-2"><Pause size={14} />{t("q.paused")}</div>}
        {live && (
          <section>
            <div className="label mb-2">{t("q.running")}</div>
            <LiveProgress job={live} />
          </section>
        )}
        <section>
          <div className="label mb-2">{t("q.pending")} · {pend.length}</div>
          <div className="card overflow-hidden">
            {pend.length ? pend.map((j, i) => row(j, i)) : <div className="text-faint text-center py-8">{t("q.empty")}</div>}
          </div>
        </section>
        {fin.length > 0 && (
          <section>
            <div className="label mb-2">{t("q.done")} / {t("q.failed")} / {t("q.cancelled")}</div>
            <div className="card overflow-hidden">{fin.map((j) => row(j))}</div>
          </section>
        )}
        {!live && !pend.length && !fin.length && <Empty icon={<Square size={18} />} title={t("q.empty")} body={t("q.sequential")} />}
      </div>
      <Confirm open={confirmAll} danger title={t("q.stop_all")} body={t("q.stop_all_confirm")} confirmText={t("q.stop_all")}
        onCancel={() => setConfirmAll(false)} onConfirm={() => { setConfirmAll(false); act(() => api.post("/api/queue/cancel_all")); }} />
    </div>
  );
}

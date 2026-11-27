import { useState } from "react";
import {
  AlertTriangle, ClipboardCopy, Copy, Download, FileText, FolderOpen, RotateCcw, SlidersHorizontal, Star, Pencil, Check,
} from "lucide-react";
import { api, imgUrl, type ImageItem } from "../api";
import { useApp } from "../store";
import { cls, copyImage, copyText, fmtBytes, fmtDate, fmtMiB, fmtSecs } from "../util";
import { ExportDialog } from "./ExportDialog";
import { Modal } from "./ui";

export function StageBreakdown({ a, lang }: { a: ImageItem["analytics"]; lang: "tr" | "en" }) {
  const { t } = useApp();
  const total = a.total_s ?? 0;
  const parts = [
    { k: "info.text", v: a.text_encode_s, c: "bg-ok" },
    { k: "info.sampling", v: a.sampling_s, c: "bg-accent" },
    { k: "info.vae_decode", v: a.vae_decode_s, c: "bg-warn" },
  ];
  const known = parts.reduce((s, p) => s + (p.v ?? 0), 0);
  const other = total > known ? total - known : 0;
  const all = [...parts, { k: "info.other", v: other || null, c: "bg-faint/60" }];
  if (!total) return <div className="text-faint text-[12px]">N/A</div>;
  return (
    <div>
      <div className="flex h-2.5 rounded-full overflow-hidden bg-line gap-px">
        {all.map((p) => p.v ? <div key={p.k} className={cls(p.c, "transition-all")} style={{ width: `${(p.v / total) * 100}%` }} title={`${t(p.k)}: ${fmtSecs(p.v, lang)}`} /> : null)}
      </div>
      <div className="space-y-1 mt-2.5">
        {all.map((p) => (
          <div key={p.k} className="flex items-center gap-1.5 text-[11.5px] min-w-0">
            <span className={cls("h-2 w-2 rounded-sm shrink-0", p.c)} />
            <span className="text-muted truncate">{t(p.k)}</span>
            <span className="ml-auto tabular-nums">{p.v != null ? fmtSecs(p.v, lang) : "N/A"}</span>
          </div>
        ))}
      </div>
    </div>
  );
}

export function InfoPanel({ img, onChange, onReuse }: {
  img: ImageItem | null; onChange?: (i: ImageItem) => void; onReuse?: (mode: "prompt" | "all", i: ImageItem) => void;
}) {
  const { t, lang, toast, errText, setDraft, go } = useApp();
  const [exp, setExp] = useState(false);
  const [log, setLog] = useState<string | null>(null);
  const [editing, setEditing] = useState(false);
  const [title, setTitle] = useState("");

  if (!img) return <aside className="w-[320px] shrink-0 border-l border-line bg-panel flex items-center justify-center text-faint">{t("info.none")}</aside>;
  const a = img.analytics;
  const yn = (v: boolean | null | undefined) => (v == null ? "N/A" : v ? t("info.yes") : t("info.no"));

  const fav = async () => {
    try { onChange?.(await api.patch<ImageItem>(`/api/images/${img.id}`, { favorite: !img.favorite })); } catch (e) { toast(errText(e), "err"); }
  };
  const rename = async () => {
    try { onChange?.(await api.patch<ImageItem>(`/api/images/${img.id}`, { title })); setEditing(false); } catch (e) { toast(errText(e), "err"); }
  };
  const reuse = (mode: "prompt" | "all") => {
    if (onReuse) return onReuse(mode, img);
    setDraft(mode === "prompt" ? { prompt: img.prompt } : { prompt: img.prompt, width: img.width, height: img.height, seed: img.seed, seed_mode: "fixed", vae_mode: img.vae_mode });
    go("generate");
  };

  return (
    <aside className="w-[320px] shrink-0 border-l border-line bg-panel flex flex-col min-h-0">
      <div className="px-4 pt-4 pb-3 border-b border-line">
        {editing ? (
          <div className="flex gap-1.5">
            <input className="input h-8" value={title} autoFocus onChange={(e) => setTitle(e.target.value)} onKeyDown={(e) => e.key === "Enter" && rename()} />
            <button className="icon-btn" onClick={rename}><Check size={15} /></button>
          </div>
        ) : (
          <div className="flex items-center gap-1.5 group">
            <div className="font-medium truncate">{img.title}</div>
            <button className="icon-btn h-6 w-6 opacity-0 group-hover:opacity-100" title={t("gal.rename")} onClick={() => { setTitle(img.title); setEditing(true); }}><Pencil size={12} /></button>
          </div>
        )}
        <div className="flex items-center gap-1 mt-3">
          <button className={cls("icon-btn", img.favorite && "text-warn")} title={img.favorite ? t("info.unfav") : t("info.fav")} onClick={fav}>
            <Star size={16} fill={img.favorite ? "currentColor" : "none"} />
          </button>
          <button className="icon-btn" title={t("info.download")} onClick={() => setExp(true)}><Download size={16} /></button>
          <button className="icon-btn" title={t("info.copy_img")} onClick={async () => toast((await copyImage(imgUrl(img.id))) ? t("info.img_copied") : t("info.copy_fail"), "info")}><ClipboardCopy size={16} /></button>
          <button className="icon-btn" title={t("info.open_folder")} onClick={() => api.post(`/api/images/${img.id}/open_folder`).catch((e) => toast(errText(e), "err"))}><FolderOpen size={16} /></button>
          <button className="icon-btn" title={t("info.log")} onClick={async () => setLog((await api.get<{ text: string }>(`/api/images/${img.id}/log`)).text)}><FileText size={16} /></button>
        </div>
      </div>

      <div className="flex-1 overflow-auto px-4 py-4 space-y-5">
        <section>
          <div className="flex items-center justify-between mb-1.5">
            <span className="label">{t("info.prompt")}</span>
            <button className="icon-btn h-6 w-6" title={t("gen.copy")} onClick={async () => { await copyText(img.prompt); toast(t("info.copied"), "info"); }}><Copy size={12} /></button>
          </div>
          <p className="text-[12.5px] leading-relaxed text-fg/90 max-h-40 overflow-auto pr-1">{img.prompt || "—"}</p>
          <div className="grid grid-cols-2 gap-2 mt-3">
            <button className="btn h-8 text-[12px]" onClick={() => reuse("prompt")}><RotateCcw size={13} />{t("info.reuse_prompt")}</button>
            <button className="btn h-8 text-[12px]" onClick={() => reuse("all")}><SlidersHorizontal size={13} />{t("info.reuse_all")}</button>
          </div>
        </section>

        <section className="divide-y divide-line/60">
          <div className="kv"><span>{t("info.seed")}</span>
            <button className="tabular-nums hover:text-accent" title={t("gen.seed_copy")} onClick={async () => { await copyText(String(img.seed)); toast(t("info.copied"), "info"); }}>{img.seed}</button>
          </div>
          <div className="kv"><span>{t("info.resolution")}</span><span>{img.width}×{img.height} · {img.ratio}</span></div>
          <div className="kv"><span>{t("info.model")}</span><span>{img.model}</span></div>
          <div className="kv"><span>{t("info.sampler")}</span><span>Euler · Simple</span></div>
          <div className="kv"><span>{t("info.steps")} / {t("info.cfg")}</span><span>{img.steps ?? 8} / {(img.cfg ?? 1).toFixed(1)}</span></div>
          <div className="kv"><span>{t("info.vae")}</span><span className="capitalize">{img.vae_mode}</span></div>
          <div className="kv"><span>{t("info.date")}</span><span>{fmtDate(img.created_at, lang)}</span></div>
          <div className="kv"><span>{t("info.duration")}</span><span>{fmtSecs(img.seconds, lang)}</span></div>
          <div className="kv"><span>{t("info.size")}</span><span>{fmtBytes(img.file_size)}</span></div>
          <div className="kv"><span>{t("info.vram")}</span><span>{fmtMiB(a.vram_peak_mib)}</span></div>
        </section>

        <section>
          <div className="label mb-2.5">{t("info.breakdown")}</div>
          <StageBreakdown a={a} lang={lang} />
        </section>

        {(a.vae_quality_drop || a.vae_tiling_fallback) && (
          <section className="rounded-lg border border-warn/30 bg-warn/[0.07] p-3 flex gap-2.5">
            <AlertTriangle size={15} className="text-warn shrink-0 mt-0.5" />
            <p className="text-[12px] leading-relaxed text-fg/85">{t("info.quality_note")}</p>
          </section>
        )}

        <section className="divide-y divide-line/60">
          <div className="label mb-1">{t("info.analytics")}</div>
          <div className="kv"><span>{t("info.ram_min")}</span><span>{fmtMiB(a.ram_free_min_mib)}</span></div>
          <div className="kv"><span>{t("info.tile")}</span><span>{a.vae_tile ? `${a.vae_tile[0]}×${a.vae_tile[1]}` : "N/A"}</span></div>
          <div className="kv"><span>{t("info.tiling")}</span><span className={a.vae_tiling_fallback ? "text-warn" : ""}>{yn(a.vae_tiling_fallback)}</span></div>
          <div className="kv"><span>{t("info.qdrop")}</span><span className={a.vae_quality_drop ? "text-warn" : ""}>{yn(a.vae_quality_drop)}</span></div>
          <div className="kv"><span>{t("info.cuda")}</span><span>{a.cuda == null ? "N/A" : a.cuda ? t("info.on") : t("info.off")}</span></div>
          <div className="kv"><span>{t("info.cudnn")}</span><span>{a.cudnn_used == null ? "N/A" : a.cudnn_used ? t("info.on") : t("info.off")}</span></div>
          <div className="kv"><span>{t("info.overlap")}</span><span>{a.copy_overlap_used == null ? "N/A" : a.copy_overlap_used ? t("info.on") : t("info.off")}</span></div>
        </section>
      </div>
      <ExportDialog ids={[img.id]} open={exp} onClose={() => setExp(false)} size={[img.width, img.height]} />
      <Modal open={log !== null} onClose={() => setLog(null)} title={`log.txt — ${img.folder_name}`} width={860}>
        <pre className="text-[11px] leading-[1.5] font-mono whitespace-pre-wrap break-all text-muted max-h-[65vh] overflow-auto">{log?.replace(/\x1b\[K/g, "\n").replace(/\r/g, "\n")}</pre>
      </Modal>
    </aside>
  );
}

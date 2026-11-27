import { useEffect, useState } from "react";
import { Download, FolderOpen, FolderInput } from "lucide-react";
import { api } from "../api";
import { useApp } from "../store";
import { Modal, Toggle } from "./ui";

type Fmt = "png" | "jpeg" | "webp";

export function ExportDialog({ ids, open, onClose, size }: { ids: number[]; open: boolean; onClose: () => void; size?: [number, number] }) {
  const { t, settings, toast, errText } = useApp();
  const [fmt, setFmt] = useState<Fmt>("png");
  const [quality, setQuality] = useState(92);
  const [resize, setResize] = useState(false);
  const [w, setW] = useState<number | "">("");
  const [h, setH] = useState<number | "">("");
  const [keep, setKeep] = useState(true);
  const [meta, setMeta] = useState(true);
  const [folder, setFolder] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (!open || !settings) return;
    setFolder(settings.export_dir);
    setQuality(fmt === "webp" ? settings.webp_quality : settings.jpeg_quality);
    if (size) { setW(size[0]); setH(size[1]); }
  }, [open]); // eslint-disable-line
  useEffect(() => {
    if (settings) setQuality(fmt === "webp" ? settings.webp_quality : settings.jpeg_quality);
  }, [fmt]); // eslint-disable-line

  const onW = (v: number | "") => { setW(v); if (keep && size && v) setH(Math.round((v / size[0]) * size[1])); };
  const onH = (v: number | "") => { setH(v); if (keep && size && v) setW(Math.round((v / size[1]) * size[0])); };

  const q = () => {
    const p = new URLSearchParams({ fmt, quality: String(quality), metadata: String(meta), keep_aspect: String(keep) });
    if (resize && w) p.set("width", String(w));
    if (resize && h) p.set("height", String(h));
    return p.toString();
  };

  const download = () => {
    const a = document.createElement("a");
    a.href = `/api/images/${ids[0]}/download?${q()}`;
    a.download = "";
    document.body.appendChild(a);
    a.click();
    a.remove();
  };
  const toFolder = async () => {
    setBusy(true);
    try {
      const r = await api.post<{ written: string[]; failed: unknown[]; folder: string }>("/api/export", {
        ids, fmt, quality, metadata: meta, keep_aspect: keep, folder,
        width: resize && w ? w : null, height: resize && h ? h : null,
      });
      toast(t("ex.done", { n: r.written.length }));
      onClose();
    } catch (e) { toast(errText(e), "err"); } finally { setBusy(false); }
  };
  const pick = async () => {
    const r = await api.post<{ folder: string | null }>("/api/pick_folder");
    if (r.folder) setFolder(r.folder);
  };

  return (
    <Modal open={open} onClose={onClose} title={<span>{t("ex.title")} <span className="text-faint font-normal ml-1">{t("ex.n_images", { n: ids.length })}</span></span>} width={480}
      footer={<>
        {ids.length === 1 && <button className="btn" onClick={download}><Download size={15} />{t("ex.download")}</button>}
        <button className="btn-primary" disabled={busy || !folder} onClick={toFolder}><FolderInput size={15} />{t("ex.to_folder")}</button>
      </>}>
      <div className="space-y-5">
        <div>
          <div className="label mb-2">{t("ex.format")}</div>
          <div className="seg">
            {(["png", "jpeg", "webp"] as Fmt[]).map((f) => (
              <button key={f} className={fmt === f ? "on" : ""} onClick={() => setFmt(f)}>{f.toUpperCase()}</button>
            ))}
          </div>
        </div>
        {fmt !== "png" && (
          <div>
            <div className="flex justify-between mb-2"><span className="label">{t("ex.quality")}</span><span className="tabular-nums text-muted">{quality}</span></div>
            <input type="range" min={10} max={100} value={quality} onChange={(e) => setQuality(+e.target.value)} className="w-full accent-[rgb(var(--accent))]" />
          </div>
        )}
        <div className="space-y-3">
          <label className="flex items-center justify-between"><span>{resize ? t("ex.resize") : t("ex.original")}</span><Toggle on={resize} onChange={setResize} /></label>
          {resize && (
            <div className="grid grid-cols-2 gap-3 animate-fadein">
              <input className="input" type="number" min={16} max={8192} value={w} placeholder="W" onChange={(e) => onW(e.target.value ? +e.target.value : "")} />
              <input className="input" type="number" min={16} max={8192} value={h} placeholder="H" onChange={(e) => onH(e.target.value ? +e.target.value : "")} />
              <label className="col-span-2 flex items-center justify-between text-muted"><span>{t("ex.keep")}</span><Toggle on={keep} onChange={setKeep} /></label>
            </div>
          )}
          <label className="flex items-center justify-between"><span>{t("ex.meta")}</span><Toggle on={meta} onChange={setMeta} /></label>
        </div>
        <div>
          <div className="label mb-2">{t("ex.folder")}</div>
          <div className="flex gap-2">
            <input className="input" value={folder} onChange={(e) => setFolder(e.target.value)} />
            <button className="btn shrink-0" onClick={pick}><FolderOpen size={15} />{t("set.browse")}</button>
          </div>
        </div>
        <p className="text-[12px] text-faint leading-relaxed">{t("ex.note")}</p>
      </div>
    </Modal>
  );
}

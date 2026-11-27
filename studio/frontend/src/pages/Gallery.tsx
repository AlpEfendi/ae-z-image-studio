import { useCallback, useEffect, useMemo, useState } from "react";
import {
  CheckSquare, ChevronDown, Download, Images, LayoutGrid, RefreshCw, Rows3, Search, Square, Star, Trash2, X, CheckCircle2,
} from "lucide-react";
import { api, imgUrl, thumbUrl, type ImageItem } from "../api";
import { useApp } from "../store";
import { cls, fmtSecs } from "../util";
import { Confirm, Empty, PageHeader } from "../components/ui";
import { Viewer } from "../components/Viewer";
import { InfoPanel } from "../components/InfoPanel";
import { ExportDialog } from "../components/ExportDialog";

type Facets = { sizes: string[]; ratios: string[]; models: string[] };

function Select({ value, onChange, options, all }: { value: string; onChange: (v: string) => void; options: string[]; all: string }) {
  return (
    <div className="relative">
      <select className="input h-8 pr-7 appearance-none text-[12.5px] w-auto" value={value} onChange={(e) => onChange(e.target.value)}>
        <option value="">{all}</option>
        {options.map((o) => <option key={o} value={o}>{o}</option>)}
      </select>
      <ChevronDown size={13} className="absolute right-2.5 top-1/2 -translate-y-1/2 text-faint pointer-events-none" />
    </div>
  );
}

export default function Gallery({ favoritesOnly = false }: { favoritesOnly?: boolean }) {
  const { t, lang, toast, errText, imagesVersion } = useApp();
  const [items, setItems] = useState<ImageItem[]>([]);
  const [facets, setFacets] = useState<Facets>({ sizes: [], ratios: [], models: [] });
  const [q, setQ] = useState("");
  const [sort, setSort] = useState<"newest" | "oldest">("newest");
  const [fav, setFav] = useState(favoritesOnly);
  const [size, setSize] = useState("");
  const [ratio, setRatio] = useState("");
  const [model, setModel] = useState("");
  const [view, setView] = useState<"grid" | "masonry">(() => (localStorage.getItem("zs-gview") as "grid" | "masonry") || "masonry");
  const [selecting, setSelecting] = useState(false);
  const [sel, setSel] = useState<Set<number>>(new Set());
  const [open, setOpen] = useState<number | null>(null);
  const [confirmDel, setConfirmDel] = useState<number[] | null>(null);
  const [exportIds, setExportIds] = useState<number[] | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => setFav(favoritesOnly), [favoritesOnly]);
  useEffect(() => localStorage.setItem("zs-gview", view), [view]);

  const load = useCallback(async () => {
    const p = new URLSearchParams({ q, sort, favorite: String(fav), size, ratio, model, limit: "2000" });
    const r = await api.get<{ items: ImageItem[]; facets: Facets }>(`/api/images?${p}`);
    setItems(r.items);
    setFacets(r.facets);
    setLoading(false);
  }, [q, sort, fav, size, ratio, model]);
  useEffect(() => { const h = setTimeout(load, q ? 200 : 0); return () => clearTimeout(h); }, [load, imagesVersion, q]);

  const toggle = (id: number) => setSel((s) => { const n = new Set(s); n.has(id) ? n.delete(id) : n.add(id); return n; });
  const update = (i: ImageItem) => setItems((xs) => (fav && !i.favorite ? xs.filter((x) => x.id !== i.id) : xs.map((x) => (x.id === i.id ? i : x))));
  const openIdx = useMemo(() => items.findIndex((i) => i.id === open), [items, open]);
  const cur = openIdx >= 0 ? items[openIdx] : null;

  const doDelete = async (ids: number[]) => {
    setConfirmDel(null);
    try {
      const r = await api.post<{ results: { ok: boolean }[] }>("/api/images/delete", { ids });
      toast(t("gal.deleted", { n: r.results.filter((x) => x.ok).length }));
      setSel(new Set());
      if (open && ids.includes(open)) setOpen(null);
      load();
    } catch (e) { toast(errText(e), "err"); }
  };
  const favMany = async (value: boolean) => {
    await api.post("/api/images/favorite", { ids: [...sel], value });
    load();
  };
  const rescan = async () => {
    const r = await api.post<{ added: number }>("/api/gallery/rescan");
    toast(t("gal.scanned", { a: r.added }), "info");
    load();
  };

  useEffect(() => {
    if (open === null) return;
    const f = (e: KeyboardEvent) => {
      if ((e.target as HTMLElement)?.tagName === "INPUT") return;
      if (e.key === "Escape") setOpen(null);
      if (e.key === "ArrowLeft" && openIdx > 0) setOpen(items[openIdx - 1].id);
      if (e.key === "ArrowRight" && openIdx < items.length - 1) setOpen(items[openIdx + 1].id);
    };
    window.addEventListener("keydown", f);
    return () => window.removeEventListener("keydown", f);
  }, [open, openIdx, items]);

  const tile = (i: ImageItem) => {
    const picked = sel.has(i.id);
    return (
      <div key={i.id} className={cls("group relative rounded-lg overflow-hidden bg-raised cursor-pointer animate-fadein", view === "masonry" && "mb-3 break-inside-avoid",
        picked && "ring-2 ring-accent ring-offset-2 ring-offset-bg")}
        onClick={() => (selecting ? toggle(i.id) : setOpen(i.id))}>
        <img src={thumbUrl(i.id)} loading="lazy" decoding="async" alt=""
          className={cls("w-full block transition duration-300 group-hover:scale-[1.02]", view === "grid" && "aspect-square object-cover")}
          style={view === "masonry" ? { aspectRatio: `${i.width}/${i.height}` } : undefined} />
        <div className="absolute inset-x-0 bottom-0 p-2.5 bg-gradient-to-t from-black/75 to-transparent opacity-0 group-hover:opacity-100 transition">
          <div className="text-[11.5px] text-white/90 line-clamp-2 leading-snug">{i.prompt}</div>
          <div className="text-[10.5px] text-white/60 mt-1 tabular-nums">{i.width}×{i.height} · {fmtSecs(i.seconds, lang)}</div>
        </div>
        <div className="absolute top-2 left-2 flex gap-1">
          {(selecting || picked) && (
            <span className="h-6 w-6 rounded-md bg-black/55 backdrop-blur flex items-center justify-center text-white">
              {picked ? <CheckCircle2 size={15} className="text-accent" /> : <Square size={14} />}
            </span>
          )}
        </div>
        <button onClick={async (e) => { e.stopPropagation(); update(await api.patch<ImageItem>(`/api/images/${i.id}`, { favorite: !i.favorite })); }}
          className={cls("absolute top-2 right-2 h-7 w-7 rounded-md bg-black/45 backdrop-blur flex items-center justify-center transition",
            i.favorite ? "text-warn opacity-100" : "text-white opacity-0 group-hover:opacity-100")}
          title={i.favorite ? t("gal.fav_remove") : t("gal.fav_add")}>
          <Star size={14} fill={i.favorite ? "currentColor" : "none"} />
        </button>
      </div>
    );
  };

  return (
    <div className="flex flex-col h-full min-h-0">
      <PageHeader title={favoritesOnly ? t("nav.favorites") : t("nav.gallery")} sub={t("gal.count", { n: items.length })}>
        <button className="btn-ghost h-8" onClick={rescan} title={t("gal.rescan")}><RefreshCw size={14} /></button>
        <div className="seg">
          <button className={view === "masonry" ? "on" : ""} onClick={() => setView("masonry")} title={t("gal.masonry")}><Rows3 size={14} /></button>
          <button className={view === "grid" ? "on" : ""} onClick={() => setView("grid")} title={t("gal.grid")}><LayoutGrid size={14} /></button>
        </div>
        <button className={cls("btn h-8", selecting && "chip-on")} onClick={() => { setSelecting((v) => !v); setSel(new Set()); }}>
          <CheckSquare size={14} />{t("gal.select")}
        </button>
      </PageHeader>

      <div className="flex items-center gap-2 px-6 py-3 border-b border-line flex-wrap">
        <div className="relative w-[280px]">
          <Search size={14} className="absolute left-3 top-1/2 -translate-y-1/2 text-faint" />
          <input className="input h-8 pl-8" placeholder={t("gal.search")} value={q} onChange={(e) => setQ(e.target.value)} />
        </div>
        <div className="seg">
          <button className={sort === "newest" ? "on" : ""} onClick={() => setSort("newest")}>{t("gal.newest")}</button>
          <button className={sort === "oldest" ? "on" : ""} onClick={() => setSort("oldest")}>{t("gal.oldest")}</button>
        </div>
        {!favoritesOnly && (
          <button className={cls("chip h-8", fav && "chip-on")} onClick={() => setFav((v) => !v)}><Star size={13} fill={fav ? "currentColor" : "none"} />{t("gal.favorites")}</button>
        )}
        <Select value={size} onChange={setSize} options={facets.sizes} all={t("gal.all_sizes")} />
        <Select value={ratio} onChange={setRatio} options={facets.ratios} all={t("gal.all_ratios")} />
        <Select value={model} onChange={setModel} options={facets.models} all={t("gal.all_models")} />
        {(q || size || ratio || model || (fav && !favoritesOnly)) && (
          <button className="btn-ghost h-8 text-[12px]" onClick={() => { setQ(""); setSize(""); setRatio(""); setModel(""); if (!favoritesOnly) setFav(false); }}><X size={13} /></button>
        )}
      </div>

      {selecting && (
        <div className="flex items-center gap-2 px-6 py-2 border-b border-line bg-accent/[0.06] animate-fadein">
          <span className="text-[12.5px] mr-2">{t("gal.selected", { n: sel.size })}</span>
          <button className="btn h-7 text-[12px]" onClick={() => setSel(new Set(items.map((i) => i.id)))}>{t("gal.select_all")}</button>
          <button className="btn h-7 text-[12px]" onClick={() => setSel(new Set())}>{t("gal.clear_sel")}</button>
          <div className="ml-auto flex gap-2">
            <button className="btn h-7 text-[12px]" disabled={!sel.size} onClick={() => favMany(true)}><Star size={13} />{t("gal.fav_add")}</button>
            <button className="btn h-7 text-[12px]" disabled={!sel.size} onClick={() => setExportIds([...sel])}><Download size={13} />{t("info.export")}</button>
            <button className="btn-danger h-7 text-[12px]" disabled={!sel.size} onClick={() => setConfirmDel([...sel])}><Trash2 size={13} />{t("gal.delete")}</button>
          </div>
        </div>
      )}

      <div className="flex-1 overflow-auto p-6">
        {!loading && items.length === 0 ? (
          <Empty icon={favoritesOnly ? <Star size={20} /> : <Images size={20} />} title={t("gal.empty")} body={favoritesOnly ? t("gal.empty_fav") : undefined} />
        ) : view === "masonry" ? (
          <div className="columns-2 md:columns-3 xl:columns-4 2xl:columns-5 gap-3">{items.map(tile)}</div>
        ) : (
          <div className="grid gap-3 grid-cols-[repeat(auto-fill,minmax(200px,1fr))]">{items.map(tile)}</div>
        )}
      </div>

      {cur && (
        <div className="fixed inset-0 z-40 bg-bg flex animate-fadein">
          <div className="flex-1 min-w-0 flex flex-col">
            <div className="h-12 flex items-center justify-between px-4">
              <div className="text-muted text-[12.5px] tabular-nums">{openIdx + 1} / {items.length}</div>
              <div className="flex gap-1">
                <button className="icon-btn" title={t("gal.delete")} onClick={() => setConfirmDel([cur.id])}><Trash2 size={16} /></button>
                <button className="icon-btn" title={t("view.close")} onClick={() => setOpen(null)}><X size={18} /></button>
              </div>
            </div>
            <div className="flex-1 min-h-0 px-4 pb-4">
              <Viewer key={cur.id} src={imgUrl(cur.id)} thumb={thumbUrl(cur.id)} width={cur.width} height={cur.height}
                onPrev={openIdx > 0 ? () => setOpen(items[openIdx - 1].id) : undefined}
                onNext={openIdx < items.length - 1 ? () => setOpen(items[openIdx + 1].id) : undefined} />
            </div>
          </div>
          <InfoPanel img={cur} onChange={update} />
        </div>
      )}

      <Confirm open={!!confirmDel} danger title={t("gal.del_title")} body={t("gal.del_body", { n: confirmDel?.length ?? 0 })}
        confirmText={t("gal.delete")} onCancel={() => setConfirmDel(null)} onConfirm={() => confirmDel && doDelete(confirmDel)} />
      {exportIds && <ExportDialog ids={exportIds} open onClose={() => setExportIds(null)} />}
    </div>
  );
}

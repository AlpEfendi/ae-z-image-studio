import { useCallback, useEffect, useRef, useState } from "react";
import { Copy, Download, Pencil, Plus, Search, Sparkles, Star, Trash2, Upload, BookText, ChevronDown } from "lucide-react";
import { api, type PromptItem } from "../api";
import { useApp } from "../store";
import { cls, copyText } from "../util";
import { Confirm, Empty, Modal, PageHeader } from "../components/ui";

type Edit = { id?: number; title: string; text: string; category: string; favorite: boolean };

export default function Prompts() {
  const { t, toast, errText, setDraft, go } = useApp();
  const [items, setItems] = useState<PromptItem[]>([]);
  const [cats, setCats] = useState<string[]>([]);
  const [cat, setCat] = useState("all");
  const [q, setQ] = useState("");
  const [edit, setEdit] = useState<Edit | null>(null);
  const [del, setDel] = useState<PromptItem | null>(null);
  const fileRef = useRef<HTMLInputElement>(null);

  const load = useCallback(() => api.get<{ items: PromptItem[]; categories: string[] }>("/api/prompts").then((r) => { setItems(r.items); setCats(r.categories); }), []);
  useEffect(() => { load(); }, [load]);

  const list = items.filter((p) =>
    (cat === "all" || (cat === "fav" ? !!p.favorite : cat === "mine" ? !p.builtin : p.category === cat)) &&
    (!q || (p.title + " " + p.text).toLowerCase().includes(q.toLowerCase())));

  const save = async () => {
    if (!edit) return;
    try {
      if (edit.id) await api.put(`/api/prompts/${edit.id}`, edit); else await api.post("/api/prompts", edit);
      setEdit(null); load();
    } catch (e) { toast(errText(e), "err"); }
  };
  const fav = async (p: PromptItem) => { await api.post(`/api/prompts/${p.id}/favorite`, { value: !p.favorite }); load(); };
  const use = (p: PromptItem) => { setDraft({ prompt: p.text }); go("generate"); };
  const onImport = async (file: File) => {
    try {
      const data = JSON.parse(await file.text());
      const r = await api.post<{ added: number }>("/api/prompts/import", Array.isArray(data) ? { prompts: data } : data);
      toast(t("pr.imported", { n: r.added })); load();
    } catch (e) { toast(e instanceof SyntaxError ? t("err.generic", { c: "JSON" }) : errText(e), "err"); }
  };
  const count = (c: string) => items.filter((p) => (c === "fav" ? p.favorite : c === "mine" ? !p.builtin : p.category === c)).length;

  return (
    <div className="flex flex-col h-full min-h-0">
      <PageHeader title={t("pr.title")} sub={`${items.length}`}>
        <input ref={fileRef} type="file" accept="application/json,.json" className="hidden" onChange={(e) => { const f = e.target.files?.[0]; if (f) onImport(f); e.target.value = ""; }} />
        <button className="btn h-8" onClick={() => fileRef.current?.click()}><Upload size={14} />{t("pr.import")}</button>
        <a className="btn h-8" href="/api/prompts/export" download><Download size={14} />{t("pr.export")}</a>
        <button className="btn-primary h-8" onClick={() => setEdit({ title: "", text: "", category: cat !== "all" && cat !== "fav" && cat !== "mine" ? cat : "custom", favorite: false })}><Plus size={14} />{t("pr.new")}</button>
      </PageHeader>
      <div className="flex flex-1 min-h-0">
        <aside className="w-[220px] shrink-0 border-r border-line p-3 overflow-auto space-y-0.5">
          {[["all", t("pr.all"), items.length], ["fav", t("pr.fav"), count("fav")], ["mine", t("pr.mine"), count("mine")]].map(([k, l, n]) => (
            <button key={k as string} onClick={() => setCat(k as string)} className={cls("w-full flex items-center justify-between h-8 px-2.5 rounded-lg text-[12.5px]", cat === k ? "bg-raised text-fg" : "text-muted hover:text-fg hover:bg-raised/60")}>
              <span>{l}</span><span className="text-faint tabular-nums text-[11px]">{n}</span>
            </button>
          ))}
          <div className="h-px bg-line my-2" />
          {cats.map((c) => (
            <button key={c} onClick={() => setCat(c)} className={cls("w-full flex items-center justify-between h-8 px-2.5 rounded-lg text-[12.5px]", cat === c ? "bg-raised text-fg" : "text-muted hover:text-fg hover:bg-raised/60")}>
              <span className="truncate">{t(`cat.${c}`)}</span><span className="text-faint tabular-nums text-[11px]">{count(c)}</span>
            </button>
          ))}
        </aside>
        <div className="flex-1 min-w-0 overflow-auto p-6">
          <div className="relative w-[320px] mb-5">
            <Search size={14} className="absolute left-3 top-1/2 -translate-y-1/2 text-faint" />
            <input className="input h-8 pl-8" placeholder={t("pr.search")} value={q} onChange={(e) => setQ(e.target.value)} />
          </div>
          {list.length === 0 ? <Empty icon={<BookText size={20} />} title={t("pr.empty")} /> : (
            <div className="grid gap-3 grid-cols-[repeat(auto-fill,minmax(320px,1fr))]">
              {list.map((p) => (
                <div key={p.id} className="card p-4 flex flex-col group animate-fadein hover:border-faint/40 transition-colors">
                  <div className="flex items-start gap-2">
                    <div className="min-w-0 flex-1">
                      <div className="font-medium truncate">{p.title}</div>
                      <div className="text-[11px] text-faint mt-0.5">{t(`cat.${p.category}`)}{p.builtin ? ` · ${t("pr.builtin")}` : ""}</div>
                    </div>
                    <button className={cls("icon-btn h-7 w-7", !!p.favorite && "text-warn")} onClick={() => fav(p)}><Star size={14} fill={p.favorite ? "currentColor" : "none"} /></button>
                  </div>
                  <p className="text-[12.5px] text-muted leading-relaxed mt-2.5 line-clamp-4 flex-1">{p.text}</p>
                  <div className="flex items-center gap-1 mt-3 pt-3 border-t border-line/60">
                    <button className="btn h-7 text-[12px]" onClick={() => use(p)}><Sparkles size={13} />{t("pr.use")}</button>
                    <div className="ml-auto flex gap-0.5">
                      <button className="icon-btn h-7 w-7" title={t("pr.copy")} onClick={async () => { await copyText(p.text); toast(t("info.copied"), "info"); }}><Copy size={13} /></button>
                      <button className="icon-btn h-7 w-7" title={t("pr.edit")} onClick={() => setEdit({ id: p.id, title: p.title, text: p.text, category: p.category, favorite: !!p.favorite })}><Pencil size={13} /></button>
                      <button className="icon-btn h-7 w-7" title={t("pr.delete")} onClick={() => setDel(p)}><Trash2 size={13} /></button>
                    </div>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>

      <Modal open={!!edit} onClose={() => setEdit(null)} title={edit?.id ? t("pr.edit") : t("pr.new")} width={560}
        footer={<><button className="btn" onClick={() => setEdit(null)}>{t("pr.cancel")}</button><button className="btn-primary" onClick={save} disabled={!edit?.text.trim()}>{t("pr.save")}</button></>}>
        {edit && (
          <div className="space-y-4">
            <label className="block"><span className="label">{t("pr.f_title")}</span><input className="input mt-1.5" value={edit.title} onChange={(e) => setEdit({ ...edit, title: e.target.value })} /></label>
            <label className="block"><span className="label">{t("pr.f_cat")}</span>
              <div className="relative mt-1.5">
                <select className="input appearance-none" value={edit.category} onChange={(e) => setEdit({ ...edit, category: e.target.value })}>
                  {[...cats, "custom"].map((c) => <option key={c} value={c}>{t(`cat.${c}`)}</option>)}
                </select>
                <ChevronDown size={14} className="absolute right-3 top-1/2 -translate-y-1/2 text-faint pointer-events-none" />
              </div>
            </label>
            <label className="block"><span className="label">{t("pr.f_text")}</span>
              <textarea className="w-full mt-1.5 min-h-[160px] bg-raised border border-line rounded-lg p-3 leading-relaxed outline-none focus:border-accent/60" value={edit.text} onChange={(e) => setEdit({ ...edit, text: e.target.value })} /></label>
          </div>
        )}
      </Modal>
      <Confirm open={!!del} danger title={t("pr.del_confirm")} body={del?.title} confirmText={t("pr.delete")} onCancel={() => setDel(null)}
        onConfirm={async () => { if (del) await api.del(`/api/prompts/${del.id}`); setDel(null); load(); }} />
    </div>
  );
}

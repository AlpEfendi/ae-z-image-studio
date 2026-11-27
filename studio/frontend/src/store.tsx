import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { api, ApiError, type ImageItem, type JobParams, type Settings, type Snapshot, type Status } from "./api";
import { translate, type Key, type Lang } from "./i18n";

export type Page = "generate" | "gallery" | "queue" | "favorites" | "prompts" | "system" | "benchmark" | "settings" | "about";

export type Draft = Partial<Pick<JobParams, "prompt" | "width" | "height" | "seed" | "vae_mode">> & { seed_mode?: "random" | "fixed" };

type Toast = { id: number; text: string; kind: "ok" | "err" | "info" };

type Ctx = {
  page: Page; go: (p: Page) => void;
  settings: Settings | null; saveSettings: (s: Partial<Settings>) => Promise<void>;
  status: Status | null; refreshStatus: () => void;
  snap: Snapshot | null; online: boolean;
  lang: Lang; t: (k: Key | string, v?: Record<string, string | number>) => string;
  toast: (text: string, kind?: Toast["kind"]) => void; toasts: Toast[];
  draft: Draft | null; setDraft: (d: Draft | null) => void;
  focusImage: ImageItem | null; setFocusImage: (i: ImageItem | null) => void;
  imagesVersion: number; bumpImages: () => void;
  errText: (e: unknown) => string;
};

const C = createContext<Ctx>(null as unknown as Ctx);
export const useApp = () => useContext(C);

const pageFromHash = (): Page => {
  const h = location.hash.replace("#/", "") as Page;
  return (["generate", "gallery", "queue", "favorites", "prompts", "system", "benchmark", "settings", "about"] as Page[]).includes(h) ? h : "generate";
};

export function AppProvider({ children }: { children: ReactNode }) {
  const [page, setPage] = useState<Page>(pageFromHash());
  const [settings, setSettings] = useState<Settings | null>(null);
  const [status, setStatus] = useState<Status | null>(null);
  const [snap, setSnap] = useState<Snapshot | null>(null);
  const [online, setOnline] = useState(true);
  const [toasts, setToasts] = useState<Toast[]>([]);
  const [draft, setDraft] = useState<Draft | null>(null);
  const [focusImage, setFocusImage] = useState<ImageItem | null>(null);
  const [imagesVersion, setImagesVersion] = useState(0);
  const lastDone = useRef<number | null>(null);
  const lang: Lang = settings?.language ?? "tr";

  const t = useCallback((k: Key | string, v?: Record<string, string | number>) => translate(lang, k, v), [lang]);
  const toast = useCallback((text: string, kind: Toast["kind"] = "ok") => {
    const id = Date.now() + Math.random();
    setToasts((x) => [...x.slice(-3), { id, text, kind }]);
    setTimeout(() => setToasts((x) => x.filter((y) => y.id !== id)), 4200);
  }, []);
  const errText = useCallback((e: unknown) => {
    if (e instanceof ApiError) {
      const k = `err.${e.code}`;
      const s = translate(lang, k);
      return s === k ? translate(lang, "err.generic", { c: e.code }) : s;
    }
    return translate(lang, "err.offline");
  }, [lang]);

  const go = useCallback((p: Page) => { location.hash = `#/${p}`; setPage(p); }, []);
  useEffect(() => {
    const f = () => setPage(pageFromHash());
    window.addEventListener("hashchange", f);
    return () => window.removeEventListener("hashchange", f);
  }, []);

  const refreshStatus = useCallback(() => {
    api.get<Status>("/api/status").then((s) => { setStatus(s); setOnline(true); }).catch(() => setOnline(false));
  }, []);

  useEffect(() => {
    api.get<Settings>("/api/settings").then(setSettings).catch(() => setOnline(false));
    refreshStatus();
    const iv = setInterval(refreshStatus, 5000);
    return () => clearInterval(iv);
  }, [refreshStatus]);

  useEffect(() => {
    if (!settings) return;
    document.documentElement.classList.toggle("light", settings.theme === "light");
    document.documentElement.lang = settings.language;
    try { localStorage.setItem("zs-theme", settings.theme); } catch { /* ignore */ }
  }, [settings]);

  // live job state over Server-Sent Events (reconnects on its own)
  useEffect(() => {
    let es: EventSource | null = null;
    let closed = false;
    const open = () => {
      es = new EventSource("/api/events");
      es.onmessage = (ev) => {
        setOnline(true);
        const s: Snapshot = JSON.parse(ev.data);
        setSnap(s);
        const done = s.counts?.done ?? 0;
        if (lastDone.current !== null && done > lastDone.current) setImagesVersion((v) => v + 1);
        lastDone.current = done;
      };
      es.onerror = () => {
        setOnline(false);
        es?.close();
        if (!closed) setTimeout(open, 2000);
      };
    };
    open();
    return () => { closed = true; es?.close(); };
  }, []);

  const saveSettings = useCallback(async (s: Partial<Settings>) => {
    const r = await api.put<Settings>("/api/settings", s);
    setSettings(r);
  }, []);

  const value = useMemo<Ctx>(() => ({
    page, go, settings, saveSettings, status, refreshStatus, snap, online, lang, t, toast, toasts,
    draft, setDraft, focusImage, setFocusImage, imagesVersion, bumpImages: () => setImagesVersion((v) => v + 1), errText,
  }), [page, go, settings, saveSettings, status, refreshStatus, snap, online, lang, t, toast, toasts, draft, focusImage, imagesVersion, errText]);

  return <C.Provider value={value}>{children}</C.Provider>;
}

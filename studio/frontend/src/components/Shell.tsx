import {
  Activity, Gauge, GalleryHorizontalEnd, Info, Languages, ListOrdered, Moon, Settings as Cog, Sparkles, Star, Sun,
  BookText, Timer,
} from "lucide-react";
import { useApp, type Page } from "../store";
import { cls, fmtMiB } from "../util";

const NAV: { id: Page; icon: typeof Sparkles; key: string }[] = [
  { id: "generate", icon: Sparkles, key: "nav.generate" },
  { id: "gallery", icon: GalleryHorizontalEnd, key: "nav.gallery" },
  { id: "queue", icon: ListOrdered, key: "nav.queue" },
  { id: "favorites", icon: Star, key: "nav.favorites" },
  { id: "prompts", icon: BookText, key: "nav.prompts" },
  { id: "system", icon: Activity, key: "nav.system" },
  { id: "benchmark", icon: Timer, key: "nav.benchmark" },
];

export function Logo() {
  return (
    // the logo image itself (desktop/icons/logo.png), not a redrawing
    <img src="/favicon.svg" alt="" className="h-8 w-8 shrink-0" draggable={false} />
  );
}

export function SideNav() {
  const { page, go, t, snap } = useApp();
  const pending = (snap?.counts?.pending ?? 0) + (snap?.current ? 1 : 0);
  const item = (n: { id: Page; icon: typeof Sparkles; key: string }) => {
    const Icon = n.icon;
    const on = page === n.id;
    return (
      <button key={n.id} onClick={() => go(n.id)} title={t(n.key)}
        className={cls("group relative w-full flex items-center gap-3 h-9 px-3 rounded-lg text-[13px] transition",
          on ? "bg-raised text-fg" : "text-muted hover:text-fg hover:bg-raised/60")}>
        {on && <span className="absolute left-0 top-2 bottom-2 w-[2px] rounded-full bg-accent" />}
        <Icon size={16} strokeWidth={on ? 2.2 : 1.8} className="shrink-0" />
        <span className="truncate hidden xl:block">{t(n.key)}</span>
        {n.id === "queue" && pending > 0 && (
          <span className="ml-auto hidden xl:inline-flex badge bg-accent/15 text-accent tabular-nums">{pending}</span>
        )}
      </button>
    );
  };
  return (
    <nav className="w-[60px] xl:w-[212px] shrink-0 border-r border-line bg-panel flex flex-col py-3 px-2.5 gap-0.5">
      {NAV.map(item)}
      <div className="mt-auto flex flex-col gap-0.5">
        {item({ id: "settings", icon: Cog, key: "nav.settings" })}
        {item({ id: "about", icon: Info, key: "nav.about" })}
      </div>
    </nav>
  );
}

export function TopBar() {
  const { t, status, snap, settings, saveSettings, go, online, lang } = useApp();
  const g = status?.gpu;
  const cur = snap?.current;
  const live = cur?.live;
  const vramPct = g?.vram_used_mib != null && g?.vram_total_mib ? (g.vram_used_mib / g.vram_total_mib) * 100 : null;
  const model = status?.model_list?.[0];
  return (
    <header className="h-14 shrink-0 border-b border-line bg-panel flex items-center gap-4 px-4">
      <div className="flex items-center gap-2.5 w-[188px] shrink-0">
        <Logo />
        <div className="leading-tight min-w-0">
          <div className="font-semibold tracking-tight text-[13.5px]">AE Z-Image Studio</div>
          <div className="text-[10.5px] text-faint truncate">{t("app.subtitle")}</div>
        </div>
      </div>

      <div className="flex items-center gap-2 min-w-0">
        <div className="chip !cursor-default" title={t("gen.model")}>
          <span className={cls("h-1.5 w-1.5 rounded-full", model?.ready ? "bg-ok" : "bg-bad")} />
          <span className="text-fg">{model?.name ?? "Z-Image-Turbo"}</span>
        </div>
        <div className="chip !cursor-default hidden lg:inline-flex" title={g ? `${g.name} · ${t("sys.driver")} ${g.driver}` : t("top.gpu_none")}>
          <Gauge size={13} />
          <span className={cls("h-1.5 w-1.5 rounded-full", g ? "bg-ok" : "bg-warn")} />
          <span className="truncate max-w-[200px]">{g ? g.name.replace("NVIDIA GeForce ", "") : t("top.gpu_none")}</span>
        </div>
        <div className="chip !cursor-default hidden md:inline-flex w-[170px]" title={t("top.vram")}>
          <span className="text-faint">{t("top.vram")}</span>
          <div className="flex-1 h-1 rounded-full bg-line overflow-hidden">
            <div className={cls("h-full rounded-full transition-[width] duration-700", (vramPct ?? 0) > 90 ? "bg-warn" : "bg-accent")} style={{ width: `${vramPct ?? 0}%` }} />
          </div>
          <span className="tabular-nums text-fg">{g ? fmtMiB(g.vram_used_mib) : "N/A"}</span>
        </div>
      </div>

      <div className="ml-auto flex items-center gap-1.5">
        {!online && <span className="badge bg-bad/15 text-bad">offline</span>}
        <button onClick={() => go("queue")} className={cls("chip", cur && "border-accent/40")}>
          {cur ? (
            <>
              <span className="h-1.5 w-1.5 rounded-full bg-accent animate-pulseDot" />
              <span className="text-fg">{t(`stage.${live?.stage ?? "preparing"}`)}</span>
              {live?.stage === "sampling" && <span className="tabular-nums text-muted">{live.step}/{live.steps}</span>}
              {(snap?.counts?.pending ?? 0) > 0 && <span className="text-faint">· {t("top.queue", { n: snap!.counts.pending })}</span>}
            </>
          ) : (
            <><span className="h-1.5 w-1.5 rounded-full bg-faint" />{t("top.idle")}</>
          )}
        </button>
        <button className="icon-btn" title={t("top.theme")}
          onClick={() => settings && saveSettings({ theme: settings.theme === "dark" ? "light" : "dark" })}>
          {settings?.theme === "light" ? <Moon size={16} /> : <Sun size={16} />}
        </button>
        <button className="icon-btn !w-auto px-2 gap-1 text-[12px] font-medium" title={t("top.lang")}
          onClick={() => saveSettings({ language: lang === "tr" ? "en" : "tr" })}>
          <Languages size={15} />{lang.toUpperCase()}
        </button>
        <button className="icon-btn" title={t("nav.settings")} onClick={() => go("settings")}><Cog size={16} /></button>
      </div>
    </header>
  );
}

import { useCallback, useEffect, useRef, useState } from "react";
import { ChevronLeft, ChevronRight, Maximize2, Minimize2, Minus, Plus, Scan } from "lucide-react";
import { useApp } from "../store";
import { cls } from "../util";

type Props = {
  src: string; width: number; height: number; onPrev?: () => void; onNext?: () => void; overlay?: React.ReactNode;
  thumb?: string;
};

export function Viewer(p: Props) {
  const [full, setFull] = useState(false);
  return (
    <>
      <Stage {...p} full={false} onFull={() => setFull(true)} />
      {full && (
        <div className="fixed inset-0 z-50 bg-black/95 animate-fadein">
          <Stage {...p} full onFull={() => setFull(false)} />
        </div>
      )}
    </>
  );
}

function Stage({ src, width, height, onPrev, onNext, overlay, full, onFull, thumb }: Props & { full: boolean; onFull: () => void }) {
  const { t } = useApp();
  const box = useRef<HTMLDivElement>(null);
  const [fit, setFit] = useState(1);
  const [scale, setScale] = useState<number | null>(null); // null = fit
  const [off, setOff] = useState({ x: 0, y: 0 });
  const [loaded, setLoaded] = useState(false);
  const drag = useRef<{ x: number; y: number; ox: number; oy: number } | null>(null);
  const down = useRef({ x: 0, y: 0 });

  const measure = useCallback(() => {
    const el = box.current;
    if (!el) return;
    const pad = full ? 48 : 32;
    setFit(Math.min((el.clientWidth - pad) / width, (el.clientHeight - pad) / height, 1));
  }, [width, height, full]);

  useEffect(() => {
    measure();
    const ro = new ResizeObserver(measure);
    if (box.current) ro.observe(box.current);
    return () => ro.disconnect();
  }, [measure]);
  useEffect(() => { setScale(null); setOff({ x: 0, y: 0 }); setLoaded(false); }, [src]);

  const s = scale ?? fit;
  const zoomTo = (ns: number, cx = 0, cy = 0) => {
    ns = Math.max(fit * 0.5, Math.min(8, ns));
    const k = ns / s;
    setOff((o) => ({ x: cx - (cx - o.x) * k, y: cy - (cy - o.y) * k }));
    setScale(ns);
  };

  useEffect(() => {
    if (!full) return;
    const f = (e: KeyboardEvent) => {
      if (e.key === "Escape") onFull();
      if (e.key === "ArrowLeft") onPrev?.();
      if (e.key === "ArrowRight") onNext?.();
      if (e.key === "+" || e.key === "=") zoomTo(s * 1.25);
      if (e.key === "-") zoomTo(s / 1.25);
      if (e.key === "0") { setScale(null); setOff({ x: 0, y: 0 }); }
    };
    window.addEventListener("keydown", f);
    return () => window.removeEventListener("keydown", f);
  });

  const onWheel = (e: React.WheelEvent) => {
    const r = box.current!.getBoundingClientRect();
    zoomTo(s * (e.deltaY < 0 ? 1.15 : 1 / 1.15), e.clientX - r.left - r.width / 2, e.clientY - r.top - r.height / 2);
  };

  return (
    <div ref={box} className={cls("relative w-full h-full overflow-hidden select-none", !full && "checker rounded-xl2")}
      onWheel={onWheel}
      onMouseDown={(e) => { down.current = { x: e.clientX, y: e.clientY }; drag.current = { x: e.clientX, y: e.clientY, ox: off.x, oy: off.y }; }}
      onMouseMove={(e) => { const d = drag.current; if (d && scale !== null) setOff({ x: d.ox + e.clientX - d.x, y: d.oy + e.clientY - d.y }); }}
      onMouseUp={() => (drag.current = null)} onMouseLeave={() => (drag.current = null)}
      onClick={(e) => {
        // single click opens or closes fullscreen; a drag (pan) or a click on a button does not
        const d = down.current;
        if (Math.abs(e.clientX - d.x) + Math.abs(e.clientY - d.y) < 5 && !(e.target as HTMLElement).closest("button")) onFull();
      }}
      style={{ cursor: full && scale !== null ? (drag.current ? "grabbing" : "grab") : full ? "zoom-out" : "zoom-in" }}>
      <div className="absolute left-1/2 top-1/2" style={{
        width, height, transform: `translate(calc(-50% + ${off.x}px), calc(-50% + ${off.y}px)) scale(${s})`,
        transition: drag.current ? "none" : "transform .18s ease-out",
      }}>
        {thumb && !loaded && <img src={thumb} className="absolute inset-0 w-full h-full object-cover blur-[2px]" draggable={false} alt="" />}
        <img src={src} width={width} height={height} draggable={false} alt=""
          onLoad={() => setLoaded(true)}
          className={cls("relative block w-full h-full rounded-[3px] shadow-2xl transition-opacity duration-300", loaded ? "opacity-100" : "opacity-0")} />
      </div>
      {overlay}
      {onPrev && <button className="absolute left-3 top-1/2 -translate-y-1/2 icon-btn bg-panel/80 backdrop-blur border border-line h-9 w-9" onClick={onPrev} title={t("view.prev")}><ChevronLeft size={18} /></button>}
      {onNext && <button className="absolute right-3 top-1/2 -translate-y-1/2 icon-btn bg-panel/80 backdrop-blur border border-line h-9 w-9" onClick={onNext} title={t("view.next")}><ChevronRight size={18} /></button>}
      <div className="absolute bottom-3 left-1/2 -translate-x-1/2 flex items-center gap-0.5 p-1 rounded-xl bg-panel/85 backdrop-blur border border-line shadow-lg"
        onMouseDown={(e) => e.stopPropagation()}>
        <button className="icon-btn h-7 w-7" title={t("view.zoom_out")} onClick={() => zoomTo(s / 1.25)}><Minus size={14} /></button>
        <button className="h-7 px-2 rounded-md text-[11.5px] tabular-nums text-muted hover:text-fg w-[52px]" onClick={() => zoomTo(1)}>{Math.round(s * 100)}%</button>
        <button className="icon-btn h-7 w-7" title={t("view.zoom_in")} onClick={() => zoomTo(s * 1.25)}><Plus size={14} /></button>
        <button className="icon-btn h-7 w-7" title={t("view.fit")} onClick={() => { setScale(null); setOff({ x: 0, y: 0 }); }}><Scan size={14} /></button>
        <span className="w-px h-4 bg-line mx-1" />
        <span className="px-1.5 text-[11.5px] tabular-nums text-faint">{width}×{height}</span>
        <button className="icon-btn h-7 w-7" title={full ? t("view.close") : t("view.full")} onClick={onFull}>
          {full ? <Minimize2 size={14} /> : <Maximize2 size={14} />}
        </button>
      </div>
    </div>
  );
}

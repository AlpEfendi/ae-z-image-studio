import { useEffect, type ReactNode } from "react";
import { X } from "lucide-react";
import { cls } from "../util";
import { useApp } from "../store";

export function AspectIcon({ w, h, active, size = 18 }: { w: number; h: number; active?: boolean; size?: number }) {
  const s = Math.max(w, h);
  const bw = (w / s) * size, bh = (h / s) * size;
  return (
    <span className="inline-flex items-center justify-center" style={{ width: size + 2, height: size + 2 }}>
      <span
        className={cls("rounded-[3px] border-[1.5px] transition-colors", active ? "border-accent bg-accent/15" : "border-muted/70")}
        style={{ width: bw, height: bh }}
      />
    </span>
  );
}

export function Toggle({ on, onChange, disabled }: { on: boolean; onChange: (v: boolean) => void; disabled?: boolean }) {
  return (
    <button
      type="button" role="switch" aria-checked={on} disabled={disabled}
      onClick={() => onChange(!on)}
      className={cls("relative h-5 w-9 rounded-full transition-colors shrink-0 disabled:opacity-40", on ? "bg-accent" : "bg-line")}
    >
      <span className={cls("absolute top-0.5 h-4 w-4 rounded-full bg-white shadow transition-transform", on ? "translate-x-[18px]" : "translate-x-0.5")} />
    </button>
  );
}

export function Modal({ open, onClose, title, children, width = 520, footer }: {
  open: boolean; onClose: () => void; title: ReactNode; children: ReactNode; width?: number; footer?: ReactNode;
}) {
  useEffect(() => {
    if (!open) return;
    const f = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", f);
    return () => window.removeEventListener("keydown", f);
  }, [open, onClose]);
  if (!open) return null;
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/55 backdrop-blur-[2px] animate-fadein" onMouseDown={onClose}>
      <div className="card shadow-2xl max-h-[88vh] flex flex-col" style={{ width }} onMouseDown={(e) => e.stopPropagation()}>
        <div className="flex items-center justify-between px-5 h-12 border-b border-line">
          <div className="font-medium">{title}</div>
          <button className="icon-btn" onClick={onClose} aria-label="close"><X size={16} /></button>
        </div>
        <div className="p-5 overflow-auto">{children}</div>
        {footer && <div className="flex justify-end gap-2 px-5 py-3 border-t border-line">{footer}</div>}
      </div>
    </div>
  );
}

export function Confirm({ open, title, body, onCancel, onConfirm, danger, confirmText }: {
  open: boolean; title: string; body: ReactNode; onCancel: () => void; onConfirm: () => void; danger?: boolean; confirmText?: string;
}) {
  const { t } = useApp();
  return (
    <Modal open={open} onClose={onCancel} title={title} width={440}
      footer={<>
        <button className="btn" onClick={onCancel}>{t("c.cancel")}</button>
        <button className={danger ? "btn-danger" : "btn-primary"} onClick={onConfirm} autoFocus>{confirmText ?? t("c.confirm")}</button>
      </>}>
      <div className="text-muted leading-relaxed">{body}</div>
    </Modal>
  );
}

export function Toasts() {
  const { toasts } = useApp();
  return (
    <div className="fixed bottom-5 left-1/2 -translate-x-1/2 z-[60] flex flex-col gap-2 items-center pointer-events-none">
      {toasts.map((x) => (
        <div key={x.id} className={cls("animate-fadein card px-4 py-2.5 shadow-xl text-[13px] flex items-center gap-2",
          x.kind === "err" && "border-bad/40")}>
          <span className={cls("h-1.5 w-1.5 rounded-full", x.kind === "err" ? "bg-bad" : x.kind === "info" ? "bg-accent" : "bg-ok")} />
          {x.text}
        </div>
      ))}
    </div>
  );
}

export function Meter({ value, max, tone = "accent", className }: { value: number | null | undefined; max: number | null | undefined; tone?: string; className?: string }) {
  const pct = value != null && max ? Math.max(0, Math.min(100, (value / max) * 100)) : 0;
  const color = tone === "warn" ? "bg-warn" : tone === "bad" ? "bg-bad" : tone === "ok" ? "bg-ok" : "bg-accent";
  return (
    <div className={cls("h-1.5 rounded-full bg-line/70 overflow-hidden", className)}>
      <div className={cls("h-full rounded-full transition-[width] duration-500", color)} style={{ width: `${pct}%` }} />
    </div>
  );
}

export function Indeterminate({ className }: { className?: string }) {
  return (
    <div className={cls("h-1.5 rounded-full bg-line/70 overflow-hidden relative", className)}>
      <div className="absolute inset-y-0 w-1/3 rounded-full bg-accent/80 animate-indet" />
    </div>
  );
}

export function PageHeader({ title, children, sub }: { title: string; children?: ReactNode; sub?: ReactNode }) {
  return (
    <div className="flex items-center justify-between gap-4 px-6 h-14 border-b border-line shrink-0">
      <div className="flex items-baseline gap-3 min-w-0">
        <h1 className="text-[15px] font-semibold tracking-tight whitespace-nowrap">{title}</h1>
        {sub && <div className="text-muted text-[12.5px] truncate hidden lg:block">{sub}</div>}
      </div>
      <div className="flex items-center gap-2">{children}</div>
    </div>
  );
}

export function Empty({ icon, title, body, children }: { icon: ReactNode; title: string; body?: string; children?: ReactNode }) {
  return (
    <div className="flex flex-col items-center justify-center text-center py-20 px-6 animate-fadein">
      <div className="h-12 w-12 rounded-2xl bg-raised border border-line flex items-center justify-center text-muted mb-4">{icon}</div>
      <div className="font-medium">{title}</div>
      {body && <div className="text-muted mt-1 max-w-sm leading-relaxed">{body}</div>}
      {children && <div className="mt-4">{children}</div>}
    </div>
  );
}

export function Sparkline({ data, max, height = 40, className }: { data: (number | null)[]; max?: number; height?: number; className?: string }) {
  const vals = data.map((v) => (v == null ? null : v));
  const m = max ?? Math.max(1, ...vals.filter((v): v is number => v != null));
  const n = Math.max(vals.length, 2);
  const pts = vals.map((v, i) => (v == null ? null : [(i / (n - 1)) * 100, height - (v / m) * (height - 2) - 1] as const));
  const line = pts.filter(Boolean).map((p, i) => `${i ? "L" : "M"}${p![0].toFixed(2)},${p![1].toFixed(2)}`).join(" ");
  const first = pts.find(Boolean), last = [...pts].reverse().find(Boolean);
  const area = line && first && last ? `${line} L${last[0]},${height} L${first[0]},${height} Z` : "";
  return (
    <svg viewBox={`0 0 100 ${height}`} preserveAspectRatio="none" className={cls("w-full", className)} style={{ height }}>
      {area && <path d={area} fill="rgb(var(--accent) / 0.12)" />}
      {line && <path d={line} fill="none" stroke="rgb(var(--accent))" strokeWidth={1.4} vectorEffect="non-scaling-stroke" />}
    </svg>
  );
}

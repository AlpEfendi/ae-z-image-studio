import type { Lang } from "./i18n";

export const cls = (...a: (string | false | null | undefined)[]) => a.filter(Boolean).join(" ");

export function fmtSecs(s: number | null | undefined, lang: Lang = "tr"): string {
  if (s === null || s === undefined || Number.isNaN(s)) return "N/A";
  const u = lang === "tr" ? "sn" : "s";
  if (s < 60) return `${s < 10 ? s.toFixed(1) : Math.round(s)} ${u}`;
  const m = Math.floor(s / 60);
  const r = Math.round(s % 60);
  return lang === "tr" ? `${m} dk ${r} sn` : `${m}m ${r}s`;
}

export function fmtBytes(b: number | null | undefined): string {
  if (!b && b !== 0) return "N/A";
  if (b < 1024) return `${b} B`;
  if (b < 1048576) return `${(b / 1024).toFixed(0)} KB`;
  if (b < 1073741824) return `${(b / 1048576).toFixed(1)} MB`;
  return `${(b / 1073741824).toFixed(2)} GB`;
}

export function fmtMiB(v: number | null | undefined): string {
  if (v === null || v === undefined) return "N/A";
  return v >= 1024 ? `${(v / 1024).toFixed(1)} GB` : `${Math.round(v)} MB`;
}

export function fmtDate(ts: number | null | undefined, lang: Lang = "tr"): string {
  if (!ts) return "N/A";
  return new Date(ts * 1000).toLocaleString(lang === "tr" ? "tr-TR" : "en-GB", {
    day: "2-digit", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit",
  });
}

export const na = (v: unknown, suffix = "") => (v === null || v === undefined || v === "" ? "N/A" : `${v}${suffix}`);

export async function copyText(s: string): Promise<boolean> {
  try {
    await navigator.clipboard.writeText(s);
    return true;
  } catch {
    const ta = document.createElement("textarea");
    ta.value = s;
    document.body.appendChild(ta);
    ta.select();
    const ok = document.execCommand("copy");
    ta.remove();
    return ok;
  }
}

export async function copyImage(url: string): Promise<boolean> {
  try {
    const blob = await (await fetch(url)).blob();
    const png = blob.type === "image/png" ? blob : blob;
    await navigator.clipboard.write([new ClipboardItem({ "image/png": png })]);
    return true;
  } catch {
    return false;
  }
}

export const RATIOS: [string, number, number][] = [
  ["1:1", 1, 1], ["9:16", 9, 16], ["16:9", 16, 9], ["4:5", 4, 5], ["5:4", 5, 4],
  ["2:3", 2, 3], ["3:2", 3, 2], ["3:4", 3, 4], ["4:3", 4, 3],
];

export const snap16 = (v: number) => Math.max(256, Math.min(2048, Math.round(v / 16) * 16));
export const validSize = (v: number) => Number.isInteger(v) && v >= 256 && v <= 2048 && v % 16 === 0;

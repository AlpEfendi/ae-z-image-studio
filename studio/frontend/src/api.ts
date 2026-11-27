export type Analytics = {
  total_s?: number | null; generate_total_s?: number | null; text_encode_s?: number | null; sampling_s?: number | null;
  vae_decode_s?: number | null; vram_peak_mib?: number | null; vram_before_mib?: number | null;
  ram_free_min_mib?: number | null; vae_tile?: number[] | null; vae_tiling_fallback?: boolean | null;
  vae_quality_drop?: boolean | null; cuda?: boolean | null; cudnn_used?: boolean | null;
  copy_overlap_used?: boolean | null; overlap_fallback_tensors?: number | null;
  engine_env?: Record<string, string> | null; pixel_sha256?: string | null;
};

export type ImageItem = {
  id: number; title: string; folder_name: string; prompt: string; width: number; height: number; ratio: string;
  seed: number; vae_mode: string; seconds: number | null; created_at: number; file_size: number; favorite: boolean;
  model: string; source: string; steps: number | null; cfg: number | null; sampler: string; scheduler: string;
  analytics: Analytics;
};

export type Live = {
  stage: string; step: number; steps: number; step_rate_s: number | null; vae_tile: number[] | null;
  times: Record<string, number>; elapsed_s: number; remaining_s: number | null; estimate: Estimate | null;
  waiting_external: boolean; cancelling: boolean; output_folder: string | null;
};

export type JobParams = {
  prompt: string; width: number; height: number; seed: number; seed_mode: string; vae_mode: string; overlap: boolean;
  name: string;
};

export type Job = {
  id: number; batch_id: string; kind: string; status: "pending" | "running" | "done" | "failed" | "cancelled";
  position: number; created_at: number; started_at: number | null; finished_at: number | null; seconds: number | null;
  output_folder: string | null; image_id: number | null; params: JobParams;
  error: { code: string; detail?: string; exit_code?: number; stdout_tail?: string[]; log_tail?: string[];
           engine_exited?: boolean; vram_used_after_mib?: number | null } | null;
  live?: Live | null;
};

export type Estimate = {
  seconds: number | null; method: string; runs: number; total_runs: number; confidence: string; sizes?: number;
};

export type Settings = {
  language: "tr" | "en"; theme: "dark" | "light"; default_aspect: string; default_width: number; default_height: number;
  default_seed_mode: "random" | "fixed"; default_vae_mode: string; profile: string; output_dir: string;
  models_dir: string; bin_dir: string; thumbnail_size: number; jpeg_quality: number; webp_quality: number;
  monitor_interval_s: number; port: number; engine_no_throttle: boolean; open_browser: boolean; app_window: boolean; export_dir: string;
};

export type Gpu = {
  name: string; driver: string; util_pct: number | null; vram_total_mib: number | null; vram_used_mib: number | null;
  vram_free_mib: number | null; temp_c: number | null; power_w: number | null; power_limit_w: number | null;
  clock_sm_mhz: number | null;
};
export type Sys = {
  cpu_pct: number | null; cpu_count: number; ram_total_mib: number; ram_used_mib: number; ram_free_mib: number;
  ram_pct: number; disk_total_gb: number | null; disk_free_gb: number | null;
};
export type Sample = { t: number; gpu: Gpu | null; sys: Sys };

export type Status = {
  app: string; version: string;
  engine: { bin_dir: string; engine_package: string | null; sd_cli: boolean; sd_server: boolean; packages: Record<string, string> | null };
  models: Record<string, { file: string; present: boolean; size_bytes: number | null }>;
  model_list: { id: string; name: string; ready: boolean }[];
  gpu: Gpu | null; queue: Record<string, number>; paused: boolean; generate_script: boolean; project_root: string;
};

export type Preset = { ratio: string; width: number; height: number; tested: boolean; tested_runs: number };
export type Presets = { tiers: Record<string, Preset[]>; tested: Record<string, { runs: number; best_s: number | null }> };

export type PromptItem = {
  id: number; title: string; text: string; category: string; favorite: number; builtin: number;
  created_at: number; updated_at: number;
};

export type Snapshot = { version: number; current: Job | null; counts: Record<string, number>; paused: boolean };

export class ApiError extends Error {
  code: string;
  detail: unknown;
  constructor(code: string, detail: unknown) {
    super(code);
    this.code = code;
    this.detail = detail;
  }
}

async function req<T>(method: string, url: string, body?: unknown): Promise<T> {
  const r = await fetch(url, {
    method,
    headers: body !== undefined ? { "Content-Type": "application/json" } : undefined,
    body: body !== undefined ? JSON.stringify(body) : undefined,
  });
  if (!r.ok) {
    let d: any = null;
    try { d = await r.json(); } catch { /* not json */ }
    const code = d?.detail?.error || d?.error || `http_${r.status}`;
    throw new ApiError(code, d?.detail ?? d);
  }
  const ct = r.headers.get("content-type") || "";
  return (ct.includes("json") ? r.json() : (r.text() as unknown)) as Promise<T>;
}

export const api = {
  get: <T,>(u: string) => req<T>("GET", u),
  post: <T,>(u: string, b: unknown = {}) => req<T>("POST", u, b),
  put: <T,>(u: string, b: unknown) => req<T>("PUT", u, b),
  patch: <T,>(u: string, b: unknown) => req<T>("PATCH", u, b),
  del: <T,>(u: string) => req<T>("DELETE", u),
};

export const imgUrl = (id: number) => `/api/images/${id}/file`;
export const thumbUrl = (id: number) => `/api/images/${id}/thumb`;

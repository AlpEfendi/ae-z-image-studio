import { CheckCircle2, ExternalLink, XCircle } from "lucide-react";
import { useApp } from "../store";
import { api } from "../api";
import { fmtBytes } from "../util";
import { PageHeader } from "../components/ui";
import { Logo } from "../components/Shell";

export default function About() {
  const { t, status } = useApp();
  return (
    <div className="flex flex-col h-full min-h-0">
      <PageHeader title={t("ab.title")} />
      <div className="flex-1 overflow-auto p-6">
        <div className="max-w-[760px] mx-auto space-y-5">
          <div className="card p-6 flex gap-4">
            <Logo />
            <div>
              <div className="font-semibold text-[15px]">AE Z-Image Studio <span className="text-faint font-normal text-[12.5px]">v{status?.version}</span></div>
              <div className="text-faint text-[12px]">{t("app.subtitle")}</div>
              <p className="text-muted mt-3 leading-relaxed">{t("ab.body")}</p>
              <div className="flex flex-wrap gap-2 mt-4">
                <button className="btn h-8" onClick={() => api.post("/api/open_link", { which: "repo" })}><ExternalLink size={14} />github.com/AlpEfendi/ae-z-image-studio</button>
                <button className="btn h-8" onClick={() => api.post("/api/open_link", { which: "upstream" })}><ExternalLink size={14} />{t("ab.upstream")}</button>
              </div>
            </div>
          </div>
          <div className="card p-5">
            <div className="label mb-3">{t("ab.models")}</div>
            {status && Object.entries(status.models).map(([k, m]) => (
              <div key={k} className="kv border-b border-line/60 last:border-0">
                <span className="flex items-center gap-2">{m.present ? <CheckCircle2 size={14} className="text-ok" /> : <XCircle size={14} className="text-bad" />}{m.file}</span>
                <span className="text-muted">{m.present ? fmtBytes(m.size_bytes) : t("ab.missing")}</span>
              </div>
            ))}
          </div>
          <div className="card p-5">
            <div className="label mb-3">{t("ab.engine")}</div>
            <div className="kv"><span>sd-cli.exe</span><span>{status?.engine.sd_cli ? t("ab.present") : t("ab.missing")}</span></div>
            <div className="kv"><span>sd-server.exe</span><span>{status?.engine.sd_server ? t("ab.present") : t("ab.missing")}</span></div>
            <div className="kv"><span>{t("ab.version")}</span><span className="text-muted">{status?.engine.engine_package ?? "N/A"}</span></div>
            <div className="kv"><span>generate.py</span><span>{status?.generate_script ? t("ab.present") : t("ab.missing")}</span></div>
          </div>
          <div className="card p-5">
            <div className="label mb-2">{t("ab.privacy")}</div>
            <p className="text-muted leading-relaxed">{t("ab.privacy_b")}</p>
          </div>
          <div className="card p-5">
            <div className="label mb-2">{t("ab.limits")}</div>
            <ul className="text-muted leading-relaxed list-disc pl-5 space-y-1">
              <li>{t("ab.l1")}</li><li>{t("ab.l2")}</li><li>{t("ab.l3")}</li>
            </ul>
          </div>
        </div>
      </div>
    </div>
  );
}

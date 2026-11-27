import { Component, lazy, Suspense, type ReactNode } from "react";
import { AppProvider, useApp } from "./store";
import { SideNav, TopBar } from "./components/Shell";
import { Toasts } from "./components/ui";
import Generate from "./pages/Generate";

const Gallery = lazy(() => import("./pages/Gallery"));
const Queue = lazy(() => import("./pages/Queue"));
const Prompts = lazy(() => import("./pages/Prompts"));
const System = lazy(() => import("./pages/System"));
const Benchmark = lazy(() => import("./pages/Benchmark"));
const Settings = lazy(() => import("./pages/Settings"));
const About = lazy(() => import("./pages/About"));

function Body() {
  const { page, settings, online, t } = useApp();
  if (!settings) {
    return (
      <div className="h-full flex items-center justify-center text-muted">
        {online ? t("c.loading") : t("err.offline")}
      </div>
    );
  }
  return (
    <div className="h-full flex flex-col">
      <TopBar />
      <div className="flex flex-1 min-h-0">
        <SideNav />
        <div className="flex-1 min-w-0 min-h-0">
          <Suspense fallback={null}>
            {page === "generate" && <Generate />}
            {page === "gallery" && <Gallery />}
            {page === "favorites" && <Gallery favoritesOnly />}
            {page === "queue" && <Queue />}
            {page === "prompts" && <Prompts />}
            {page === "system" && <System />}
            {page === "benchmark" && <Benchmark />}
            {page === "settings" && <Settings />}
            {page === "about" && <About />}
          </Suspense>
        </div>
      </div>
      <Toasts />
    </div>
  );
}

class Boundary extends Component<{ children: ReactNode }, { err: string | null }> {
  state = { err: null as string | null };
  static getDerivedStateFromError(e: Error) { return { err: String(e?.message ?? e) }; }
  componentDidCatch(e: Error) { console.error("Z-Image Studio UI error:", e); }
  render() {
    if (!this.state.err) return this.props.children;
    return (
      <div className="h-full flex flex-col items-center justify-center gap-3 text-center p-8">
        <div className="font-medium">Arayüz hatası / UI error</div>
        <div className="text-muted text-[12px] max-w-lg break-all">{this.state.err}</div>
        <button className="btn" onClick={() => location.reload()}>Yeniden yükle / Reload</button>
      </div>
    );
  }
}

export default function App() {
  return <Boundary><AppProvider><Body /></AppProvider></Boundary>;
}

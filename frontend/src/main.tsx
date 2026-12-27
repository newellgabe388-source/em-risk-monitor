import { ChevronDown, Menu as MenuIcon, Moon, Sun } from "lucide-react";
import { Component, type ComponentType, lazy, type ReactNode, StrictMode, Suspense, useEffect, useRef, useState } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter, Link, NavLink, Route, Routes, useLocation, useParams } from "react-router-dom";
import { type Market, type Overview as Data, useApi } from "./api";
import { HoldingsProvider } from "./holdings";
import "./index.css";
import { LiveProvider, UpdateDetails, useLive, useStatus } from "./live";
import Methodology from "./Methodology";
import Overview from "./Overview";
import { Bands, day, Failure, Loading, Notice, Score, split } from "./ui";
import { useWeights, WeightsProvider } from "./weights";

const RELOAD = "page-reload";

/** After a rebuild the old page files are gone. Reload once so the browser picks up the new ones. */
function page<T extends { default: ComponentType<any> }>(load: () => Promise<T>) {
  return lazy(async () => {
    try {
      const loaded = await load();
      try { sessionStorage.removeItem(RELOAD); } catch { /* private mode */ }
      return loaded;
    } catch (error) {
      try {
        if (!sessionStorage.getItem(RELOAD)) {
          sessionStorage.setItem(RELOAD, "1");
          location.reload();
          return await new Promise<T>(() => {});
        }
      } catch { /* private mode */ }
      throw error;
    }
  });
}

const Country = page(() => import("./Country"));
const Report = page(() => import("./Report"));
const Equity = page(() => import("./Equity"));
const Compare = page(() => import("./Compare"));
const Portfolio = page(() => import("./Portfolio"));
const Scenarios = page(() => import("./Scenarios"));
// A fresh page per country, so one country's selections never show under another's name.
const CountryPage = ({ markets }: { markets: Market[] }) => <Country key={useParams().iso3} markets={markets} />;
const ReportPage = () => <Report key={useParams().iso3} />;

/** Shows a message instead of a blank page if a component crashes. */
class ErrorBoundary extends Component<{ children: ReactNode }, { failed: boolean }> {
  state = { failed: false };
  static getDerivedStateFromError() { return { failed: true }; }
  render() {
    return this.state.failed
      ? <div role="alert" className="p-10 text-center">Something went wrong on this page. <a className="link" href={location.href}>Reload this page</a></div>
      : this.props.children;
  }
}

const Banner = ({ children }: { children: ReactNode }) => <Notice className="mb-4" role="status">{children}</Notice>;

/** A button that opens a panel. A click elsewhere, Escape, tabbing away or opening a page closes it. */
function Menu({ label, name, className, panel, children }:
  { label: ReactNode; name?: string; className: string; panel: string; children: ReactNode }) {
  const [open, setOpen] = useState(false);
  const box = useRef<HTMLDivElement>(null), button = useRef<HTMLButtonElement>(null);
  const { key } = useLocation();
  useEffect(() => setOpen(false), [key]);
  useEffect(() => {
    if (!open) return;
    const leave = (e: Event) => { if (!box.current?.contains(e.target as Node)) setOpen(false); };
    const escape = (e: KeyboardEvent) => { if (e.key === "Escape") { setOpen(false); button.current?.focus(); } };
    document.addEventListener("pointerdown", leave);
    document.addEventListener("focusin", leave);
    document.addEventListener("keydown", escape);
    return () => {
      document.removeEventListener("pointerdown", leave);
      document.removeEventListener("focusin", leave);
      document.removeEventListener("keydown", escape);
    };
  }, [open]);
  return <div ref={box} className="relative flex">
    <button ref={button} type="button" aria-expanded={open} aria-label={name} onClick={() => setOpen(!open)} className={`cursor-pointer ${className}`}>{label}</button>
    {open && <div className={`absolute top-full z-40 rounded-[10px] border border-line bg-panel p-2 shadow-[0_12px_32px_rgb(10_20_40/0.18)] ${panel}`}>{children}</div>}
  </div>;
}

const PAGES = [["/equity", "Equity markets"], ["/compare", "Compare"], ["/portfolio", "Portfolio"], ["/scenarios", "Scenarios"], ["/methodology", "Methodology"]];

function Markets({ data }: { data: Data }) {
  const list = (rows: Market[]) => <ul>{rows.map((c) => <li key={c.iso3}>
    <NavLink to={`/country/${c.iso3}`} className={({ isActive }) => `flex items-center justify-between gap-6 rounded-md px-3 py-1.5 text-sm hover:bg-raised ${isActive ? "font-semibold" : ""}`}>
      {c.name}<Score value={c.score} className="text-note" /></NavLink></li>)}</ul>;
  const [emerging, others] = split(data.countries);
  return <>{list(emerging)}{others.length > 0 && <>
    <p className="mt-1.5 border-t border-line px-3 pt-2.5 pb-1 text-note text-muted">Not on the {data.classification.short} emerging list</p>{list(others)}</>}</>;
}

function Header({ data, updated, warning }: { data?: Data; updated?: string; warning: boolean }) {
  const { pathname } = useLocation();
  const status = useStatus(updated, warning);
  const [dark, setDark] = useState(document.documentElement.dataset.theme === "dark");
  const flip = () => {
    if (dark) delete document.documentElement.dataset.theme; else document.documentElement.dataset.theme = "dark";
    try { localStorage.setItem("theme", dark ? "light" : "dark"); } catch { /* Storage may be disabled. */ }
    setDark(!dark);
  };
  const dot = <span aria-hidden className={`size-2 rounded-full ${status.problem ? "bg-warn" : "bg-accent"}`} />;
  const tab = (active: boolean) => `flex items-center gap-1 border-b-2 pt-0.5 text-sm font-medium ${active ? "border-accent text-ink" : "border-transparent text-muted hover:text-ink"}`;
  const row = ({ isActive }: { isActive: boolean }) => `block rounded-md px-3 py-2 text-[15px] hover:bg-raised ${isActive ? "bg-raised font-semibold" : ""}`;
  return (
    <header className="border-b border-line bg-panel print:hidden">
      <div className="shell flex h-15 items-stretch justify-between gap-4">
        <Link to="/" className="flex min-w-0 items-center gap-2.5 text-[17px] font-semibold tracking-[-0.015em]">
          <svg viewBox="0 0 24 24" className="size-7.5 shrink-0" aria-hidden>
            <rect width="24" height="24" rx="5" fill="#14233a" /><rect x="4" y="14" width="3" height="5" rx="1" fill="#6f9fd6" />
            <rect x="8.4" y="11" width="3" height="8" rx="1" fill="#e3ad3f" /><rect x="12.8" y="8" width="3" height="11" rx="1" fill="#e8762f" />
            <rect x="17.2" y="5" width="3" height="14" rx="1" fill="#d43f52" />
          </svg>
          <span className="truncate"><span className="hidden sm:inline lg:hidden xl:inline">Emerging Markets</span><span className="sm:hidden lg:inline xl:hidden">EM</span> Risk Monitor</span>
        </Link>
        <nav aria-label="Main" className="hidden items-stretch gap-6 lg:flex">
          <NavLink to="/" end className={({ isActive }) => tab(isActive)}>Overview</NavLink>
          <Menu className={tab(pathname.startsWith("/country/"))} panel="-left-3 w-60" label={<>Countries<ChevronDown aria-hidden size={14} /></>}>
            {data ? <Markets data={data} /> : <Loading />}</Menu>
          {PAGES.map(([to, name]) => <NavLink key={to} to={to} className={({ isActive }) => tab(isActive)}>{name}</NavLink>)}
        </nav>
        <div className="flex items-center gap-1 sm:gap-2">
          <div className="hidden sm:flex"><Menu className="flex items-center gap-2 rounded-md px-2 py-1.5 text-note whitespace-nowrap text-muted hover:bg-raised hover:text-ink" panel="right-0 w-72"
            label={<>{dot}{status.label}</>}><UpdateDetails updated={updated} /></Menu></div>
          <button type="button" onClick={flip} aria-label={dark ? "Use light theme" : "Use dark theme"} title={dark ? "Use light theme" : "Use dark theme"}
            className="cursor-pointer rounded-md p-2 text-muted hover:bg-raised hover:text-ink">{dark ? <Sun size={17} /> : <Moon size={17} />}</button>
          <div className="flex lg:hidden"><Menu name="Menu" className="rounded-md p-2 text-ink hover:bg-raised" panel="right-0 w-72" label={<MenuIcon size={20} />}>
            <nav aria-label="Main">
              <NavLink to="/" end className={row}>Overview</NavLink>
              {PAGES.map(([to, name]) => <NavLink key={to} to={to} className={row}>{name}</NavLink>)}
              <p className="mt-2 border-t border-line px-3 pt-3 pb-1 text-note text-muted">Countries, highest risk first</p>
              {data && <Markets data={data} />}
            </nav>
            <details className="mt-2 border-t border-line pt-2 sm:hidden"><summary className="flex items-center gap-2 px-3 py-1.5 text-note text-muted">{dot}{status.label}</summary><UpdateDetails updated={updated} /></details>
          </Menu></div>
        </div>
      </div>
    </header>
  );
}

function App() {
  const { weights, setWeights, setList } = useWeights();
  const { data, error, retry } = useApi<Data>("/api/overview");
  // A list saved in this browser may have been removed from the configuration since.
  useEffect(() => { if (error === "Unknown classification") setList(null); }, [error, setList]);
  const { offline, health } = useLive();
  const { pathname, hash } = useLocation();
  // Braces matter: scrollTo can return a promise, which React would mistake for a cleanup function.
  useEffect(() => { if (!hash) window.scrollTo(0, 0); }, [pathname, hash]);
  // Names the browser tab, the printed file and what a screen reader announces.
  const [, section, iso3, report] = pathname.split("/");
  const page = section === "country" ? `${data?.countries.find((c) => c.iso3 === iso3)?.name ?? iso3}${report ? " risk report" : ""}`
    : PAGES.find(([to]) => to === `/${section}`)?.[1] ?? (section ? "Page not found" : "Overview");
  useEffect(() => { document.title = `${page} | Emerging Markets Risk Monitor`; }, [page]);
  const scoring = data?.sources.filter((s) => s.affects_scores) ?? [];
  const trouble = scoring.filter((s) => s.status !== "ok");
  const old = (data?.refresh.days ?? 0) > 14;
  const updated = scoring.flatMap((s) => s.last_success ?? []).sort().at(-1);
  return (
    <Bands value={data?.bands ?? []}><HoldingsProvider markets={data?.countries.filter((c) => c.included).map((c) => c.iso3) ?? []}>
      <div className="flex min-h-screen flex-col">
        <a href="#main" className="sr-only focus:not-sr-only focus:absolute focus:z-50 focus:bg-panel focus:p-3">Skip to content</a>
        <Header data={data} updated={updated} warning={!!trouble.length || !!error || old} />
        <main id="main" className="shell flex-1 py-6 sm:py-9 print:pt-0 print:pb-4">
          {offline && <Banner>Connection lost. Figures may be out of date. This page reconnects by itself.</Banner>}
          {health?.refresh_failed && <Banner>The last automatic download failed. The most recent earlier figures are shown.</Banner>}
          {data?.demo && <Banner><strong>Demonstration data.</strong> These numbers are synthetic and say nothing about any real country.</Banner>}
          {old && <Banner>The data was last downloaded {data!.refresh.days} days ago, on {day(data!.refresh.date)}. Treat scores as historical.</Banner>}
          {trouble.length > 0 && <Banner>The last download was incomplete for {trouble.map((s) => s.source).join(", ")}. Earlier figures are shown where available. <Link className="link" to="/#data">See data status</Link></Banner>}
          {weights && <Banner>These scores use your own factor weights. <button className="link cursor-pointer" onClick={() => setWeights(null)}>Restore the defaults</button></Banner>}
          <Suspense fallback={<Loading />}>
            <Routes>
              <Route path="/" element={error ? <Failure message={error} retry={retry} /> : data ? <Overview data={data} /> : <Loading />} />
              <Route path="/country/:iso3" element={<CountryPage markets={data?.countries ?? []} />} />
              <Route path="/country/:iso3/report" element={<ReportPage />} />
              <Route path="/equity" element={<Equity />} />
              <Route path="/compare" element={<Compare />} />
              <Route path="/portfolio" element={<Portfolio />} />
              <Route path="/scenarios" element={<Scenarios />} />
              <Route path="/methodology" element={<Methodology />} />
              <Route path="*" element={<div className="py-16 text-center"><h1 className="page-title mb-3">Page not found</h1><Link className="link" to="/">Go to the overview</Link></div>} />
            </Routes>
          </Suspense>
        </main>
        {/* A printed report ends with its own version of this. */}
        <footer className={`border-t border-line bg-panel ${report ? "print:hidden" : ""}`}>
          <div className="shell grid gap-x-12 gap-y-3 py-7 text-note leading-relaxed text-muted md:grid-cols-2 print:break-inside-avoid print:py-2 print:leading-snug">
            <p>Independent educational research. It is not affiliated with any institution, and nothing here is investment advice, a credit rating or a forecast.</p>
            <p>Public data from the World Bank, IMF, BIS and ECB, the US Securities and Exchange Commission and Treasury, Taiwan's central bank, statistics bureau, finance ministry and stock exchange, the Caldara–Iacoviello Geopolitical Risk Index and GDELT: <Link className="link" to="/methodology#credits">credits and licences</Link>. Map boundaries are from Natural Earth and imply no view on the status of any territory.</p>
          </div>
        </footer>
      </div>
    </HoldingsProvider></Bands>
  );
}

createRoot(document.getElementById("root")!).render(
  <StrictMode><ErrorBoundary><BrowserRouter><LiveProvider><WeightsProvider><App /></WeightsProvider></LiveProvider></BrowserRouter></ErrorBoundary></StrictMode>);

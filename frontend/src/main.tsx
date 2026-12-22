import { Component, lazy, type ReactNode, StrictMode, Suspense, useEffect } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter, Link, NavLink, Route, Routes, useLocation, useParams } from "react-router-dom";
import { type Overview as Data, useApi } from "./api";
import "./index.css";
import Methodology from "./Methodology";
import Overview from "./Overview";
import { day, Loading } from "./ui";
import { useWeights, WeightsProvider } from "./weights";

const Country = lazy(() => import("./Country"));
const Report = lazy(() => import("./Report"));
const Compare = lazy(() => import("./Compare"));
const Portfolio = lazy(() => import("./Portfolio"));
const Scenarios = lazy(() => import("./Scenarios"));
// A fresh page per country, so one country's selections never show under another's name.
const CountryPage = () => <Country key={useParams().iso3} />;
const ReportPage = () => <Report key={useParams().iso3} />;

/** Shows a message instead of a blank page if a component crashes. */
class ErrorBoundary extends Component<{ children: ReactNode }, { failed: boolean }> {
  state = { failed: false };
  static getDerivedStateFromError() { return { failed: true }; }
  render() {
    return this.state.failed
      ? <div role="alert" className="p-10 text-center">Something went wrong on this page. <a className="link" href="/">Reload the overview</a></div>
      : this.props.children;
  }
}

function Banner({ children }: { children: ReactNode }) {
  return <div role="status" className="mb-4 rounded border border-warn/60 bg-warn/10 px-4 py-2 text-sm">⚠ {children}</div>;
}

function App() {
  const { weights, setWeights } = useWeights();
  const { data } = useApi<Data>("/api/overview");
  const { pathname } = useLocation();
  // Braces matter: scrollTo can return a promise, which React would mistake for a cleanup function.
  useEffect(() => { window.scrollTo(0, 0); }, [pathname]);
  // Names the browser tab, the printed file and what a screen reader announces.
  const [, section, iso3, report] = pathname.split("/");
  const page = section === "country" ? `${data?.countries.find((c) => c.iso3 === iso3)?.name ?? iso3}${report ? " risk report" : ""}`
    : section ? section[0].toUpperCase() + section.slice(1) : "Overview";
  useEffect(() => { document.title = `${page} | Emerging Markets Risk Monitor`; }, [page]);
  const trouble = data?.sources.filter((s) => s.status !== "ok" && s.affects_scores) ?? [];
  return (
    <div className="mx-auto flex min-h-screen max-w-7xl flex-col px-4 sm:px-6">
      <header className="flex flex-wrap items-center justify-between gap-x-8 gap-y-2 border-b border-line py-4">
        <Link to="/" className="font-semibold">Emerging Markets Risk Monitor</Link>
        <nav className="flex flex-wrap gap-x-5 text-sm print:hidden">{[["/", "Overview"], ["/compare", "Compare"], ["/portfolio", "Portfolio"], ["/scenarios", "Scenarios"], ["/methodology", "Methodology"]].map(([to, name]) =>
          <NavLink key={to} to={to} end className={({ isActive }) => `border-b-2 py-1 ${isActive ? "border-accent" : "border-transparent text-muted hover:text-ink"}`}>{name}</NavLink>)}</nav>
        <span className="text-sm text-muted">{data ? `Scores as of ${day(data.as_of)}` : ""}</span>
      </header>
      <main className="flex-1 py-5">
        {data?.demo && <Banner><strong>Demonstration data.</strong> These numbers are synthetic and say nothing about any real country.</Banner>}
        {(data?.refresh.days ?? 0) > 14 && <Banner>The data was last downloaded {data!.refresh.days} days ago, on {day(data!.refresh.date)}. Run the refresh command, then reload.</Banner>}
        {trouble.length > 0 && <Banner>The last refresh was incomplete for {trouble.map((s) => s.source).join(", ")}. Earlier data is shown where available. See Data freshness on the overview.</Banner>}
        {weights && <Banner>You are viewing scores with your own weights. <button className="link cursor-pointer" onClick={() => setWeights(null)}>Restore defaults</button></Banner>}
        <Suspense fallback={<Loading />}>
          <Routes>
            <Route path="/" element={<Overview />} />
            <Route path="/country/:iso3" element={<CountryPage />} />
            <Route path="/country/:iso3/report" element={<ReportPage />} />
            <Route path="/compare" element={<Compare />} />
            <Route path="/portfolio" element={<Portfolio />} />
            <Route path="/scenarios" element={<Scenarios />} />
            <Route path="/methodology" element={<Methodology />} />
            <Route path="*" element={<div className="py-16 text-center"><h1 className="mb-2 text-xl font-semibold">Page not found</h1> <Link className="link" to="/">Go to the overview</Link></div>} />
          </Routes>
        </Suspense>
      </main>
      <footer className="border-t border-line py-4 text-xs text-muted">
        Independent educational project using public data from the World Bank, IMF, BIS, the Caldara-Iacoviello Geopolitical Risk Index and GDELT. Not investment advice, and not affiliated with any of them or with any investment institution. Map boundaries are from Natural Earth and imply no view on territorial status. This product uses the FRED® API but is not endorsed or certified by the Federal Reserve Bank of St. Louis.
      </footer>
    </div>
  );
}

createRoot(document.getElementById("root")!).render(
  <StrictMode><ErrorBoundary><BrowserRouter><WeightsProvider><App /></WeightsProvider></BrowserRouter></ErrorBoundary></StrictMode>);

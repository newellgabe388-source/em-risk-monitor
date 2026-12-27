import { useCallback, createContext, useContext, useEffect, useRef, useState, type ReactNode } from "react";
import { RefreshCw } from "lucide-react";
import { ago, timestamp } from "./ui";

interface Health {
  revision: string | null; live_revision: string; interval_hours: number; refreshing: boolean; next_refresh: string | null; refresh_failed: boolean;
  headlines_checked: string | null;
}

const Live = createContext<{
  health?: Health; revision: number; liveRevision: number; offline: boolean; busy: boolean; checked?: Date; check: () => void;
}>(null!);
export const useLive = () => useContext(Live);

/** One cheap status request per visible tab. A new database or scoring day invalidates open views. */
export function LiveProvider({ children }: { children: ReactNode }) {
  const [health, setHealth] = useState<Health>();
  const [checked, setChecked] = useState<Date>();
  const [revision, setRevision] = useState(0);
  const [liveRevision, setLiveRevision] = useState(0);
  const [offline, setOffline] = useState(false);
  const [busy, setBusy] = useState(false);
  // Undefined before the first check, null after losing the connection.
  const last = useRef<Health | null | undefined>(undefined);
  const pending = useRef<AbortController | null>(null);
  const check = useCallback(async (manual = false) => {
    // A tab opened in the background still needs an initial baseline for when it becomes visible.
    if (pending.current || (document.hidden && last.current !== undefined)) return;
    const request = new AbortController();
    pending.current = request;
    setBusy(true);
    const timer = setTimeout(() => request.abort(), 12000);
    try {
      const r = await fetch("/api/health", { cache: "no-store", signal: request.signal });
      if (!r.ok) throw new Error();
      const next: Health = await r.json();
      if (request.signal.aborted) return;
      const previous = last.current;
      if (manual || (previous !== undefined && next.revision !== previous?.revision)) setRevision((n) => n + 1);
      // A new headline changes the database, but should never trigger a burst of index requests.
      if (manual || (previous !== undefined && next.live_revision !== previous?.live_revision)) setLiveRevision((n) => n + 1);
      last.current = next;
      setHealth(next);
      setOffline(false);
      setChecked(new Date());
    } catch {
      if (pending.current === request) {
        last.current = null;
        setOffline(true);
      }
    } finally {
      clearTimeout(timer);
      if (pending.current === request) {
        pending.current = null;
        setBusy(false);
      }
    }
  }, []);
  useEffect(() => {
    const poll = () => { void check(); };
    poll();
    const t = setInterval(poll, 60000);
    document.addEventListener("visibilitychange", poll);
    window.addEventListener("online", poll);
    return () => {
      clearInterval(t);
      document.removeEventListener("visibilitychange", poll);
      window.removeEventListener("online", poll);
      pending.current?.abort();
      pending.current = null;
    };
  }, [check]);
  return <Live value={{ health, revision, liveRevision, offline, busy, checked, check: () => void check(true) }}>{children}</Live>;
}

/** The header's one-line status. `updated` is the last successful download of data that affects scores. */
export function useStatus(updated: string | undefined, warning: boolean) {
  const { health, offline } = useLive();
  const problem = offline || !!health?.refresh_failed || warning;
  return { problem, label: offline ? "Offline" : health?.refreshing ? "Updating now" : problem ? "Check data" : updated ? `Checked ${ago(updated)}` : "Loading" };
}

export function UpdateDetails({ updated }: { updated?: string }) {
  const { health, checked, busy, check } = useLive();
  const hours = health?.interval_hours;
  return <div className="space-y-3 p-2 text-note leading-relaxed text-muted">
    <div><p className="font-semibold text-ink">Score data</p>
      <p>Last successful download {timestamp(updated ?? null)}.</p>
      <p>{hours ? <>Every {hours === 1 ? "hour" : `${hours} hours`}{health.next_refresh && `, next ${timestamp(health.next_refresh)}`}.</> : health ? "Automatic downloads are off." : ""}</p></div>
    {health?.headlines_checked && <div><p className="font-semibold text-ink">Headlines</p><p>Checked {ago(health.headlines_checked)}.</p></div>}
    <div><p className="font-semibold text-ink">This page</p>
      <p>Checks the server every minute{checked && `, last at ${checked.toLocaleTimeString("en-US", { hour: "numeric", minute: "2-digit" })}`}. Check now reloads saved figures and requests fresh daily indexes and global data where available.</p></div>
    <button type="button" className="field inline-flex items-center gap-2 text-ink" onClick={check} disabled={busy}><RefreshCw aria-hidden size={14} className={busy ? "animate-spin" : ""} />Check now</button>
  </div>;
}

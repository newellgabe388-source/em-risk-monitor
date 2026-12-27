import { useState } from "react";
import { type AiBriefing, type BriefingData, type Fact, useApi } from "./api";
import { day, Loading, minus, Panel, Warning } from "./ui";
import { useWeights } from "./weights";

/** Facts arrive as plain text. This shows their dates and minus signs as the rest of the page does. Headlines stay as published. */
export const factText = (f: Fact) => f.kind === "news" ? f.text
  : minus(f.text.replace(/\d{4}-\d{2}-\d{2}/g, (iso) => day(iso)));

export function FactSource({ f }: { f: Fact }) {
  return <span className="text-note text-muted">{f.url ? <a className="link" href={f.url} target="_blank" rel="noreferrer">{f.source}</a> : f.source}{f.date && <>, <span className="whitespace-nowrap">{day(f.date)}</span></>}</span>;
}

/** AI sentences, each with the facts it rests on. `printed` shows fact numbers instead of expandable sources. */
export function BriefingText({ briefing, facts, printed }: { briefing: AiBriefing; facts: Fact[]; printed?: boolean }) {
  const byId = Object.fromEntries(facts.map((f) => [f.id, f]));
  return (
    <div>
      <div className={printed ? "" : "gap-10 lg:columns-2"}>{briefing.sections.map((s) => (
        <section key={s.id} className="mb-4 break-inside-avoid">
          <h3 className="text-sm font-semibold">{s.title}</h3>
          <ul className="mt-1 space-y-2">{s.items.map((item, k) => (
            <li key={k} className="max-w-prose text-sm">{item.text}{" "}
              {printed ? <span className="text-xs text-muted">[{item.facts.map((id, n) => <span key={id}>{n > 0 && ", "}<a className="link" href={`#${id}`}>{id}</a></span>)}]</span>
                : <details className="mt-0.5"><summary className="text-note text-muted">{item.facts.length === 1 ? "1 source" : `${item.facts.length} sources`}</summary>
                  <ul className="mt-1 space-y-1 border-l border-line pl-3">{item.facts.map((id) => byId[id] &&
                    <li key={id} className="text-xs">{factText(byId[id])} <FactSource f={byId[id]} /></li>)}</ul></details>}
            </li>))}</ul>
        </section>))}</div>
      <p className="mt-2 text-note text-muted">
        Written by {briefing.model} on {day(briefing.generated_at)} from this app's sourced facts only. Software checked that every sentence cites a fact and that its numbers match. It cannot check the reasoning, so read this as a draft.
        {briefing.removed.length > 0 && ` ${briefing.removed.length} sentence${briefing.removed.length > 1 ? "s" : ""} failed the check and ${briefing.removed.length > 1 ? "were" : "was"} removed.`}
      </p>
    </div>
  );
}

export default function Briefing({ iso3 }: { iso3: string }) {
  const { query } = useWeights();
  const path = `/api/countries/${iso3}/briefing`;
  const { data, error, retry } = useApi<BriefingData>(path);
  const [state, setState] = useState<{ busy?: boolean; error?: string }>({});
  const write = async () => {
    setState({ busy: true });
    try {
      const r = await fetch(query ? `${path}?${query}` : path, { method: "POST", headers: { "X-Requested-By": "em-risk-monitor" } });
      const body = await r.json().catch(() => null);
      if (!r.ok) throw new Error(typeof body?.detail === "string" ? body.detail : `The server answered ${r.status}.`);
      setState({});
      retry();
    } catch (e) {
      setState({ error: e instanceof TypeError ? "Cannot reach the server. Is it running?" : (e as Error).message });
    }
  };
  if (data && !data.briefing && (data.demo || !data.ai.available)) return null;
  return (
    <Panel title="AI briefing" note="An optional interpretation. It never changes a score or a number on this page.">
      {error ? <p className="text-sm text-muted">{error}</p> : !data ? <Loading />
        : data.briefing ? <BriefingText briefing={data.briefing} facts={data.facts} />
        : <div className="text-sm">
          <button type="button" className="primary disabled:opacity-60" disabled={state.busy} onClick={write}>{state.busy ? "Writing and checking…" : "Write a briefing"}</button>
          <p className="mt-2 max-w-prose text-muted">Sends {data.facts.length} public facts about {data.name} to Anthropic ({data.ai.model}), billed to your own account. Your portfolio weights are never sent.</p>
        </div>}
      {state.error && <div role="alert" className="mt-2"><Warning>{state.error}</Warning></div>}
    </Panel>
  );
}

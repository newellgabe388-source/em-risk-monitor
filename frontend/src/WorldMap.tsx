import { geoNaturalEarth1, geoPath } from "d3-geo";
import type { FeatureCollection, Geometry } from "geojson";
import { useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";
import { feature } from "topojson-client";
import type { GeometryCollection, Topology } from "topojson-specification";
import atlas from "world-atlas/countries-110m.json";
import type { Summary } from "./api";
import { BANDS, Band, bandColor, fmt, pct } from "./ui";

const W = 960, H = 440;

export default function WorldMap({ countries }: { countries: Summary[] }) {
  const navigate = useNavigate();
  const [active, setActive] = useState<Summary | null>(null);
  const shapes = useMemo(() => {
    const topo = atlas as unknown as Topology<{ countries: GeometryCollection<{ name: string }> }>;
    const all = feature(topo, topo.objects.countries) as FeatureCollection<Geometry, { name: string }>;
    all.features = all.features.filter((f) => f.id !== "010"); // Antarctica
    const path = geoPath(geoNaturalEarth1().fitSize([W, H], all));
    return all.features.map((f) => ({ id: String(f.id), d: path(f) ?? "" }));
  }, []);
  const byId = new Map(countries.map((c) => [c.iso_n3, c]));
  return (
    <div>
      <svg viewBox={`0 0 ${W} ${H}`} className="w-full" role="group" aria-label="World map of country risk scores">
        {shapes.map((s, k) => {
          const c = byId.get(s.id);
          if (!c) return <path key={k} d={s.d} fill="var(--color-land)" stroke="var(--color-panel)" strokeWidth={0.5} />;
          const open = () => navigate(`/country/${c.iso3}`);
          return (
            <path key={k} d={s.d} fill={bandColor(c.band)} stroke={active === c ? "var(--color-ink)" : "var(--color-panel)"}
              strokeWidth={active === c ? 1.5 : 0.5} className="cursor-pointer" role="link" tabIndex={0}
              aria-label={`${c.name}: ${c.score == null ? "not scored" : `score ${fmt(c.score)}, ${c.band}`}`}
              onClick={open} onKeyDown={(e) => { if (e.key === "Enter") open(); }}
              onMouseEnter={() => setActive(c)} onMouseLeave={() => setActive(null)}
              onFocus={() => setActive(c)} onBlur={() => setActive(null)} />);
        })}
      </svg>
      <div className="flex flex-wrap items-center justify-between gap-x-6 gap-y-2 text-sm">
        <ul className="flex flex-wrap gap-x-4 gap-y-1 text-muted">
          {BANDS.map((b) => <li key={b}><Band band={b} /></li>)}
          <li className="flex items-center gap-1.5"><span aria-hidden className="size-2.5 rounded-sm bg-land" />Not covered</li>
        </ul>
        <p className="min-h-5" aria-hidden>
          {active && <><strong className="font-semibold">{active.name}</strong> {fmt(active.score)} <span className="text-muted">· {pct(active.coverage)} coverage</span></>}
        </p>
      </div>
    </div>
  );
}

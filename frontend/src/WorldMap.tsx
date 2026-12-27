import { geoNaturalEarth1, geoPath } from "d3-geo";
import type { FeatureCollection, Geometry, MultiPoint } from "geojson";
import { useNavigate } from "react-router-dom";
import { feature } from "topojson-client";
import type { GeometryCollection, Topology } from "topojson-specification";
import atlas from "world-atlas/countries-110m.json";
import type { Market } from "./api";
import { Band, Change, fmt, useLevel } from "./ui";

const W = 960;
// Only the part of the world that holds the covered markets, so they are drawn as large as possible.
const frame: MultiPoint = { type: "MultiPoint", coordinates: [[-122, 15], [152, 0], [20, 72], [20, -48]] };
const path = geoPath(geoNaturalEarth1().rotate([-15, 0]).fitWidth(W, frame));
const H = Math.ceil(path.bounds(frame)[1][1]);
const topology = atlas as unknown as Topology<{ countries: GeometryCollection<{ name: string }> }>;
const shapes = (feature(topology, topology.objects.countries) as FeatureCollection<Geometry, { name: string }>).features
  .filter((f) => f.id !== "010").map((f) => ({ id: String(f.id), d: path(f) ?? "", center: path.centroid(f), small: path.area(f) < 120 }));
/** A covered market that is too small to see or to hit is drawn as a disc instead. */
const disc = ([x, y]: [number, number], r = 8) => `M${x - r} ${y}a${r} ${r} 0 1 0 ${2 * r} 0a${r} ${r} 0 1 0 ${-2 * r} 0`;

export default function WorldMap({ countries, list, active, setActive, annual }:
  { countries: Market[]; list: string; active: string | null; setActive: (iso3: string | null) => void; annual: boolean }) {
  const navigate = useNavigate();
  const level = useLevel();
  const byId = new Map(countries.map((c) => [c.iso_n3, c]));
  const scored = shapes.flatMap((s) => { const c = byId.get(s.id); return c ? [{ ...s, d: s.small ? disc(s.center) : s.d, c }] : []; });
  const current = scored.find((s) => s.c.iso3 === active);
  const change = annual ? current?.c.change_12m : current?.c.change_30d;
  const halo = { paintOrder: "stroke", stroke: "var(--color-sea)", strokeLinejoin: "round" } as const;
  return (
    <div className="relative">
      <svg viewBox={`0 0 ${W} ${H}`} className="block w-full rounded-md bg-sea" role="group" aria-label="Map of risk scores">
        {shapes.map((s) => !byId.has(s.id) &&
          <path key={s.id + s.d.length} d={s.d} fill="var(--color-land)" stroke="var(--color-sea)" strokeWidth={0.8} />)}
        {scored.map(({ id, d, c }) => {
          const open = () => navigate(`/country/${c.iso3}`);
          return <path key={id} d={d} role="link" tabIndex={0} aria-label={`${c.name}, risk score ${fmt(c.score)}, ${c.band ?? "not enough data"}`}
            className={`${level(c.score)} cursor-pointer fill-(--mark) outline-none`} stroke={active === c.iso3 ? "var(--color-ink)" : "var(--color-sea)"} strokeWidth={active === c.iso3 ? 2 : 0.8}
            onClick={open} onKeyDown={(e) => { if (e.key === "Enter") open(); }}
            onPointerEnter={(e) => { if (e.pointerType === "mouse") setActive(c.iso3); }} onPointerLeave={() => setActive(null)}
            onFocus={() => setActive(c.iso3)} onBlur={() => setActive(null)} />;
        })}
        <g aria-hidden className="pointer-events-none" fill="var(--color-ink)" textAnchor="middle">
          {scored.map(({ c, center: [x, y] }) => {
            const [dx, dy, px, py] = c.map_label;
            return <g key={c.iso3}>
              <text x={x + dx} y={y + dy} fontSize={18} strokeWidth={4} style={halo} className="hidden sm:block">
                <tspan fontWeight={500}>{c.name}</tspan><tspan x={x + dx} dy={19} fontWeight={700}>{fmt(c.score)}</tspan></text>
              <text x={x + px} y={y + py} fontSize={30} fontWeight={700} strokeWidth={8} style={halo} className="sm:hidden">{fmt(c.score, 0)}</text>
            </g>;
          })}
        </g>
      </svg>
      {current && <div role="status" className="pointer-events-none absolute z-10 hidden w-56 rounded-md border border-line bg-panel p-3 text-note shadow-[0_8px_24px_rgb(10_20_40/0.16)] sm:block"
        style={{ [current.center[0] > W * 0.6 ? "right" : "left"]: `${(current.center[0] > W * 0.6 ? 1 - current.center[0] / W : current.center[0] / W) * 100 + 6}%`,
          [current.center[1] > H / 2 ? "bottom" : "top"]: `${(current.center[1] > H / 2 ? 1 - current.center[1] / H : current.center[1] / H) * 100}%` }}>
        <p className="flex justify-between font-semibold"><span>{current.c.name}</span><span>{fmt(current.c.score)}{current.c.score != null && " / 100"}</span></p>
        <p className="mt-0.5 flex justify-between text-muted"><Band band={current.c.band} /></p>
        {!current.c.included && <p className="mt-0.5 text-muted">{current.c.class_name} on the {list} list, not ranked</p>}
        <dl className="mt-2 grid grid-cols-[1fr_auto] gap-x-3 border-t border-line pt-2 text-muted">
          <dt>{annual ? "12-month" : "30-day"} change</dt><dd><Change value={change ?? null} />{change != null && " points"}</dd>
          {current.c.main_factor && <><dt className="col-span-2 mt-1">Largest contributor</dt>
            <dd className="col-span-2 text-ink">{current.c.main_factor.name} · {fmt(current.c.main_factor.contribution)} points</dd></>}
        </dl>
      </div>}
    </div>
  );
}

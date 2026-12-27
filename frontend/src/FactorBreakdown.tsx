import type { CountryDetail, Num } from "./api";
import { fmt, Score } from "./ui";

export const factorWeight = (value: Num) => value == null ? "–"
  : value.toLocaleString("en-US", { style: "percent", maximumFractionDigits: 2 });

/** The server supplies the weights actually used and points before any display rounding. */
export default function FactorBreakdown({ data, report = false }: { data: CountryDetail; report?: boolean }) {
  const rows = [...data.categories].sort((a, b) => (b.contribution ?? -1) - (a.contribution ?? -1));
  return <>
    <table aria-label="Points by risk factor" className="w-full text-note sm:text-sm">
      <thead><tr className="border-b border-line text-xs sm:text-note">
        <th>Risk factor</th>
        {report && <th className="num hidden pr-4 sm:table-cell">Year ago</th>}
        <th className="text-center">Score</th>
        <th className="num pl-2 sm:pl-4">Weight</th>
        <th className="num pl-2 sm:pl-4">Points</th>
      </tr></thead>
      <tbody>{rows.map((c) => <tr key={c.id} className="border-b border-line/70">
        <th scope="row" className="py-2 pr-2 text-ink">
          {c.name}
          <span className="block text-xs font-normal text-muted sm:text-note">{c.covers}</span>
        </th>
        {report && <td className="num hidden pr-4 text-muted sm:table-cell">{fmt(c.score_year_ago)}</td>}
        <td className="text-center"><Score value={c.score} digits={1} className="px-1.5!" /></td>
        <td className="num pl-2 text-muted sm:pl-4">{factorWeight(c.effective_weight)}</td>
        <td className="num pl-2 font-semibold sm:pl-4">{fmt(c.score == null ? null : c.contribution)}</td>
      </tr>)}</tbody>
      <tfoot><tr>
        <th scope="row" className="pt-3 font-semibold text-ink">Overall score</th>
        {report && <td className="hidden sm:table-cell" />}
        <td colSpan={3} className="num pt-3 font-semibold">{fmt(data.summary.score)}{data.summary.score != null && " / 100"}</td>
      </tr></tfoot>
    </table>
    <p className="mt-2 text-note text-muted">{data.summary.score == null ? "Too little data to calculate an overall score."
      : <>Weights and points are rounded.{rows.some(c => c.score == null) && " Factors without a score are left out and the remaining weights adjust."}</>}</p>
  </>;
}

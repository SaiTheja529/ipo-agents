import { Link } from "react-router";
import type { Result } from "../types";
import { WEIGHTS } from "../types";
import { StatusChips } from "./Status";
import { roleName } from "../format";
import { rating } from "./Verdict";
import { card, chip, h2, tone } from "../ui";

export function Ranking({ result }: { result: Result }) {
  if (!result.evaluations.length) return null;
  const weights = result.weights ?? WEIGHTS;
  return (
    <section className={card} aria-labelledby="ranking-title">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h2 id="ranking-title" className={h2}>How each IPO scored</h2>
        <span className="basis-full text-[0.9375rem] text-muted sm:order-last">
          Weights: {result.weights_note ?? "starting weights, not yet back-tested"}. A part with no proven facts is left out, not given half marks.
        </span>
        <Link to="/how-it-works#scoring" className="font-semibold text-brand underline-offset-4 hover:underline">How scoring works</Link>
      </div>
      <ol className="mt-5 grid gap-4">
        {result.evaluations.map((e, rank) => {
          const r = rating(e.score);
          return (
            <li key={e.ipo.name} className="rounded-xl border border-line bg-card-alt p-5">
              <div className="mb-4 flex flex-wrap items-baseline gap-x-3 gap-y-1">
                <span className="font-extrabold text-muted">#{rank + 1}</span>
                <h3 className="text-xl font-bold">{e.ipo.name}</h3>
                <p className="flex basis-full items-baseline gap-2 text-muted sm:ml-auto sm:basis-auto">
                  <strong className="text-2xl text-ink">{e.score}</strong> / 100
                  <span className={`${chip} ${tone[r.tone]}`}>{r.word}</span>
                </p>
              </div>
              <div className="-mt-2 mb-4"><StatusChips e={e} /></div>
              <div className="grid gap-x-6 gap-y-3 sm:grid-cols-2 lg:grid-cols-4">
                {Object.entries(weights).map(([part, weight]) => {
                  const known = part in e.parts;
                  const value = e.parts[part] ?? 0;
                  return (
                    <div key={part}>
                      <p className="mb-1 flex justify-between gap-2 text-[0.9375rem]">
                        <span className="font-semibold">{roleName[part]}</span>
                        <span className="text-muted">{known ? `${value} of ${weight}` : "unknown"}</span>
                      </p>
                      <span className="block h-3 overflow-hidden rounded-full bg-[#dde5da]" aria-hidden="true">
                        <span className={`block h-full rounded-full bg-ink`} style={{ width: `${weight ? (value / weight) * 100 : 0}%` }} />
                      </span>
                    </div>
                  );
                })}
              </div>
              <p className={`mt-4 text-[0.9375rem] font-bold ${e.eligible ? "text-good" : "text-bad"}`}>
                {e.confidence ? `${e.eligible ? "✓ Can be the pick" : "✗ Cannot be the pick"} · ${e.key_facts}` : e.eligible ? "✓ Enough proven evidence" : "✗ Not enough proven evidence"}
              </p>
            </li>
          );
        })}
      </ol>
    </section>
  );
}

import { useRef, useState, type KeyboardEvent } from "react";
import { Link } from "react-router";
import type { Evaluation, Finding } from "../types";
import { dayMonth, domain, readableQuote, roleName, rupees, signedRupees } from "../format";
import { Stamp } from "./Stamp";
import { StatusChips } from "./Status";
import { card, chip, h2, stanceTone } from "../ui";

const ROLES = ["red_flags", "demand", "financials", "valuation", "offer"] as const;
const stanceWord = { positive: "Good sign", negative: "Warning", neutral: "Neutral" } as const;
// Older saved reports used these sections.
const OLD_ROLES = ["fundamentals", "demand", "risk"] as const;
const stanceBorder = { positive: "border-l-good", negative: "border-l-bad", neutral: "border-l-warn-line" } as const;
const roleHint: Record<string, string> = {
  fundamentals: "Revenue, profit, debt and valuation",
  risk: "Lawsuits, dependence on few customers, other red flags",
  demand: "How many times each investor group has bid",
  financials: "Revenue, profit, return on net worth, debt, cash flow",
  valuation: "Price compared with listed peers",
  offer: "How much is existing owners selling, and what promoters keep",
  red_flags: "Regulator orders, auditor warnings, other serious problems",
};
const sectionsOf = (e: Evaluation): readonly string[] => ("fundamentals" in e.verified ? OLD_ROLES : ROLES);

export function Evidence({ evaluations, animate }: { evaluations: Evaluation[]; animate: boolean }) {
  const [active, setActive] = useState(0);
  const tabs = useRef<(HTMLButtonElement | null)[]>([]);
  if (!evaluations.length) return null;
  const current = Math.min(active, evaluations.length - 1);

  const onKey = (event: KeyboardEvent) => {
    const step = event.key === "ArrowRight" ? 1 : event.key === "ArrowLeft" ? -1 : 0;
    if (!step) return;
    event.preventDefault();
    const next = (current + step + evaluations.length) % evaluations.length;
    setActive(next);
    tabs.current[next]?.focus();
  };

  return (
    <section className={card} aria-labelledby="evidence-title">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h2 id="evidence-title" className={h2}>The evidence, one IPO at a time</h2>
        <Link to="/how-it-works#verified" className="font-semibold text-brand underline-offset-4 hover:underline">What “verified” means</Link>
      </div>

      <div className="mt-5 flex flex-wrap gap-2" role="tablist" aria-label="IPOs" onKeyDown={onKey}>
        {evaluations.map((e, i) => (
          <button
            key={e.ipo.name}
            ref={(el) => { tabs.current[i] = el; }}
            role="tab"
            id={`tab-${i}`}
            aria-selected={i === current}
            aria-controls={`panel-${i}`}
            tabIndex={i === current ? 0 : -1}
            onClick={() => setActive(i)}
            className={`inline-flex items-baseline gap-2.5 rounded-xl border-[1.5px] px-4 py-2.5 font-semibold transition ${
              i === current ? "border-ink bg-ink text-white" : "border-line bg-card hover:border-brand"
            }`}
          >
            {e.ipo.name}
            <span className="text-sm opacity-85">{e.score}/100</span>
          </button>
        ))}
      </div>

      {evaluations.map((e, i) => (
        <div key={e.ipo.name} role="tabpanel" id={`panel-${i}`} aria-labelledby={`tab-${i}`} hidden={i !== current} className="mt-6">
          {i === current && <Sheet e={e} animate={animate} />}
        </div>
      ))}
    </section>
  );
}

function Sheet({ e, animate }: { e: Evaluation; animate: boolean }) {
  const ipo = e.ipo;
  const sections = sectionsOf(e);
  const dropped = sections.flatMap((r) => (e.dropped?.[r] ?? []).map((f) => ({ role: r, f })));
  let stampIndex = 0;
  const trend = ipo.gmp_trend === "up" ? ["text-good", "↑ rising"] : ipo.gmp_trend === "down" ? ["text-bad", "↓ falling"] : ipo.gmp_trend ? ["text-muted", "→ steady"] : null;

  return (
    <article className="grid gap-7">
      <div>
        <dl className="grid grid-cols-[repeat(auto-fit,minmax(min(10rem,100%),1fr))] gap-x-6 gap-y-3 rounded-xl bg-card-alt px-5 py-4">
          <div><dt className="text-sm font-semibold text-muted">Segment</dt><dd className="font-bold">{ipo.segment}</dd></div>
          <div><dt className="text-sm font-semibold text-muted">Price (upper band)</dt><dd className="font-bold">{rupees(ipo.price)}</dd></div>
          <div><dt className="text-sm font-semibold text-muted">Closes</dt><dd className="font-bold">{dayMonth(ipo.close_date)}</dd></div>
          <div>
            <dt className="text-sm font-semibold text-muted">GMP (unofficial)</dt>
            <dd className="font-bold">
              {ipo.gmp === null ? "Not available" : `${signedRupees(ipo.gmp)}, ${ipo.gmp_pct?.toFixed(1)}%`}
              {trend && <span className={trend[0]}> {trend[1]}</span>}
            </dd>
          </div>
        </dl>
        {ipo.source_url && (
          <p className="mt-2 text-[0.9375rem] text-muted">
            GMP from <a className="text-brand underline underline-offset-4" href={ipo.source_url} target="_blank" rel="noreferrer">{domain(ipo.source_url)}</a>
          </p>
        )}
      </div>

      {e.confidence && (
        <div className="grid gap-3 rounded-xl border border-line px-5 py-4">
          <StatusChips e={e} />
          <p className="text-[0.9375rem] text-muted">
            {e.key_facts}
            {e.gaps_filled ? `, ${e.gaps_filled} found by the gap search` : ""}.{" "}
            {e.rhp_url ? (
              <>Read from the <a className="text-brand underline underline-offset-4" href={e.rhp_url} target="_blank" rel="noreferrer">RHP on {domain(e.rhp_url)}</a>; subscription figures from the web.</>
            ) : (
              <>RHP not used ({e.rhp_note ?? "unknown reason"}), so all figures come from web pages.</>
            )}
          </p>
          {(e.missing?.length ?? 0) > 0 && (
            <p className="text-[0.9375rem]"><b>Still unknown:</b> {e.missing!.join("; ")}.</p>
          )}
          {(e.conflicts?.length ?? 0) > 0 && (
            <p className="text-[0.9375rem] text-warn"><b>Sources disagreed, left unknown:</b> {e.conflicts!.join("; ")}.</p>
          )}
        </div>
      )}

      {e.errors.length > 0 && (
        <div className="rounded-xl bg-bad-soft px-5 py-4 text-bad" role="alert">
          <strong>Some research failed.</strong>
          <ul className="mt-1 list-disc pl-5">{e.errors.map((err) => <li key={err}>{err}</li>)}</ul>
        </div>
      )}

      {sections.map((role) => {
        const list = e.verified[role] ?? [];
        if (role === "red_flags" && list.length === 0) return null;
        return (
          <section key={role} aria-labelledby={`topic-${role}`}>
            <h3 id={`topic-${role}`} className="mb-3 flex flex-wrap items-baseline gap-x-3 text-xl font-bold">
              {roleName[role]} <span className="text-[0.9375rem] font-normal text-muted">{roleHint[role]}</span>
            </h3>
            {list.length === 0 ? (
              <p className="rounded-xl border-[1.5px] border-dashed border-line px-4 py-3 text-muted">No verified evidence found.</p>
            ) : (
              <ul className="grid gap-4">
                {list.map((f, k) => <Claim key={k} f={f} animate={animate} delay={300 + 140 * stampIndex++} />)}
              </ul>
            )}
          </section>
        );
      })}

      {dropped.length > 0 && (
        <details className="group rounded-xl bg-card-alt px-5 py-4">
          <summary className="cursor-pointer font-semibold text-bad">
            <span className="inline-block transition group-open:rotate-90" aria-hidden="true">▸</span>{" "}
            {dropped.length} {dropped.length === 1 ? "item was" : "items were"} thrown out (quote or number not found on the page)
          </summary>
          <ul className="mt-3 grid list-disc gap-2 pl-5">
            {dropped.map(({ role, f }, k) => (
              <li key={k}>
                <s className="decoration-bad decoration-2">{f.claim}</s>
                <span className="block text-sm text-muted">{roleName[role]}, said to be on {domain(f.url)}</span>
              </li>
            ))}
          </ul>
        </details>
      )}
    </article>
  );
}

function Claim({ f, animate, delay }: { f: Finding; animate: boolean; delay: number }) {
  return (
    <li className={`grid gap-x-6 gap-y-4 rounded-xl border border-l-[5px] border-line bg-card px-5 py-4 sm:grid-cols-[minmax(0,1fr)_auto] ${stanceBorder[f.stance]}`}>
      <div className="grid min-w-0 justify-items-start gap-2 [overflow-wrap:anywhere]">
        <span className={`${chip} ${stanceTone[f.stance]}`}>{stanceWord[f.stance]}</span>
        <p className="max-w-3xl text-lg font-semibold leading-snug">{f.claim}</p>
        {f.reason && <p className="-mt-1 max-w-3xl text-[0.9375rem] text-muted">{f.reason}</p>}
        <blockquote cite={f.url} className="max-w-3xl rounded-lg bg-card-alt px-4 py-2.5 text-muted">
          <p>“{readableQuote(f.quote)}”</p>
        </blockquote>
      </div>
      <a href={f.url} target="_blank" rel="noreferrer" className="self-center justify-self-start sm:justify-self-center" aria-label={`Verified on ${domain(f.url)}. Open the source page`}>
        <Stamp animate={animate} delay={delay} tilt={-3}>
          <small>Verified on</small>
          <b>{domain(f.url)}</b>
        </Stamp>
      </a>
    </li>
  );
}

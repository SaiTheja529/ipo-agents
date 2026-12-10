import type { Evaluation, Finding, Result } from "../types";
import { MIN_SCORE } from "../types";
import { Stamp } from "./Stamp";
import { StatusChips } from "./Status";
import { domain, longDate, roleName } from "../format";
import { chip, tone } from "../ui";

/** Plain-language rating for a score out of 100. */
export function rating(score: number): { word: string; tone: keyof typeof tone } {
  if (score >= 70) return { word: "Strong", tone: "good" };
  if (score >= MIN_SCORE) return { word: "Fair", tone: "fair" };
  if (score >= 45) return { word: "Mixed", tone: "mixed" };
  return { word: "Weak", tone: "weak" };
}

function whyNot(e: Evaluation): string {
  if ((e.verified.red_flags ?? []).length) return "a proven red flag blocks it";
  if (!e.eligible) return e.confidence ? "too few key facts are proven (low confidence)" : "not enough proven evidence";
  if (e.score < MIN_SCORE) return `its score of ${e.score} is below ${MIN_SCORE}`;
  return "it ranked lower";
}

const ROLES = ["demand", "financials", "valuation", "offer", "red_flags"] as const;
const pick = (e: Evaluation, stance: Finding["stance"]) =>
  [...ROLES, "fundamentals", "risk"].flatMap((role) => (e.verified[role] ?? []).filter((f) => f.stance === stance).map((f) => ({ role, f })));

const shell = "rounded-2xl border-2 border-ink bg-card p-5 shadow-[0_6px_0_var(--color-ink)] sm:p-8";
const disclaimer = "mt-6 max-w-3xl text-[0.9375rem] text-muted";

export function Summary({ result, animate }: { result: Result; animate: boolean }) {
  const top = result.evaluations.find((e) => e.ipo.name === result.pick);
  const when = `${longDate(result.date)}${result.demo ? ", demo data" : ""}`;

  if (!top) {
    return (
      <section className={shell} aria-labelledby="summary-title">
        <p className="text-[0.9375rem] text-muted">Research result for {when}</p>
        <h1 id="summary-title" className="mt-3 text-4xl font-extrabold tracking-tight [font-variation-settings:'wdth'_112] sm:text-5xl">No clear pick today</h1>
        <p className="mt-3 max-w-2xl text-lg text-muted">
          {result.evaluations.length === 0
            ? "No IPOs were open on this date."
            : `None of the IPOs scored ${result.min_score ?? MIN_SCORE} or more with at least medium confidence and no red flag.`}
        </p>
        {result.evaluations.length > 0 && (
          <ul className="mt-5 grid max-w-3xl gap-2">
            {result.evaluations.map((e) => {
              const r = rating(e.score);
              return (
                <li key={e.ipo.name} className="flex flex-wrap items-baseline gap-x-3 gap-y-1 rounded-xl bg-card-alt px-4 py-3">
                  <strong>{e.ipo.name}</strong>
                  <span className={`${chip} ${tone[r.tone]}`}>{r.word}, {e.score}/100</span>
                  <StatusChips e={e} />
                  <span className="basis-full text-muted">Not picked because {whyNot(e)}.</span>
                </li>
              );
            })}
          </ul>
        )}
        <p className={disclaimer}>Research aid only, not investment advice. Read the RHP before applying.</p>
      </section>
    );
  }

  const r = rating(top.score);
  const reasons = pick(top, "positive").slice(0, 3);
  const concern = pick(top, "negative")[0];

  return (
    <section className={shell} aria-labelledby="summary-title">
      <p className="text-[0.9375rem] text-muted">Research result for {when}</p>
      <div className="mt-3 flex flex-wrap items-center justify-between gap-x-8 gap-y-4">
        <div>
          <p className="font-bold text-brand">Top-ranked IPO</p>
          <h1 id="summary-title" className="mt-1 text-4xl font-extrabold leading-[1.05] tracking-tight [font-variation-settings:'wdth'_112] sm:text-5xl">
            {top.ipo.name}
          </h1>
          <div className="mt-3 flex flex-wrap items-center gap-3">
            <p className={`inline-block rounded-full px-3.5 py-1 text-lg font-bold ${tone[r.tone]}`}>
              {r.word}, {top.score} out of 100
            </p>
            <StatusChips e={top} />
          </div>
          {top.key_facts && <p className="mt-2 text-[0.9375rem] text-muted">{top.key_facts}.</p>}
        </div>
        <Stamp shape="round" tilt={-8} animate={animate} className="mr-3 hidden sm:inline-block" label={`Score ${top.score} out of 100`}>
          <b>{top.score}</b>
          <small>out of 100</small>
        </Stamp>
      </div>

      <div className="mt-7 grid gap-4 md:grid-cols-2">
        <div className="rounded-xl bg-good-soft p-5">
          <h2 className="mb-2 text-lg font-bold text-good">{result.case_for ? "The case for it" : "Why it ranks first"}</h2>
          {result.case_for && <p className="mb-3">{result.case_for}</p>}
          {reasons.length ? (
            <ul className="grid list-disc gap-2 pl-5 marker:text-good">
              {reasons.map(({ role, f }, i) => (
                <li key={i}>{f.claim} <span className="text-[0.9375rem] text-muted">({roleName[role]}, {domain(f.url)})</span></li>
              ))}
            </ul>
          ) : (
            <p>It scored highest, but none of its proven findings were clearly positive.</p>
          )}
        </div>
        <div className="rounded-xl bg-bad-soft p-5">
          <h2 className="mb-2 text-lg font-bold text-bad">{result.case_for ? "The case against it" : "Main concern"}</h2>
          {concern && (
            <p className="mb-2 font-semibold">
              {concern.f.claim} <span className="text-[0.9375rem] font-normal text-muted">({roleName[concern.role]}, {domain(concern.f.url)})</span>
            </p>
          )}
          <p>{result.counter || "No counter-argument was returned."}</p>
        </div>
      </div>

      <p className={disclaimer}>
        Research aid only, not investment advice. "Verified" means the quote is on the linked page, not that the page is right. Read the RHP before applying.
      </p>
    </section>
  );
}

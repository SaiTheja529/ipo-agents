import { Link } from "react-router";
import { btnPrimary, card, container, h1, h2, lede } from "../ui";
import { WEIGHTS } from "../types";
import { roleName } from "../format";
import { useApp } from "../state";

const STEPS = [
  { title: "Read today's GMP list", body: "The app reads the GMP table on ipowatch.in, at most once every 5 minutes, and keeps only IPOs marked Open whose bidding dates include today. Closed and upcoming issues are left out." },
  { title: "Five AI extractors copy the numbers", body: "They read the RHP (the official offer document, found on SEBI, NSE or BSE) for financials, valuation, the offer and red flags, and the web for subscription figures. They only copy numbers, each with an exact quote and link; they never judge them." },
  { title: "Plain code checks the proof and fills gaps", body: "No AI decides here. A number is kept only if its quote is on the linked page, the page names the company, and the number is in the quote. If two sources disagree by more than 5%, the number is left unknown. Key numbers still missing get up to two rounds of targeted searches." },
  { title: "The IPOs are scored", body: "Fixed rules turn the proven numbers into a score, so the same numbers always give the same score. A proven red flag blocks an IPO from being the top pick." },
  { title: "The chair argues both sides of the top pick", body: "If an IPO qualifies as the top pick, one more AI call writes the strongest case for it and the strongest case against it, using only the proven facts and naming what is still unknown. It explains the score; it cannot change it." },
];

export function HowItWorksPage() {
  const { config } = useApp();
  const weights = config?.weights ?? WEIGHTS;
  return (
    <div className={`${container} grid gap-6`}>
      <header>
        <h1 className={h1}>How it works</h1>
        <p className={lede}>Five steps, from today's GMP list to a ranked result with proof behind every point.</p>
      </header>

      <section className={card} aria-labelledby="steps-title">
        <h2 id="steps-title" className={h2}>The five steps</h2>
        <ol className="mt-5 grid gap-5">
          {STEPS.map((s, i) => (
            <li key={s.title} className="grid grid-cols-[2.5rem_1fr] gap-4">
              <span className="grid size-10 place-items-center rounded-full bg-brand text-lg font-extrabold text-white" aria-hidden="true">{i + 1}</span>
              <div>
                <h3 className="text-lg font-bold">{s.title}</h3>
                <p className="mt-1 max-w-3xl text-muted">{s.body}</p>
              </div>
            </li>
          ))}
        </ol>
      </section>

      <section id="scoring" className={`${card} scroll-mt-24`} aria-labelledby="scoring-title">
        <h2 id="scoring-title" className={h2}>How the score is worked out</h2>
        <div className="mt-4 grid gap-3 sm:grid-cols-4">
          {Object.entries(weights).map(([part, weight]) => (
            <div key={part} className="rounded-xl bg-card-alt px-4 py-3">
              <p className="text-3xl font-extrabold">{weight}</p>
              <p className="font-semibold text-muted">{roleName[part]} points</p>
            </div>
          ))}
        </div>
        <ul className="mt-5 grid max-w-3xl list-disc gap-2 pl-5 text-muted">
          <li>The AI only copies numbers, each with an exact quote. Fixed rules then judge them: for example, QIB bids of 50 times or more earn full demand marks, and a P/E well below listed peers earns full valuation marks.</li>
          <li>A part with no proven numbers is left out of the score, not given half marks. The confidence level shows how many of the 11 key facts are proven.</li>
          <li>A proven red flag, such as a regulator's order or an auditor's warning, blocks an IPO from being the top pick, whatever its score.</li>
          <li>An IPO is named the top pick only with a score of 60 or more, at least medium confidence and no red flag. Before the last day of bidding, results are provisional.</li>
          <li>GMP is not scored. Ratings: 70 and above is Strong, 60 to 69 Fair, 45 to 59 Mixed, below 45 Weak.</li>
          <li>Weights now in use: {config?.weights_note ?? "starting weights, not yet back-tested"}. The back-test (<code>python main.py --backtest history.csv</code>) fits them on past IPOs, tests them on the most recent ones against simple rules, and saves them only when you add <code>--save</code>.</li>
        </ul>
      </section>

      <section id="verified" className={`${card} scroll-mt-24`} aria-labelledby="verified-title">
        <h2 id="verified-title" className={h2}>What “verified” means, and its limits</h2>
        <ul className="mt-4 grid max-w-3xl list-disc gap-2 pl-5 text-muted">
          <li>Verified means the quote is really on the linked page. It does not prove the page is right.</li>
          <li>The check cannot tell whether a number was put under the right heading, for example this year's revenue rather than last year's.</li>
          <li>When the RHP cannot be found or read, evidence comes from web search results instead; each IPO shows which was used.</li>
          <li>GMP is unofficial, unverified and unregulated. SEBI's advisory of 23 November 2026 asks investors not to rely on it.</li>
        </ul>
      </section>

      <div className="flex justify-center">
        <Link to="/" className={btnPrimary}>Go to today's IPOs</Link>
      </div>
    </div>
  );
}

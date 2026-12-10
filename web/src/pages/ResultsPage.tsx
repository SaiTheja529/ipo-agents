import { useEffect } from "react";
import { Link } from "react-router";
import { useApp } from "../state";
import { btnPrimary, btnSecondary, card, container, h1, lede } from "../ui";
import { Summary } from "../components/Verdict";
import { Ranking } from "../components/Ranking";
import { Evidence } from "../components/Evidence";

export function ResultsPage() {
  const { result, fresh, reports, openReport } = useApp();

  // Arriving with nothing loaded: show the most recent saved research.
  useEffect(() => {
    if (!result && reports.length) openReport(reports[0].id).catch(() => undefined);
  }, [result, reports, openReport]);

  if (!result) {
    return (
      <div className={container}>
        <section className={`${card} text-center`}>
          <h1 className={h1}>No results yet</h1>
          <p className={`${lede} mx-auto`}>Run the research on today's open IPOs, or switch on demo mode to see how results look.</p>
          <div className="mt-6 flex flex-wrap justify-center gap-3">
            <Link to="/" className={btnPrimary}>Go to today's IPOs</Link>
            <Link to="/how-it-works" className={btnSecondary}>How it works</Link>
          </div>
        </section>
      </div>
    );
  }

  return (
    <div className={`${container} grid gap-6`} key={result.id}>
      <Summary result={result} animate={fresh} />
      <Ranking result={result} />
      <Evidence evaluations={result.evaluations} animate={fresh} />
    </div>
  );
}

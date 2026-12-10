import { Link } from "react-router";
import { useApp } from "../state";
import { longDate } from "../format";
import { btnPrimary, card, chip, container, h1, lede, tone } from "../ui";

export function HistoryPage() {
  const { reports, openReport, result } = useApp();
  return (
    <div className={`${container} grid gap-6`}>
      <header>
        <h1 className={h1}>Earlier research</h1>
        <p className={lede}>Every run is saved on this computer. Open one to see its result and evidence again.</p>
      </header>
      {reports.length === 0 ? (
        <section className={`${card} text-center`}>
          <p className="text-lg text-muted">No research has been run yet.</p>
          <Link to="/" className={`${btnPrimary} mt-5`}>Go to today's IPOs</Link>
        </section>
      ) : (
        <ul className="grid gap-3">
          {reports.map((r) => {
            const current = r.id === result?.id;
            return (
              <li key={r.id}>
                <button
                  onClick={() => openReport(r.id)}
                  className={`grid w-full gap-x-6 gap-y-1 rounded-2xl border bg-card px-5 py-4 text-left transition hover:border-brand hover:shadow-[0_3px_0_var(--color-brand)] md:grid-cols-[minmax(14rem,1.1fr)_minmax(12rem,1fr)_minmax(12rem,1.3fr)_auto] md:items-center ${
                    current ? "border-2 border-brand" : "border-line"
                  }`}
                >
                  <span className="font-semibold">
                    {longDate(r.date)}, {r.created_at.slice(11, 16)}
                  </span>
                  <span className="font-bold">{r.pick ? `Top: ${r.pick}` : "No clear pick"}</span>
                  <span className="text-[0.9375rem] text-muted">{r.ipos.length ? r.ipos.join(", ") : "No IPOs open"}</span>
                  <span className="flex gap-2 md:justify-end">
                    <span className={`${chip} ${r.demo ? tone.mixed : tone.good}`}>{r.demo ? "Demo" : "Live"}</span>
                    {current && <span className={`${chip} ${tone.fair}`}>Open now</span>}
                  </span>
                </button>
              </li>
            );
          })}
        </ul>
      )}
    </div>
  );
}

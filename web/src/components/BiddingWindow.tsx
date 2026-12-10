import type { CSSProperties } from "react";
import type { IPO } from "../types";
import { dayMonth, parseDay, rupees, signedRupees } from "../format";
import { card, h2 } from "../ui";

const DAY = 86_400_000;
const trendText = { up: "↑ rising", down: "↓ falling", flat: "→ steady" } as const;
const trendTone = { up: "text-good", down: "text-bad", flat: "text-muted" } as const;
const grid = "grid grid-cols-[repeat(var(--days),minmax(0,1fr))]";

export function BiddingWindow({ ipos, today, loading, error, demo }: {
  ipos: IPO[]; today: string; loading: boolean; error: string | null; demo: boolean;
}) {
  if (error || loading || !ipos.length) {
    return (
      <section className={card} aria-busy={loading}>
        <h2 className={h2}>
          {error ? "Couldn't read today's IPO list" : loading ? "Reading today's IPO list…" : "No IPOs are open for bidding today"}
        </h2>
        {error && <p className="mt-2 text-muted">{error}</p>}
        {(error || (!loading && !ipos.length)) && (
          <p className="mt-2 max-w-2xl text-muted">
            {error
              ? "Check your internet connection, or switch on demo mode to try the app with invented companies."
              : "Closed and upcoming issues are left out on purpose. Check again on the next market day."}
          </p>
        )}
      </section>
    );
  }

  const t0 = parseDay(today).getTime();
  let start = Math.min(...ipos.map((i) => parseDay(i.open_date).getTime()), t0) - DAY;
  let end = Math.max(...ipos.map((i) => parseDay(i.close_date).getTime()), t0) + 2 * DAY;
  while ((end - start) / DAY + 1 < 7) end += DAY;
  if ((end - start) / DAY + 1 > 21) start = t0 - 7 * DAY;
  const days = Array.from({ length: Math.round((end - start) / DAY) + 1 }, (_, i) => new Date(start + i * DAY));
  const col = (ms: number) => Math.max(1, Math.round((ms - start) / DAY) + 1);
  const todayCol = col(t0);

  return (
    <section className={card} aria-labelledby="window-title" style={{ "--days": days.length } as CSSProperties}>
      <div className="flex flex-wrap items-baseline justify-between gap-x-6 gap-y-1">
        <h2 id="window-title" className={h2}>
          {ipos.length === 1 ? "1 IPO is" : `${ipos.length} IPOs are`} open for bidding
        </h2>
        <p className="text-[0.9375rem] text-muted">
          {demo ? "Invented companies for demo mode." : "GMP is unofficial and unregulated."}
        </p>
      </div>

      <div className={`${grid} mt-6 border-b border-line pb-2`} aria-hidden="true">
        {days.map((d, i) => {
          const isToday = i + 1 === todayCol;
          const weekend = [0, 6].includes(d.getDay());
          return (
            <span key={i} className={`grid justify-items-center leading-tight ${isToday ? "text-brand" : "text-muted"}`}>
              <b className={`text-lg ${isToday ? "font-extrabold" : weekend ? "font-normal" : "font-bold text-ink"}`}>{d.getDate()}</b>
              <small className={`text-sm ${isToday ? "font-bold" : ""}`}>{isToday ? "Today" : d.toLocaleDateString("en-IN", { weekday: "short" })}</small>
            </span>
          );
        })}
      </div>

      <ul className="mt-5 grid gap-6">
        {ipos.map((ipo) => {
          const from = col(parseDay(ipo.open_date).getTime());
          const to = col(parseDay(ipo.close_date).getTime());
          const left = Math.round((parseDay(ipo.close_date).getTime() - t0) / DAY);
          return (
            <li key={ipo.name}>
              <div className="mb-2 flex flex-wrap items-baseline gap-x-4 gap-y-1">
                <h3 className="text-xl font-bold">{ipo.name}</h3>
                <p className="flex flex-wrap gap-x-4 text-[0.9375rem] text-muted">
                  <span>{ipo.segment}</span>
                  <span>Upper band {rupees(ipo.price)}</span>
                  {ipo.gmp !== null && (
                    <span className={`font-bold ${ipo.gmp_trend ? trendTone[ipo.gmp_trend] : ""}`}>
                      GMP {signedRupees(ipo.gmp)}{ipo.gmp_pct !== null && ` (${ipo.gmp_pct.toFixed(1)}%)`}
                      {ipo.gmp_trend && ` ${trendText[ipo.gmp_trend]}`}
                    </span>
                  )}
                </p>
              </div>
              <div className={grid}>
                <span className="z-10 row-start-1 -my-1.5 w-0 justify-self-center border-l-2 border-dashed border-brand" style={{ gridColumn: todayCol }} aria-hidden="true" />
                <div
                  className="row-start-1 flex min-h-10 items-center justify-between gap-2 overflow-hidden whitespace-nowrap rounded-lg bg-ink py-1 pl-3.5 pr-1.5 text-[0.9375rem] font-semibold text-white"
                  style={{ gridColumn: `${from} / ${to + 1}` }}
                >
                  <span className="hidden sm:inline">Opened {dayMonth(ipo.open_date)}</span>
                  <span className={`rounded-md px-2.5 py-0.5 ${ipo.closes_today ? "bg-bad" : "bg-white/15"}`}>
                    {ipo.closes_today ? "Closes today" : left === 1 ? "Closes tomorrow" : `Closes ${dayMonth(ipo.close_date)}`}
                  </span>
                </div>
              </div>
            </li>
          );
        })}
      </ul>
    </section>
  );
}

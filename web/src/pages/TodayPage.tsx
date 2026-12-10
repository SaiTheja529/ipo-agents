import { Link } from "react-router";
import { useApp } from "../state";
import { longDate } from "../format";
import { container, h1, lede } from "../ui";
import { BiddingWindow } from "../components/BiddingWindow";
import { RunDesk } from "../components/RunDesk";

export function TodayPage() {
  const { list, listError, config, demo, result } = useApp();
  const today = list?.today ?? config?.today ?? new Date().toISOString().slice(0, 10);
  return (
    <div className={`${container} grid gap-6`}>
      <header className="mb-2">
        <p className="font-semibold text-brand">{longDate(today)}</p>
        <h1 className={`${h1} mt-1`}>Today's open IPOs</h1>
        <p className={lede}>
          Only IPOs open for bidding today are shown. Run the research to have AI analysts check each one, with a
          verified quote behind every claim.
        </p>
      </header>
      <BiddingWindow ipos={list?.active ?? []} today={today} loading={!list && !listError} error={listError} demo={demo} />
      <RunDesk />
      {result && (
        <p className="text-muted">
          Latest result: <strong className="text-ink">{result.pick ?? "No clear pick"}</strong>.{" "}
          <Link to="/results" className="font-semibold text-brand underline underline-offset-4">Open results</Link>
        </p>
      )}
    </div>
  );
}

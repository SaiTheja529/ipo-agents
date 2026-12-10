import type { RunEvent } from "../types";
import { roleName } from "../format";
import { useApp, type RunPhase } from "../state";
import { btnPrimary, card, h2 } from "../ui";
import { DemoSwitch } from "../layout/DemoSwitch";

const STEPS = ["financials", "valuation", "offer", "demand", "red_flags", "checker", "score"] as const;

export function RunDesk() {
  const { list, demo, phase, events, runError, start, canRun, missingKeys } = useApp();
  const count = list?.active.length ?? 0;
  const busy = phase === "starting" || phase === "running";
  const label = busy ? "Researching…" : count === 1 ? "Research the open IPO" : `Research ${count} open IPOs`;

  return (
    <section className={card} aria-labelledby="desk-title">
      <div className="flex flex-wrap items-center justify-between gap-x-10 gap-y-5">
        <div>
          <h2 id="desk-title" className={h2}>Research today's IPOs</h2>
          <p className="mt-1 max-w-xl text-muted">
            {demo
              ? "Demo mode: invented companies, free, takes a few seconds."
              : list
                ? `Takes a few minutes. Uses up to ${list.estimate.searches_max} web searches and ${list.estimate.model_calls_max} AI calls.`
                : "Counting today's IPOs…"}
          </p>
          {missingKeys.length > 0 && (
            <p className="mt-3 max-w-xl rounded-lg bg-bad-soft px-4 py-2.5 font-semibold text-bad" role="alert">
              Add {missingKeys.join(" and ")} to the .env file and restart, or switch on demo mode.
            </p>
          )}
        </div>
        <div className="flex flex-wrap items-center gap-5">
          <DemoSwitch className="lg:hidden" />
          <button className={`${btnPrimary} text-lg`} onClick={start} disabled={!canRun || count === 0}>{label}</button>
        </div>
      </div>
      {phase !== "idle" && <Progress events={events} names={list?.active.map((i) => i.name) ?? []} phase={phase} error={runError} />}
    </section>
  );
}

const slotTone: Record<string, string> = {
  waiting: "border-dashed border-line text-muted",
  working: "working-stripes border-brand text-brand",
  done: "border-good bg-good-soft text-good",
  failed: "border-bad bg-bad-soft text-bad",
  skipped: "border-line bg-card-alt text-muted",
};
const slotWord: Record<string, string> = { waiting: "Waiting", working: "Working", done: "Done", failed: "Failed", skipped: "Not run" };

function Progress({ events, names, phase, error }: { events: RunEvent[]; names: string[]; phase: RunPhase; error: string | null }) {
  const rows = events.find((e) => e.type === "scout")?.ipos ?? names;
  const cell = new Map<string, RunEvent>();
  for (const e of events) if (e.type === "step" && e.ipo && e.step) cell.set(`${e.ipo}|${e.step}`, e);
  const chair = [...events].reverse().find((e) => e.type === "chair");
  const done = events.filter((e) => e.type === "step" && e.status !== "working").length;
  const cols = "grid grid-cols-[minmax(9rem,1.4fr)_repeat(7,minmax(6.5rem,1fr))] gap-2";

  return (
    <div className="mt-6 border-t border-line pt-5">
      <p className={`mb-4 font-bold ${phase === "failed" ? "text-bad" : ""}`} aria-live="polite">
        {phase === "failed"
          ? `The run stopped: ${error}`
          : phase === "done"
            ? "Finished. Opening the results…"
            : chair?.status === "working"
              ? "The devil's advocate is arguing against the top candidate…"
              : `${done} of ${rows.length * STEPS.length} steps done`}
      </p>
      <div className="overflow-x-auto pb-1">
        <div className="grid min-w-[60rem] gap-2" role="table" aria-label="Research progress">
          <div role="row" className={`${cols} text-sm font-bold text-muted`}>
            <span role="columnheader">IPO</span>
            {STEPS.map((s) => <span role="columnheader" key={s}>{roleName[s]}</span>)}
          </div>
          {rows.map((name) => (
            <div role="row" className={cols} key={name}>
              <span role="rowheader" className="self-center font-bold leading-snug">{name}</span>
              {STEPS.map((s) => {
                const e = cell.get(`${name}|${s}`);
                const state = e?.status ?? (phase === "done" || phase === "failed" ? "skipped" : "waiting");
                return (
                  <span role="cell" key={s} title={e?.detail} className={`grid min-h-14 content-center rounded-lg border-[1.5px] px-3 py-1.5 text-sm leading-snug ${slotTone[state]}`}>
                    <b>{slotWord[state]}</b>
                    {e?.detail && <span className="[overflow-wrap:anywhere]">{e.detail}</span>}
                  </span>
                );
              })}
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}

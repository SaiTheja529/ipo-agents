import type { Evaluation } from "../types";
import { chip, tone } from "../ui";

const confidenceTone = { high: tone.good, medium: tone.fair, low: tone.weak } as const;
const confidenceHint = {
  high: "Most key facts are proven and bidding is final.",
  medium: "Enough key facts are proven, but some are missing or bidding is not final.",
  low: "Too few key facts are proven to name this IPO as a pick.",
} as const;

/** Confidence, bidding stage and red-flag chips. Renders nothing for reports saved before the redesign. */
export function StatusChips({ e }: { e: Evaluation }) {
  if (!e.confidence) return null;
  const red = (e.verified.red_flags ?? []).length;
  const provisional = e.stage?.startsWith("provisional");
  return (
    <span className="flex flex-wrap items-center gap-2">
      <span className={`${chip} ${confidenceTone[e.confidence]}`} title={confidenceHint[e.confidence]}>
        {e.confidence[0].toUpperCase() + e.confidence.slice(1)} confidence
      </span>
      {e.stage && <span className={`${chip} ${provisional ? tone.mixed : "bg-card-alt text-muted"}`}>{e.stage}</span>}
      {red > 0 && <span className={`${chip} ${tone.weak}`}>{red === 1 ? "Red flag" : `${red} red flags`}</span>}
    </span>
  );
}

export type Stance = "positive" | "negative" | "neutral";
export type Role = "demand" | "financials" | "valuation" | "offer" | "red_flags";

export interface IPO {
  name: string;
  segment: string;
  open_date: string;
  close_date: string;
  price: number;
  gmp: number | null;
  previous_gmp: number | null;
  gmp_trend: "up" | "down" | "flat" | null;
  status: string | null;
  source_url: string | null;
  gmp_pct: number | null;
  closes_today: boolean;
}

export interface Finding {
  claim: string;
  quote: string;
  url: string;
  stance: Stance;
  reason?: string | null;
}

export interface Evaluation {
  ipo: IPO;
  score: number;
  parts: Record<string, number>;
  verified: Record<string, Finding[]>;
  dropped: Record<string, Finding[]>;
  rejected: number;
  errors: string[];
  eligible: boolean;
  // Added in the redesign; missing from older saved reports.
  confidence?: "high" | "medium" | "low";
  stage?: string;
  key_facts?: string;
  missing?: string[];
  conflicts?: string[];
  rhp_url?: string | null;
  rhp_note?: string | null;
  gaps_filled?: number;
  origins?: Record<string, string>;
}

export interface Result {
  id: string;
  date: string;
  created_at: string;
  demo: boolean;
  source_url: string | null;
  pick: string | null;
  counter: string | null;
  case_for?: string | null;
  weights?: Record<string, number>;
  weights_note?: string;
  min_score?: number;
  evaluations: Evaluation[];
  report_md: string;
}

export interface Config {
  today: string;
  source_url: string;
  has_search_key: boolean;
  has_model_key: boolean;
  max_ipos: number;
  weights?: Record<string, number>;
  weights_note?: string;
  min_score?: number;
}

export interface IpoList {
  today: string;
  source_url: string | null;
  fetched_at: string | null;
  rows_read: number;
  active: IPO[];
  skipped_over_limit: number;
  estimate: { searches_max: number; model_calls_max: number };
}

export interface RunEvent {
  type: "scout" | "step" | "chair";
  ipo?: string;
  ipos?: string[];
  step?: string;
  status?: "working" | "done" | "failed";
  detail?: string;
  t: number;
}

export interface RunPoll {
  id: string;
  status: "running" | "done" | "failed";
  events: RunEvent[];
  next: number;
  error: string | null;
  result: Result | null;
}

export interface ReportSummary {
  id: string;
  date: string;
  created_at: string;
  demo: boolean;
  pick: string | null;
  ipos: string[];
}

// Fallback for results saved before weights were stored with each run (starting weights).
export const WEIGHTS: Record<string, number> = { demand: 40, financials: 25, valuation: 20, offer: 15 };
export const MIN_SCORE = 60;

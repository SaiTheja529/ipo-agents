export const rupees = (n: number) =>
  "₹" + n.toLocaleString("en-IN", { maximumFractionDigits: 2 });

export const signedRupees = (n: number) => (n > 0 ? "+" : n < 0 ? "−" : "") + rupees(Math.abs(n));

export const parseDay = (iso: string) => {
  const [y, m, d] = iso.split("-").map(Number);
  return new Date(y, m - 1, d);
};

export const dayMonth = (iso: string) =>
  parseDay(iso).toLocaleDateString("en-IN", { day: "numeric", month: "short" });

export const longDate = (iso: string) =>
  parseDay(iso).toLocaleDateString("en-IN", { weekday: "long", day: "numeric", month: "long", year: "numeric" });

export const domain = (url: string) => {
  try {
    return new URL(url).hostname.replace(/^www\./, "");
  } catch {
    return url;
  }
};

export const roleName: Record<string, string> = {
  fundamentals: "Fundamentals",
  demand: "Demand",
  risk: "Risk",
  gmp: "GMP",
  financials: "Financials",
  valuation: "Valuation",
  offer: "Offer",
  red_flags: "Red flags",
  checker: "Proof check",
  score: "Score",
};

/** For display only: turn "[text](https://…)" link markup into "text" and table pipes into slashes.
 *  The proof check always runs on the original, unchanged quote. */
export const readableQuote = (text: string) =>
  text
    .replace(/!?\[([^\]]*)\]\([^)]*\)/g, "$1")
    .replace(/\s*\|\s*/g, " / ")
    .replace(/\s+/g, " ")
    .replace(/^[\s/]+|[\s/]+$/g, "")
    .trim();

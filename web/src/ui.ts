/** Shared Tailwind class strings, so every panel, button and heading looks the same. */
export const container = "mx-auto w-full max-w-6xl px-5 sm:px-8";
export const card = "rounded-2xl border border-line bg-card p-5 sm:p-8";
export const h1 = "text-4xl sm:text-5xl font-extrabold tracking-tight leading-[1.05] [font-variation-settings:'wdth'_118]";
export const h2 = "text-2xl font-bold leading-tight";
export const lede = "mt-3 max-w-2xl text-lg text-muted";
export const btnPrimary =
  "inline-flex items-center justify-center gap-2 rounded-xl bg-brand px-5 py-3 font-bold text-white shadow-[0_4px_0_var(--color-brand-dark)] transition hover:bg-[#4e3190] active:translate-y-[3px] active:shadow-[0_1px_0_var(--color-brand-dark)] disabled:cursor-not-allowed disabled:bg-[#6c7082] disabled:shadow-[0_4px_0_#4f5262] disabled:active:translate-y-0";
export const btnSecondary =
  "inline-flex items-center justify-center gap-2 rounded-xl border-2 border-ink px-4 py-2.5 font-bold text-ink transition hover:bg-ink hover:text-white";
export const chip = "inline-block whitespace-nowrap rounded-full px-2.5 py-0.5 text-sm font-bold leading-6";
export const tone = {
  good: "bg-good-soft text-good",
  fair: "bg-brand-soft text-brand",
  mixed: "bg-warn-soft text-warn",
  weak: "bg-bad-soft text-bad",
} as const;
export const stanceTone = { positive: tone.good, neutral: tone.mixed, negative: tone.weak } as const;

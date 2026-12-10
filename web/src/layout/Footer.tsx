import { Link } from "react-router";
import { useApp } from "../state";
import { domain, longDate } from "../format";
import { container } from "../ui";
import { Guilloche } from "../components/Guilloche";
import { Logo } from "./Logo";
import { NAV } from "./Navbar";

const SOURCES = [
  { href: "https://www.nseindia.com/", label: "NSE India" },
  { href: "https://www.bseindia.com/", label: "BSE India" },
  { href: "https://www.sebi.gov.in/", label: "SEBI" },
];

const heading = "mb-3 text-base font-bold text-white";
const footLink = "text-[#d5dcea] underline-offset-4 hover:text-white hover:underline";

export function Footer() {
  const { list, config, demo } = useApp();
  const today = list?.today ?? config?.today ?? new Date().toISOString().slice(0, 10);
  const gmpSource = list?.source_url ?? config?.source_url ?? null;
  const readAt = list?.fetched_at
    ? new Date(list.fetched_at).toLocaleTimeString("en-IN", { hour: "2-digit", minute: "2-digit" })
    : null;

  return (
    <footer className="mt-16 bg-ink text-[#d5dcea]">
      <Guilloche className="h-6 text-[#34436a]" />
      <div className={`${container} grid gap-10 py-12 sm:grid-cols-2 lg:grid-cols-[1.4fr_1fr_1fr_1.6fr]`}>
        <div>
          <Link to="/" className="inline-flex items-center gap-2.5 text-[#b9a4ea]">
            <Logo />
            <span className="text-xl font-extrabold text-white [font-variation-settings:'wdth'_118]">Proof desk</span>
          </Link>
          <p className="mt-3 max-w-xs">
            AI research on today's open Indian IPOs, with a verified quote and link behind every claim.
          </p>
          <p className="mt-4 inline-flex items-center gap-2 rounded-full bg-white/10 px-3 py-1 text-sm font-semibold text-white">
            <span className="size-2 rounded-full bg-[#7fd1a2]" aria-hidden="true" /> Runs only on this computer
          </p>
        </div>

        <nav aria-label="Footer">
          <h2 className={heading}>Navigate</h2>
          <ul className="grid gap-2">
            {NAV.map((item) => <li key={item.to}><Link className={footLink} to={item.to}>{item.label}</Link></li>)}
          </ul>
        </nav>

        <div>
          <h2 className={heading}>Data sources</h2>
          <ul className="grid gap-2">
            {gmpSource && (
              <li><a className={footLink} href={gmpSource} target="_blank" rel="noreferrer">{domain(gmpSource)} (GMP)</a></li>
            )}
            {SOURCES.map((s) => (
              <li key={s.href}><a className={footLink} href={s.href} target="_blank" rel="noreferrer">{s.label}</a></li>
            ))}
          </ul>
        </div>

        <div>
          <h2 className={heading}>Important</h2>
          <ul className="grid list-disc gap-2 pl-5 marker:text-[#8794b0]">
            <li>A research aid for private use. Not investment advice, and not to be shared as tips.</li>
            <li>GMP is unofficial, unverified and unregulated (SEBI advisory, 23 November 2026).</li>
            <li>Read the RHP and apply only through SEBI-registered intermediaries.</li>
          </ul>
        </div>
      </div>
      <div className="border-t border-white/10">
        <div className={`${container} flex flex-wrap justify-between gap-2 py-5 text-sm`}>
          <p>{longDate(today)}</p>
          <p>
            {demo
              ? "Showing invented demo companies"
              : readAt
                ? `GMP last read at ${readAt}, refreshed at most every 5 minutes`
                : "GMP not read yet"}
          </p>
        </div>
      </div>
    </footer>
  );
}

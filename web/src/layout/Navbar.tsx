import { useEffect, useState } from "react";
import { Link, NavLink, useLocation } from "react-router";
import { useApp } from "../state";
import { domain } from "../format";
import { btnPrimary, container } from "../ui";
import { Logo } from "./Logo";
import { DemoSwitch } from "./DemoSwitch";

export const NAV = [
  { to: "/", label: "Today" },
  { to: "/results", label: "Results" },
  { to: "/history", label: "History" },
  { to: "/how-it-works", label: "How it works" },
];

function SourceBadge() {
  const { demo, list, config } = useApp();
  const source = list?.source_url ?? config?.source_url;
  return demo ? (
    <span className="inline-flex items-center gap-2 rounded-full bg-warn-soft px-3 py-1 text-sm font-bold text-warn">
      <span className="size-2 rounded-full bg-warn" aria-hidden="true" /> Demo data
    </span>
  ) : (
    <span className="inline-flex items-center gap-2 rounded-full bg-good-soft px-3 py-1 text-sm font-bold text-good">
      <span className="size-2 rounded-full bg-good" aria-hidden="true" /> Live: {source ? domain(source) : "GMP page"}
    </span>
  );
}

function RunButton({ className = "" }: { className?: string }) {
  const { start, canRun, phase } = useApp();
  const busy = phase === "starting" || phase === "running";
  return (
    <button className={`${btnPrimary} px-4 py-2.5 ${className}`} onClick={start} disabled={!canRun}>
      {busy ? "Researching…" : "Run research"}
    </button>
  );
}

const linkClass = ({ isActive }: { isActive: boolean }) =>
  `rounded-lg px-3 py-2 font-semibold transition ${isActive ? "bg-ink text-white" : "text-ink hover:bg-card-alt"}`;

export function Navbar() {
  const [open, setOpen] = useState(false);
  const location = useLocation();
  useEffect(() => setOpen(false), [location.pathname]);

  return (
    <header className="sticky top-0 z-40 border-b border-line bg-card/95 backdrop-blur supports-[backdrop-filter]:bg-card/85">
      <nav className={`${container} flex h-16 items-center gap-4`} aria-label="Main">
        <Link to="/" className="flex shrink-0 items-center gap-2.5 text-brand">
          <Logo />
          <span className="text-xl font-extrabold tracking-tight text-ink [font-variation-settings:'wdth'_118]">Proof desk</span>
        </Link>

        <ul className="ml-4 hidden items-center gap-1 lg:flex">
          {NAV.map((item) => (
            <li key={item.to}>
              <NavLink to={item.to} end={item.to === "/"} className={linkClass}>{item.label}</NavLink>
            </li>
          ))}
        </ul>

        <div className="ml-auto hidden items-center gap-4 lg:flex">
          <SourceBadge />
          <DemoSwitch />
          <RunButton />
        </div>

        <button
          className="ml-auto inline-flex items-center gap-2 rounded-lg border-2 border-ink px-3 py-1.5 font-bold lg:hidden"
          aria-expanded={open}
          aria-controls="mobile-menu"
          onClick={() => setOpen((o) => !o)}
        >
          <svg className="size-5" viewBox="0 0 20 20" aria-hidden="true" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round">
            {open ? <path d="M5 5l10 10M15 5L5 15" /> : <path d="M3 5.5h14M3 10h14M3 14.5h14" />}
          </svg>
          Menu
        </button>
      </nav>

      {open && (
        <div id="mobile-menu" className="border-t border-line bg-card lg:hidden">
          <div className={`${container} grid gap-4 py-4`}>
            <ul className="grid gap-1">
              {NAV.map((item) => (
                <li key={item.to}>
                  <NavLink to={item.to} end={item.to === "/"} className={(s) => `block ${linkClass(s)}`}>{item.label}</NavLink>
                </li>
              ))}
            </ul>
            <div className="flex flex-wrap items-center justify-between gap-3 border-t border-line pt-4">
              <SourceBadge />
              <DemoSwitch />
            </div>
            <RunButton className="w-full" />
          </div>
        </div>
      )}
    </header>
  );
}

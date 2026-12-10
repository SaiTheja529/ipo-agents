/** A round violet stamp with a tick: the "verified" mark the whole app is built around. */
export function Logo({ className = "size-9" }: { className?: string }) {
  return (
    <svg className={className} viewBox="0 0 40 40" aria-hidden="true">
      <g transform="rotate(-10 20 20)" fill="none" stroke="currentColor">
        <circle cx="20" cy="20" r="17" strokeWidth="3" />
        <circle cx="20" cy="20" r="12.5" strokeWidth="1.2" />
        <path d="M13.5 20.5l4.2 4.2 8.8-9.4" strokeWidth="3.2" strokeLinecap="round" strokeLinejoin="round" />
      </g>
    </svg>
  );
}

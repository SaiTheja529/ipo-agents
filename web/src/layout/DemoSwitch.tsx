import { useApp } from "../state";

export function DemoSwitch({ className = "" }: { className?: string }) {
  const { demo, setDemo, phase } = useApp();
  const busy = phase === "starting" || phase === "running";
  return (
    <label className={`inline-flex cursor-pointer items-center gap-2.5 font-semibold ${className}`}>
      <input type="checkbox" className="peer sr-only" checked={demo} disabled={busy} onChange={(e) => setDemo(e.target.checked)} />
      <span
        aria-hidden="true"
        className="relative h-6 w-11 rounded-full border-2 border-ink bg-card transition peer-checked:border-brand peer-checked:bg-brand peer-focus-visible:outline-3 peer-focus-visible:outline-offset-3 peer-focus-visible:outline-brand peer-disabled:opacity-50 [&>span]:transition peer-checked:[&>span]:translate-x-5 peer-checked:[&>span]:bg-white"
      >
        <span className="absolute left-0.5 top-0.5 size-4 rounded-full bg-ink" />
      </span>
      Demo mode
    </label>
  );
}

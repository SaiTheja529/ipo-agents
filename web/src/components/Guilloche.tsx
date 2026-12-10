/** The interlaced wave band printed along the top of Indian stamp paper. */
export function Guilloche({ className = "" }: { className?: string }) {
  const waves = Array.from({ length: 7 }, (_, i) => {
    const amp = 7 + i * 1.6;
    const phase = i * 9;
    let d = `M 0 ${24 + Math.sin(phase) * amp}`;
    for (let x = 4; x <= 480; x += 4) {
      d += ` L ${x} ${(24 + Math.sin((x + phase) / 11) * amp * Math.cos((x - phase) / 53)).toFixed(2)}`;
    }
    return <path key={i} d={d} />;
  });
  return (
    <svg className={`block w-full ${className}`} viewBox="0 0 480 48" preserveAspectRatio="none" aria-hidden="true">
      <defs>
        <pattern id="guilloche-tile" width="480" height="48" patternUnits="userSpaceOnUse">
          <g fill="none" stroke="currentColor" strokeWidth="0.6">{waves}</g>
        </pattern>
      </defs>
      <rect width="100%" height="100%" fill="url(#guilloche-tile)" />
    </svg>
  );
}

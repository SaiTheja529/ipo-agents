import type { CSSProperties, ReactNode } from "react";

interface Props {
  children: ReactNode;
  tone?: "violet" | "red";
  shape?: "box" | "round";
  tilt?: number;
  delay?: number;
  animate?: boolean;
  className?: string;
  label?: string;
}

/** A rubber stamp. When `animate` is set it lands once, like a hand stamping a page. */
export function Stamp({ children, tone = "violet", shape = "box", tilt = -4, delay = 0, animate = false, className = "", label }: Props) {
  const style = { "--tilt": `${tilt}deg`, animationDelay: `${delay}ms` } as CSSProperties;
  return (
    <span
      className={`stamp stamp--${tone} stamp--${shape} ${animate ? "stamp--land" : ""} ${className}`}
      style={style}
      role={label ? "img" : undefined}
      aria-label={label}
    >
      <span className="stamp__ink">{children}</span>
    </span>
  );
}

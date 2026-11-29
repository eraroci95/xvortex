import type { CSSProperties } from "react";

/** Concentric broken rings turning at different speeds: the sign-in screen's single decorative element. */
export function Vortex({ size = 320 }: { size?: number }) {
  const rings = [
    { r: 150, dash: "2 14", dur: 90, stroke: "var(--accent)", w: 1.5, reverse: false },
    { r: 124, dash: "60 40", dur: 60, stroke: "var(--sea)", w: 2, reverse: true },
    { r: 98, dash: "18 22", dur: 38, stroke: "var(--violet)", w: 2.5, reverse: false },
    { r: 72, dash: "90 30", dur: 26, stroke: "var(--accent)", w: 3, reverse: true },
    { r: 46, dash: "30 18", dur: 16, stroke: "var(--sea)", w: 3.5, reverse: false },
  ];
  return (
    <svg width={size} height={size} viewBox="-160 -160 320 320" role="img" aria-label="XVORTEX" className="max-w-full">
      {rings.map((ring) => (
        <circle
          key={ring.r}
          r={ring.r}
          fill="none"
          stroke={`rgb(${ring.stroke})`}
          strokeWidth={ring.w}
          strokeDasharray={ring.dash}
          strokeLinecap="round"
          opacity={0.9}
          className={`vortex-ring${ring.reverse ? " reverse" : ""}`}
          style={{ "--dur": `${ring.dur}s` } as CSSProperties}
        />
      ))}
      <circle r="9" fill="rgb(var(--accent))" />
    </svg>
  );
}

/** The same rings, still and small: the mark that sits next to the name in the sidebar and top bar. */
export function VortexMark({ size = 28 }: { size?: number }) {
  return (
    <svg width={size} height={size} viewBox="-20 -20 40 40" aria-hidden="true" focusable="false" className="shrink-0">
      <circle r="17" fill="none" stroke="rgb(var(--sea))" strokeWidth="2" strokeDasharray="22 12" strokeLinecap="round" />
      <circle r="11" fill="none" stroke="rgb(var(--violet))" strokeWidth="2.4" strokeDasharray="14 9" strokeLinecap="round" transform="rotate(70)" />
      <circle r="5.5" fill="none" stroke="rgb(var(--accent))" strokeWidth="2.8" strokeDasharray="9 5" strokeLinecap="round" transform="rotate(140)" />
      <circle r="1.6" fill="rgb(var(--accent))" />
    </svg>
  );
}

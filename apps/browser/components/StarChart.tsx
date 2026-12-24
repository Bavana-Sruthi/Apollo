import type { Reality } from "@/lib/nexus";

/** Small seeded generator: the same sky every time. */
function sequence(seed: number) {
  let a = seed >>> 0;
  return () => {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

const polar = (radius: number, degrees: number) => {
  const angle = ((degrees - 90) * Math.PI) / 180;
  return {
    x: +(500 + radius * Math.cos(angle)).toFixed(2),
    y: +(500 + radius * Math.sin(angle)).toFixed(2),
  };
};

/** Where a reality sits on the 1000 x 1000 chart, fixed by its ID. */
export function positionOf(id: string) {
  const random = sequence(Number(id.slice(2)) * 7919);
  return polar(170 + random() * 170, 200 + random() * 300);
}

const random = sequence(1708);
const STARS = Array.from({ length: 260 }, () => ({
  ...polar(Math.sqrt(random()) * 440, random() * 360),
  r: +(0.6 + random() ** 4 * 3).toFixed(2),
}));
// Join each of a few bright stars to its nearest unjoined neighbours.
const FIGURES = STARS.filter((star) => star.r > 2)
  .slice(0, 9)
  .map((first) => {
    const path = [first];
    for (let i = 0; i < 4; i++) {
      const last = path[path.length - 1];
      const next = STARS.filter((star) => !path.includes(star) && star.r > 0.7)
        .map((star) => ({ star, d: Math.hypot(star.x - last.x, star.y - last.y) }))
        .filter(({ d }) => d > 28)
        .sort((a, b) => a.d - b.d)[0];
      path.push(next.star);
    }
    return path.map(({ x, y }) => `${x},${y}`).join(" ");
  });

export default function StarChart({
  realities,
  chosen,
  onChoose,
}: {
  realities: Reality[];
  chosen?: string;
  onChoose: (reality: Reality) => void;
}) {
  return (
    <svg
      viewBox="0 0 1000 1000"
      className="h-full w-full overflow-visible"
      fill="none"
      stroke="var(--color-line)"
      role="group"
      aria-label="Chart of known realities"
    >
      <g strokeWidth="1" opacity="0.55">
        <circle cx="500" cy="500" r="492" strokeWidth="3" />
        <circle cx="500" cy="500" r="482" />
        <circle cx="500" cy="500" r="450" />
        <circle cx="500" cy="500" r="330" strokeDasharray="2 7" />
        <circle cx="500" cy="500" r="190" strokeDasharray="2 7" />
        <ellipse cx="560" cy="452" rx="330" ry="318" strokeWidth="0.8" />
        {Array.from({ length: 12 }, (_, i) => {
          const from = polar(60, i * 30);
          const to = polar(450, i * 30);
          return (
            <line key={i} x1={from.x} y1={from.y} x2={to.x} y2={to.y} strokeWidth="0.5" />
          );
        })}
        {Array.from({ length: 180 }, (_, i) => {
          const from = polar(i % 5 ? 471 : 456, i * 2);
          const to = polar(482, i * 2);
          return <line key={i} x1={from.x} y1={from.y} x2={to.x} y2={to.y} />;
        })}
      </g>
      <g strokeWidth="0.9" opacity="0.6">
        {FIGURES.map((points) => (
          <polyline key={points} points={points} />
        ))}
      </g>
      <g fill="var(--color-line)" stroke="none">
        {STARS.map((star, i) => (
          <circle key={i} cx={star.x} cy={star.y} r={star.r} />
        ))}
      </g>
      <g fontFamily="var(--font-engraved)" fontStyle="italic" fill="var(--color-line)" stroke="none">
        <circle cx="500" cy="500" r="5" />
        <text x="512" y="506" fontSize="20">
          here
        </text>
      </g>
      {realities.map((reality) => {
        const { x, y } = positionOf(reality.id);
        return (
          <g
            key={reality.id}
            role="button"
            tabIndex={0}
            aria-label={`Open ${reality.name}, ${reality.id}`}
            className="group cursor-pointer outline-none"
            transform={`translate(${x} ${y})`}
            onClick={() => onChoose(reality)}
            onKeyDown={(event) => {
              if (event.key === "Enter" || event.key === " ") {
                event.preventDefault();
                onChoose(reality);
              }
            }}
          >
            <circle r="46" fill="var(--color-chart)" stroke="none" opacity="0.85" />
            <circle
              r="30"
              stroke="var(--color-signal)"
              strokeWidth={chosen === reality.id ? 5 : 1.5}
              className="group-hover:stroke-[4] group-focus-visible:stroke-[4]"
            />
            <path
              d="M0-24 5-5 24 0 5 5 0 24-5 5-24 0-5-5Z"
              fill="var(--color-signal)"
              stroke="none"
            />
            <g
              stroke="var(--color-chart)"
              strokeWidth="7"
              paintOrder="stroke"
              strokeLinejoin="round"
              fill="var(--color-line)"
              textAnchor="middle"
            >
              <text y="66" fontSize="30" fontFamily="var(--font-engraved)">
                {reality.name}
              </text>
              <text y="94" fontSize="20" fontFamily="var(--font-dial)">
                {reality.id}
              </text>
            </g>
          </g>
        );
      })}
    </svg>
  );
}

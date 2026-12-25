import type { Atlas, Reality, Signal } from "@/lib/nexus";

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

/** The same places, moved along just enough that no two cover each other. */
function spread(ids: string[]) {
  const placed = new Map<string, { x: number; y: number }>();
  for (const id of [...ids].sort()) {
    let spot = positionOf(id);
    const free = () =>
      [...placed.values()].every(
        (other) => Math.hypot(other.x - spot.x, other.y - spot.y) > 118,
      );
    for (let turn = 1; turn < 60 && !free(); turn++)
      spot = polar(170 + ((turn * 61) % 250), turn * 137.5);
    placed.set(id, spot);
  }
  return placed;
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
  signal,
  atlas,
  way,
  inspecting = false,
  onChoose,
}: {
  realities: Reality[];
  chosen?: string;
  signal?: Signal | null;
  /** What has been found out about how the realities hang together. */
  atlas?: Atlas | null;
  /** A route to show, from one reality to the next. */
  way?: string[];
  /** Whether choosing a reality looks at it instead of opening it. */
  inspecting?: boolean;
  onChoose: (reality: Reality) => void;
}) {
  const places = spread(realities.map(({ id }) => id));
  const crowded = realities.length > 9;
  const target =
    signal?.state === "seeking" ? positionOf(signal.universe_id) : null;
  const locked = signal ? signal.done.length / signal.stages.length : 0;
  /** Bent towards the middle, so that two lines never lie on top of each other. */
  const thread = (a: string, b: string, bend = 0.25) => {
    const from = places.get(a);
    const to = places.get(b);
    if (!from || !to) return "";
    const x = (from.x + to.x) / 2 + (500 - (from.x + to.x) / 2) * bend;
    const y = (from.y + to.y) / 2 + (500 - (from.y + to.y) / 2) * bend;
    return `M${from.x} ${from.y}Q${x} ${y} ${to.x} ${to.y}`;
  };
  const strands = new Map<string, { a: string; b: string; kinds: Set<string> }>();
  for (const { a, b, kind } of atlas?.connections ?? []) {
    const strand = strands.get(`${a} ${b}`) ?? { a, b, kinds: new Set<string>() };
    strand.kinds.add(kind);
    strands.set(`${a} ${b}`, strand);
  }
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
      <g aria-hidden>
        {[...strands.values()].map(({ a, b, kinds }) => (
          <g key={`${a} ${b}`}>
            <path d={thread(a, b)} strokeWidth="1.5" strokeDasharray={kinds.has("origin") ? undefined : "1 6"} strokeLinecap="round" />
            {(kinds.has("double") || kinds.has("artifact")) && (
              <path d={thread(a, b, 0.42)} stroke="var(--color-signal)" strokeWidth={kinds.has("double") ? 2.5 : 1.2} />
            )}
          </g>
        ))}
        {way?.slice(1).map((next, n) => (
          <path key={next} d={thread(way[n], next)} stroke="var(--color-signal)" strokeWidth="5" />
        ))}
      </g>
      {realities.map((reality) => {
        const { x, y } = places.get(reality.id)!;
        const sealed = !!atlas && !atlas.open.includes(reality.id);
        return (
          <g
            key={reality.id}
            role="button"
            tabIndex={0}
            aria-label={`${inspecting ? "Look at" : "Open"} ${reality.name}, ${reality.id}`}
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
              strokeDasharray={inspecting && sealed ? "5 6" : undefined}
              className="group-hover:stroke-[4] group-focus-visible:stroke-[4]"
            />
            {atlas?.signals.includes(reality.id) && (
              <circle className="faint" r="41" stroke="var(--color-signal)" strokeWidth="3" strokeDasharray="1 9" strokeLinecap="round" />
            )}
            {reality.identity ? (
              <path
                d={reality.identity.sigil}
                transform="scale(.44) translate(-50 -50)"
                stroke="var(--color-signal)"
                strokeWidth="4.5"
                strokeLinecap="round"
                strokeLinejoin="round"
              />
            ) : (
              <path
                d="M0-24 5-5 24 0 5 5 0 24-5 5-24 0-5-5Z"
                fill="var(--color-signal)"
                stroke="none"
              />
            )}
            <g
              className={
                crowded
                  ? "opacity-0 group-hover:opacity-100 group-focus-visible:opacity-100"
                  : ""
              }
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
      {target && (
        <g stroke="var(--color-signal)" aria-hidden>
          <g className="hunting" style={{ opacity: 1 - locked * 0.8 }}>
            <line x1={target.x} y1="20" x2={target.x} y2="980" strokeWidth="1" strokeDasharray="3 9" />
            <line x1="20" y1={target.y} x2="980" y2={target.y} strokeWidth="1" strokeDasharray="3 9" />
          </g>
          <circle
            cx={target.x}
            cy={target.y}
            r={150 - locked * 115}
            strokeWidth="2"
            style={{ transition: "r 1.6s ease-out" }}
          />
          <circle
            className="turning"
            cx={target.x}
            cy={target.y}
            r={172 - locked * 118}
            strokeWidth="6"
            strokeDasharray="2 22"
            style={{
              transition: "r 1.6s ease-out",
              transformOrigin: `${target.x}px ${target.y}px`,
            }}
          />
          <circle className="faint" cx={target.x} cy={target.y} r={3 + locked * 9} fill="var(--color-signal)" />
        </g>
      )}
    </svg>
  );
}

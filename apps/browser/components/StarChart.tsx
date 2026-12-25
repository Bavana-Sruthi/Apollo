import { memo, type PointerEvent, useEffect, useMemo, useRef, useState } from "react";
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

/** How large each is drawn: the more there are, the smaller. */
const scaleFor = (count: number) => (count <= 12 ? 1 : Math.max(0.13, Math.sqrt(12 / count)));

/** The same places, moved along just enough that no two cover each other. Looks only at what is near, so that a thousand are no trouble. */
function spread(ids: string[]) {
  const apart = 150 * scaleFor(ids.length);
  const placed = new Map<string, { x: number; y: number }>();
  const cells = new Map<string, { x: number; y: number }[]>();
  const cell = (n: number) => Math.floor(n / apart);
  const free = (spot: { x: number; y: number }) => {
    for (let i = -1; i <= 1; i++)
      for (let j = -1; j <= 1; j++)
        for (const other of cells.get(`${cell(spot.x) + i} ${cell(spot.y) + j}`) ?? [])
          if (Math.hypot(other.x - spot.x, other.y - spot.y) <= apart) return false;
    return true;
  };
  const many = ids.length > 40;
  [...ids].sort().forEach((id, n) => {
    let spot = positionOf(id);
    if (many) spot = polar(90 + 340 * Math.sqrt((n + 0.5) / ids.length), n * 137.508); // a sunflower: evenly filled, whatever their number
    else for (let turn = 1; turn < 90 && !free(spot); turn++) spot = polar(170 + ((turn * 61) % 250), turn * 137.5);
    placed.set(id, spot);
    const key = `${cell(spot.x)} ${cell(spot.y)}`;
    cells.set(key, [...(cells.get(key) ?? []), spot]);
  });
  return placed;
}

const random = sequence(1708);
const STARS = Array.from({ length: 300 }, () => ({
  ...polar(Math.sqrt(random()) * 440, random() * 360),
  r: +(0.5 + random() ** 4 * 2.8).toFixed(2),
  warm: random() > 0.86,
}));
// Join each of a few bright stars to its nearest unjoined neighbours.
const FIGURES = STARS.filter((star) => star.r > 1.9)
  .slice(0, 9)
  .map((first) => {
    const path = [first];
    for (let i = 0; i < 4; i++) {
      const last = path[path.length - 1];
      const next = STARS.filter((star) => !path.includes(star) && star.r > 0.6)
        .map((star) => ({ star, d: Math.hypot(star.x - last.x, star.y - last.y) }))
        .filter(({ d }) => d > 28)
        .sort((a, b) => a.d - b.d)[0];
      path.push(next.star);
    }
    return path.map(({ x, y }) => `${x},${y}`).join(" ");
  });

/** The engraved plate and the sky behind it. Never changes, so it is drawn once. */
const Sky = memo(function Sky() {
  return (
    <>
      <defs>
        <radialGradient id="glass">
          <stop offset="0" stopColor="#1a2947" />
          <stop offset="0.72" stopColor="#101a30" />
          <stop offset="1" stopColor="#0a111f" />
        </radialGradient>
      </defs>
      <circle cx="500" cy="500" r="486" fill="url(#glass)" stroke="none" />
      <g stroke="var(--color-edge)" strokeWidth="1" opacity="0.75">
        <circle cx="500" cy="500" r="492" strokeWidth="2.5" stroke="var(--color-gold)" opacity="0.7" />
        <circle cx="500" cy="500" r="482" />
        <circle cx="500" cy="500" r="450" />
        <circle cx="500" cy="500" r="330" strokeDasharray="2 7" />
        <circle cx="500" cy="500" r="190" strokeDasharray="2 7" />
        <ellipse cx="560" cy="452" rx="330" ry="318" strokeWidth="0.8" stroke="var(--color-gold)" opacity="0.6" />
        {Array.from({ length: 12 }, (_, i) => {
          const from = polar(60, i * 30);
          const to = polar(450, i * 30);
          return <line key={i} x1={from.x} y1={from.y} x2={to.x} y2={to.y} strokeWidth="0.4" />;
        })}
        {Array.from({ length: 180 }, (_, i) => {
          const from = polar(i % 5 ? 471 : 456, i * 2);
          const to = polar(482, i * 2);
          return <line key={i} x1={from.x} y1={from.y} x2={to.x} y2={to.y} />;
        })}
      </g>
      <g className="drifting">
        <g stroke="var(--color-edge)" strokeWidth="0.7" opacity="0.6">
          {FIGURES.map((points) => (
            <polyline key={points} points={points} />
          ))}
        </g>
        <g stroke="none">
          {STARS.map((star, i) => (
            <circle key={i} cx={star.x} cy={star.y} r={star.r} fill={star.warm ? "var(--color-gold)" : "var(--color-ivory)"} opacity={star.r > 1.5 ? 0.9 : 0.6} />
          ))}
        </g>
      </g>
      <g fontFamily="var(--font-engraved)" fontStyle="italic" fill="var(--color-faded)" stroke="none">
        <circle cx="500" cy="500" r="4" />
        <text x="511" y="506" fontSize="20">here</text>
      </g>
    </>
  );
});

const WHOLE = { x: 0, y: 0, size: 1000 };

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
  const places = useMemo(() => spread(realities.map(({ id }) => id)), [realities]);
  const scale = scaleFor(realities.length);
  const crowded = realities.length > 12;
  const [view, setView] = useState(WHOLE);
  const frame = useRef<SVGSVGElement>(null);
  const drag = useRef<{ x: number; y: number; view: typeof WHOLE; moved: boolean } | null>(null);

  const zoom = (by: number, x = view.x + view.size / 2, y = view.y + view.size / 2) =>
    setView((now) => {
      const size = Math.min(1000, Math.max(110, now.size * by));
      if (size > 990) return WHOLE;
      const share = size / now.size;
      return { size, x: x - (x - now.x) * share, y: y - (y - now.y) * share };
    });
  const latest = useRef(zoom);
  useEffect(() => {
    latest.current = zoom;
  });
  // React listens to wheels in a way that cannot keep the page from scrolling.
  useEffect(() => {
    const svg = frame.current!;
    const turn = (event: WheelEvent) => {
      if (!event.ctrlKey && !crowded) return; // with few of them, the wheel is for the page
      event.preventDefault();
      const box = svg.getBoundingClientRect();
      const now = svg.viewBox.baseVal;
      latest.current(event.deltaY > 0 ? 1.18 : 1 / 1.18, now.x + ((event.clientX - box.left) / box.width) * now.width, now.y + ((event.clientY - box.top) / box.height) * now.height);
    };
    svg.addEventListener("wheel", turn, { passive: false });
    return () => svg.removeEventListener("wheel", turn);
  }, [crowded]);

  function move(event: PointerEvent<SVGSVGElement>) {
    const from = drag.current;
    if (!from || view.size > 990) return;
    const box = event.currentTarget.getBoundingClientRect();
    const [dx, dy] = [event.clientX - from.x, event.clientY - from.y];
    if (!from.moved && Math.hypot(dx, dy) < 5) return;
    if (!from.moved) event.currentTarget.setPointerCapture(event.pointerId);
    from.moved = true;
    setView({ ...from.view, x: from.view.x - (dx / box.width) * from.view.size, y: from.view.y - (dy / box.height) * from.view.size });
  }

  const target = signal?.state === "seeking" ? positionOf(signal.universe_id) : null;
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
  const strands = useMemo(() => {
    const found = new Map<string, { a: string; b: string; kinds: Set<string> }>();
    for (const { a, b, kind } of atlas?.connections ?? []) {
      const strand = found.get(`${a} ${b}`) ?? { a, b, kinds: new Set<string>() };
      strand.kinds.add(kind);
      found.set(`${a} ${b}`, strand);
    }
    return [...found.values()];
  }, [atlas]);
  const open = useMemo(() => new Set(atlas?.open), [atlas]);
  const signals = useMemo(() => new Set(atlas?.signals), [atlas]);
  // Whoever is pointed at comes to the front, so that no neighbour lies on its name.
  const [front, setFront] = useState<string | null>(null);
  const drawn = useMemo(() => {
    const top = front ?? chosen;
    return top ? [...realities.filter(({ id }) => id !== top), ...realities.filter(({ id }) => id === top)] : realities;
  }, [realities, front, chosen]);
  const last = realities.reduce<string | null>((best, one) => (one.last_visited && (!best || one.last_visited > best) ? one.last_visited : best), null);

  return (
    <div className="relative h-full w-full">
      <svg
        ref={frame}
        viewBox={`${view.x} ${view.y} ${view.size} ${view.size}`}
        className={`h-full w-full ${view.size > 990 ? "overflow-visible" : "cursor-grab touch-none rounded-full"}`}
        fill="none"
        stroke="var(--color-ivory)"
        role="group"
        aria-label="Chart of known realities"
        onPointerDown={(event) => {
          drag.current = { x: event.clientX, y: event.clientY, view, moved: false };
        }}
        onPointerMove={move}
        onPointerUp={() => setTimeout(() => (drag.current = null))}
        onClickCapture={(event) => {
          if (drag.current?.moved) event.stopPropagation();
        }}
      >
        <Sky />
        <g aria-hidden>
          {strands.map(({ a, b, kinds }) => (
            <g key={`${a} ${b}`}>
              <path d={thread(a, b)} stroke={kinds.has("origin") ? "var(--color-ivory)" : "var(--color-sky)"} strokeWidth={1.5 * Math.max(scale, 0.4)} strokeDasharray={kinds.has("origin") ? undefined : "1 6"} strokeLinecap="round" />
              {(kinds.has("double") || kinds.has("artifact")) && (
                <path d={thread(a, b, 0.42)} stroke="var(--color-sky)" strokeWidth={(kinds.has("double") ? 2.5 : 1.2) * Math.max(scale, 0.4)} />
              )}
            </g>
          ))}
          {way?.slice(1).map((next, n) => (
            <path key={next} d={thread(way[n], next)} stroke="var(--color-gold)" strokeWidth={5 * Math.max(scale, 0.4)} />
          ))}
        </g>
        {drawn.map((reality) => {
          const { x, y } = places.get(reality.id)!;
          const sealed = !!atlas && !open.has(reality.id);
          const here = chosen === reality.id;
          return (
            <g
              key={reality.id}
              role="button"
              tabIndex={0}
              aria-label={`${inspecting ? "Look at" : "Open"} ${reality.name}, ${reality.id}`}
              className="group outline-none"
              transform={`translate(${x} ${y}) scale(${scale})`}
              onPointerEnter={() => crowded && setFront(reality.id)}
              onClick={() => onChoose(reality)}
              onKeyDown={(event) => {
                if (event.key === "Enter" || event.key === " ") {
                  event.preventDefault();
                  onChoose(reality);
                }
              }}
            >
              <circle r="46" fill="var(--color-night)" stroke="none" opacity={crowded ? 0 : 0.85} />
              <circle
                r="30"
                fill={here ? "var(--color-raised)" : "none"}
                stroke="var(--color-gold)"
                strokeWidth={here ? 5 : 1.5}
                strokeDasharray={inspecting && sealed ? "5 6" : undefined}
                className="group-hover:stroke-[4] group-focus-visible:stroke-[6]"
              />
              {reality.last_visited && reality.last_visited === last && <circle r="37" stroke="var(--color-gold)" strokeWidth="0.8" />}
              {signals.has(reality.id) && (
                <circle className="faint" r="43" stroke="var(--color-sky)" strokeWidth="4" strokeDasharray="1 9" strokeLinecap="round" />
              )}
              {reality.identity ? (
                <path
                  d={reality.identity.sigil}
                  transform="scale(.44) translate(-50 -50)"
                  stroke="var(--color-gold)"
                  strokeWidth="4.5"
                  strokeLinecap="round"
                  strokeLinejoin="round"
                />
              ) : (
                <path d="M0-24 5-5 24 0 5 5 0 24-5 5-24 0-5-5Z" fill="var(--color-gold)" stroke="none" />
              )}
              <g
                className={crowded && !here && (scale * 1000) / view.size < 0.8 ? "pointer-events-none opacity-0 group-hover:opacity-100 group-focus-visible:opacity-100" : "pointer-events-none"}
                stroke="var(--color-night)"
                strokeWidth="7"
                paintOrder="stroke"
                strokeLinejoin="round"
                fill="var(--color-ivory)"
                textAnchor="middle"
                // Of one size on the screen, however small the mark it belongs to.
                transform={crowded ? `scale(${Math.max(0.5, (0.8 * view.size) / 1000 / scale)})` : undefined}
              >
                <text y="66" fontSize="30" fontFamily="var(--font-engraved)">{reality.name}</text>
                <text y="92" fontSize="17" fontFamily="var(--font-dial)" fill="var(--color-faded)">{reality.id}</text>
              </g>
            </g>
          );
        })}
        {target && (
          <g stroke="var(--color-gold)" aria-hidden>
            <g className="hunting" style={{ opacity: 1 - locked * 0.8 }}>
              <line x1={target.x} y1="20" x2={target.x} y2="980" strokeWidth="1" strokeDasharray="3 9" />
              <line x1="20" y1={target.y} x2="980" y2={target.y} strokeWidth="1" strokeDasharray="3 9" />
            </g>
            <circle cx={target.x} cy={target.y} r={150 - locked * 115} strokeWidth="2" style={{ transition: "r 1.6s ease-out" }} />
            <circle
              className="turning"
              cx={target.x}
              cy={target.y}
              r={172 - locked * 118}
              strokeWidth="6"
              strokeDasharray="2 22"
              style={{ transition: "r 1.6s ease-out", transformOrigin: `${target.x}px ${target.y}px` }}
            />
            <circle className="faint" cx={target.x} cy={target.y} r={3 + locked * 9} fill="var(--color-gold)" />
          </g>
        )}
      </svg>
      {(crowded || view.size < 990) && (
        <div className="absolute right-6 bottom-6 flex border border-rule bg-panel">
          <button type="button" aria-label="Closer" className="size-10 text-title leading-none hover:text-gold" onClick={() => zoom(0.7)}>+</button>
          <button type="button" aria-label="Further away" className="size-10 border-l border-rule text-title leading-none hover:text-gold disabled:opacity-40" disabled={view.size > 990} onClick={() => zoom(1 / 0.7)}>−</button>
        </div>
      )}
    </div>
  );
}

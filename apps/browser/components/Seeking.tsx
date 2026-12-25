import { useEffect, useRef } from "react";
import type { Reality, Signal } from "@/lib/nexus";

const STAGES: Record<string, string> = {
  ground: "Laws",
  order: "Order",
  past: "Memory",
  wires: "Wires",
  inspection: "Coherence",
};
const NOW: Record<string, string> = {
  ground: "Something is there. Finding out what holds it up.",
  order: "Listening for who is in charge.",
  past: "Asking what they remember.",
  wires: "Following their wires.",
  inspection: "Making sure it holds together before anyone steps in.",
};

/** What the instrument shows between asking for a reality and standing at its door. */
export default function Seeking({
  signal,
  found,
  onEnter,
  onRelease,
  onAgain,
  onBack,
}: {
  signal: Signal;
  /** The reality, once it can be entered. */
  found: Reality | null;
  onEnter: (reality: Reality) => void;
  onRelease: () => void;
  onAgain: () => void;
  onBack: () => void;
}) {
  const heading = useRef<HTMLHeadingElement>(null);
  const over = signal.state !== "seeking";
  useEffect(() => heading.current?.focus(), [over]);

  return (
    <div>
      <p className="font-dial text-xs">
        {signal.universe_id}
        {signal.wish && <span className="ml-4 opacity-80">“{signal.wish}”</span>}
      </p>
      <h1
        ref={heading}
        tabIndex={-1}
        className="mt-3 max-w-[14ch] text-4xl leading-[1.05] text-balance italic outline-none sm:text-6xl"
      >
        {found ? (
          <span className="reading block">{found.name}</span>
        ) : signal.state === "lost" ? (
          "The signal broke up."
        ) : (
          "Something is answering."
        )}
      </h1>

      <ol className="mt-7 flex max-w-xl font-dial text-[0.7rem]" aria-label="How much of it has come through">
        {signal.stages.map((stage) => {
          const done = found || signal.done.includes(stage);
          const here = signal.state === "seeking" && signal.stage === stage;
          return (
            <li
              key={stage}
              aria-current={here ? "step" : undefined}
              className={`flex-1 border-t-4 pt-2 ${done ? "border-signal" : here ? "faint border-signal/60" : "border-line/30"}`}
            >
              {STAGES[stage] ?? stage}
              {done && <span className="sr-only"> (clear)</span>}
            </li>
          );
        })}
      </ol>
      <p role="status" className="mt-4 min-h-7 text-lg">
        {found
          ? found.tagline
          : signal.state === "lost"
            ? signal.problem
            : NOW[signal.stage]}
      </p>

      <div className="mt-5 flex flex-wrap items-center gap-x-6 gap-y-3">
        {found && (
          <button
            className="bg-signal px-6 py-3 text-xl text-chart-deep hover:bg-line"
            onClick={() => onEnter(found)}
          >
            Step through
          </button>
        )}
        {signal.state === "lost" && (
          <button
            className="bg-signal px-6 py-3 text-xl text-chart-deep hover:bg-line"
            onClick={onAgain}
          >
            Listen again
          </button>
        )}
        <button
          className="border border-line/60 px-6 py-3 text-xl hover:border-signal"
          onClick={over ? onBack : onRelease}
        >
          {over ? "Back to the chart" : "Let it go"}
        </button>
      </div>

      <ul className="mt-7 min-h-72 max-w-xl space-y-2 text-xl leading-snug italic" aria-label="Readings">
        {signal.readings.slice(-5).map((line) => (
          <li key={line} className="reading">
            {line}
          </li>
        ))}
      </ul>
    </div>
  );
}

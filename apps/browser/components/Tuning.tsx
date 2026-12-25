import { useEffect, useState } from "react";
import { type Progress, useProgress } from "@/lib/nexus";
import { Button } from "./ui";

/** Characters in a page of usual length. Only says how far the needle goes. */
const USUAL = 3400;
const STAGES = ["Its turn", "Words", "Canon"] as const;

function read(progress?: Progress): [number, number, string] {
  if (!progress || progress.stage === "waiting") return [0, 0.03, progress ? "Another page is coming in first." : "Listening."];
  if (progress.stage === "canon") return [2, 0.94, "Checking it against what is known to be true there."];
  const share = progress.characters / USUAL;
  return [1, 0.08 + 0.8 * (1 - Math.exp(-1.6 * share)), progress.characters ? `${progress.characters.toLocaleString("en")} characters received.` : "Someone is there. Waiting for the first word."];
}

/** A page being written, as a dial being tuned: the needle stands where the page really is. */
export default function Tuning({ reality, address, again, onLetGo }: {
  reality: string;
  address: string;
  /** A new edition of a page that already exists. */
  again?: boolean;
  onLetGo: () => void;
}) {
  const progress = useProgress((all) => all[`${reality} ${address}`]);
  const [stage, share, said] = read(progress);
  const [long, setLong] = useState(false);
  useEffect(() => {
    const timer = setTimeout(() => setLong(true), 75_000);
    return () => clearTimeout(timer);
  }, []);
  return (
    <div className="tuning flex h-full flex-col justify-center gap-10 overflow-auto bg-night px-8 font-engraved text-ivory sm:px-16">
      <div className="relative h-16 max-w-4xl" aria-hidden>
        <div className="absolute inset-x-0 bottom-0 h-8 opacity-60" style={{ background: "repeating-linear-gradient(90deg, var(--color-edge) 0 1px, transparent 1px 12px)" }} />
        <div className="absolute inset-x-0 bottom-0 h-14 opacity-70" style={{ background: "repeating-linear-gradient(90deg, var(--color-edge) 0 1.5px, transparent 1.5px 60px)" }} />
        <div className="absolute inset-0 transition-transform duration-1000 ease-out" style={{ transform: `translateX(${share * 100}%)` }}>
          <div className="faint absolute -top-2 -bottom-3 left-0 w-[3px] bg-gold" />
        </div>
      </div>
      <div>
        <h2 className="text-4xl text-balance break-words italic sm:text-5xl">Tuning in {address}</h2>
        <p className="mt-4 max-w-[52ch] text-body">
          {again
            ? "Listening for another edition. The one you were reading is kept."
            : "Nobody from here has opened this page before. The first look takes a little while. After that it stays as you found it."}
        </p>
        <ol className="mt-7 flex max-w-md gap-2 font-dial text-dial" aria-label="How far along it is">
          {STAGES.map((name, n) => (
            <li key={name} aria-current={n === stage ? "step" : undefined} className={`flex-1 border-t-2 pt-2 ${n < stage ? "border-gold" : n === stage ? "border-gold text-ivory" : "border-rule text-faded"}`}>{name}</li>
          ))}
        </ol>
        <p role="status" className="mt-4 min-h-7 text-body text-sky italic">{said}</p>
        {long && <p className="settle mt-1 max-w-[52ch] text-note text-faded">This one is taking its time. The model may be on the processor, which is slower. You can go somewhere else meanwhile, and it will be here when you come back.</p>}
        <Button kind="quiet" className="mt-5" onClick={onLetGo}>Let it go</Button>
      </div>
    </div>
  );
}

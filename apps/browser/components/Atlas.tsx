import { useEffect, useState } from "react";
import { type Atlas as Map, getRoute, listen, NexusError, type Reality, type Stray, unseal } from "@/lib/nexus";
import Trace from "./Trace";

const KINDS = { touch: "Beside it", double: "Somebody", artifact: "Something", parallel: "The same, twice", origin: "By way of it" };

/** Beside the chart: what is known of how the realities hang together, one of them at a time. */
export default function Atlas({
  atlas,
  realities,
  chosen,
  onChoose,
  onOpen,
  onChange,
  onRoute,
  onJournal,
  onBack,
}: {
  atlas: Map;
  realities: Reality[];
  chosen: Reality | null;
  onChoose: (id: string | null) => void;
  onOpen: (reality: Reality) => void;
  onChange: () => Promise<unknown>;
  onRoute: (way: string[]) => void;
  onJournal: () => void;
  onBack: () => void;
}) {
  const [heard, setHeard] = useState<{ from: string; stray: Stray } | null>(null);
  const [note, setNote] = useState("");
  const [towards, setTowards] = useState("");
  const nameOf = (id: string) => realities.find((one) => one.id === id)?.name ?? id;

  useEffect(() => {
    if (!chosen || !towards || towards === chosen.id) return onRoute([]);
    let current = true;
    getRoute(chosen.id, towards).then(({ way }) => {
      if (!current) return;
      onRoute(way ?? []);
      setNote(way ? "" : "No way between them is known.");
    }, () => {});
    return () => {
      current = false;
    };
  }, [chosen, towards, onRoute]);

  const near = chosen ? atlas.connections.filter(({ a, b }) => a === chosen.id || b === chosen.id) : [];
  const sealed = chosen && !atlas.open.includes(chosen.id);
  const signal = chosen && atlas.signals.includes(chosen.id);

  async function hearIt() {
    try {
      const { heard: stray } = await listen(chosen!.id);
      if (stray) setHeard({ from: chosen!.id, stray });
      else setNote("It has stopped.");
      await onChange();
    } catch (error) {
      setNote(error instanceof NexusError ? error.message : "Only noise.");
    }
  }

  const button = "border border-line/60 px-5 py-2.5 text-lg hover:border-signal";
  return (
    <section aria-label="Atlas" className="max-w-xl">
      <h1 className="text-4xl italic sm:text-5xl">{chosen ? chosen.name : "How it hangs together"}</h1>
      <p className="mt-3 max-w-[46ch] text-xl leading-snug">
        {chosen
          ? chosen.tagline
          : atlas.connections.length
            ? "What you have found out so far. Choose a reality on the chart."
            : atlas.signals.length
              ? "Every reality by itself, as far as anybody knows. One of them is flickering."
              : "Every reality by itself, as far as anybody knows."}
      </p>

      {chosen && (
        <div className="mt-6 flex flex-wrap gap-3">
          <button className="bg-signal px-5 py-2.5 text-lg text-chart-deep hover:bg-line" onClick={() => onOpen(chosen)}>
            Open portal
          </button>
          {signal && <button className={button} onClick={hearIt}>Listen</button>}
          {sealed && (
            <button className={button} onClick={() => unseal(chosen.id).then(onChange, () => setNote("It would not open."))}>
              Let it be reached
            </button>
          )}
        </div>
      )}
      {sealed && (
        <p className="mt-3 max-w-[46ch] text-lg italic">
          It is sealed: nothing gets in or out. Nothing in it will change if you let it be reached, but it cannot be sealed again.
        </p>
      )}
      {signal && !heard && <p className="mt-3 text-lg italic">Something is coming from there that is not of it.</p>}

      {heard && heard.from === chosen?.id && (
        <div className="reading mt-6 border-l-2 border-signal pl-5">
          <Trace sigil={heard.stray.sigil} text={heard.stray.text} />
          <button className="mt-2 text-lg underline underline-offset-4" onClick={onJournal}>It is in your journal</button>
        </div>
      )}

      {near.length > 0 && (
        <ul className="mt-6 space-y-3 text-lg" aria-label="Connections">
          {near.map((one, n) => {
            const other = one.a === chosen!.id ? one.b : one.a;
            return (
              <li key={n}>
                <button className="italic underline underline-offset-4 hover:text-signal" onClick={() => onChoose(other)}>{nameOf(other)}</button>
                <span className="ml-3 font-dial text-[0.65rem]">{KINDS[one.kind]}</span>
                <p className="max-w-[52ch] leading-snug">{one.said}</p>
              </li>
            );
          })}
        </ul>
      )}
      {chosen && atlas.connections.length > 1 && (
        <label className="mt-6 flex flex-wrap items-baseline gap-3 text-lg">
          The way from here to
          <select value={towards} onChange={(event) => setTowards(event.target.value)} className="border-b border-line bg-chart px-1 py-1">
            <option value="">...</option>
            {realities.filter(({ id }) => id !== chosen.id && atlas.connections.some(({ a, b }) => a === id || b === id)).map(({ id, name }) => (
              <option key={id} value={id}>{name}</option>
            ))}
          </select>
        </label>
      )}
      <p role="status" className="mt-4 min-h-7 text-lg">{note}</p>
      <div className="mt-2 flex flex-wrap gap-6 text-lg">
        {chosen && <button className="underline underline-offset-4" onClick={() => onChoose(null)}>Step back from the chart</button>}
        <button className="underline underline-offset-4" onClick={onBack}>Back to the door</button>
      </div>
    </section>
  );
}

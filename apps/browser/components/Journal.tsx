"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { conclude, getJournal, type Journal as Pages, keepNotes, NexusError, tell, type Thread } from "@/lib/nexus";
import { Mark } from "./Trace";

const FADED: Record<string, string> = {
  fades: "The ink fades as it dries.",
  early: "The pen will not write that. Nobody could know it yet.",
};

/** What a visitor has kept that did not belong where it was, and what they make of it. */
export default function Journal({ onVisit }: {
  /** Follows an address of the form `host, U-00000`, if that is possible from here. */
  onVisit?: (reality: string, address?: string) => void;
}) {
  const [pages, setPages] = useState<Pages | null>(null);
  const [problem, setProblem] = useState("");
  const [open, setOpen] = useState<number | null>(null);
  const [notes, setNotes] = useState<string | null>(null);
  const here = useRef(true);

  const read = useCallback(
    () =>
      getJournal().then(
        (found) => {
          if (!here.current) return;
          setPages(found);
          setNotes((mine) => mine ?? found.notes);
          setOpen((shown) => shown ?? found.threads[0]?.number ?? null);
        },
        (error) => here.current && setProblem(error instanceof NexusError ? error.message : "The journal will not open."),
      ),
    [],
  );
  useEffect(() => {
    here.current = true;
    read();
    return () => {
      here.current = false;
    };
  }, [read]);

  useEffect(() => {
    if (notes === null || notes === pages?.notes) return;
    const timer = setTimeout(() => keepNotes(notes).catch(() => {}), 700);
    return () => clearTimeout(timer);
  }, [notes, pages?.notes]);

  const thread = pages?.threads.find(({ number }) => number === open);
  return (
    <main className="h-full overflow-auto bg-[#e6e0cf] font-engraved text-[#2a2723]">
      <div className="mx-auto grid max-w-6xl gap-x-14 gap-y-8 px-6 py-9 sm:px-12 lg:grid-cols-[1fr_17rem]">
        <div className="min-w-0">
          <h1 className="text-3xl italic">Things that were in the wrong place</h1>
          {problem && <p role="alert" className="mt-4 text-lg">{problem}</p>}
          {pages?.threads.length === 0 && (
            <p className="mt-5 max-w-[52ch] text-xl leading-snug">
              Nothing yet, and there is no need to look. If something on a page does not belong to it, touch it, and it will be here.
            </p>
          )}
          {(pages?.threads.length ?? 0) > 1 && (
            <nav aria-label="Threads" className="mt-6 flex flex-wrap gap-x-6 gap-y-2 text-lg">
              {pages!.threads.map((one) => (
                <button key={one.number} aria-pressed={one.number === open} onClick={() => setOpen(one.number)}
                  className={`flex items-center gap-2 py-1 ${one.number === open ? "italic underline underline-offset-4" : ""}`}>
                  <Mark sigil={one.sigil} size={24} />
                  {one.title}
                </button>
              ))}
            </nav>
          )}
          {thread && <Page key={thread.number} thread={thread} onChange={read} onVisit={onVisit} />}
        </div>
        <label className="block text-lg italic">
          In your own hand
          <textarea
            value={notes ?? ""}
            maxLength={20000}
            onChange={(event) => setNotes(event.target.value)}
            spellCheck={false}
            className="mt-2 block h-[60vh] w-full resize-y border-0 border-l-2 border-[#2a2723]/40 bg-transparent py-1 pl-4 text-lg leading-7 not-italic"
          />
        </label>
      </div>
    </main>
  );
}

function Page({ thread, onChange, onVisit }: { thread: Thread; onChange: () => Promise<unknown>; onVisit?: (reality: string, address?: string) => void }) {
  const [ink, setInk] = useState("");
  const [struck, setStruck] = useState<Record<string, boolean>>(() =>
    JSON.parse(localStorage.getItem(`struck ${thread.number}`) ?? "{}"),
  );
  const asked = useRef(thread.told);

  // The model is asked for a few words about the object, once, and nothing waits for them.
  useEffect(() => {
    if (asked.current) return;
    asked.current = true;
    tell(thread.number).then(onChange, () => {});
  }, [thread.number, onChange]);

  function strike(what: string) {
    const next = { ...struck, [what]: !struck[what] };
    setStruck(next);
    localStorage.setItem(`struck ${thread.number}`, JSON.stringify(next));
  }

  async function write(answer: string) {
    setInk("");
    try {
      const { ink: result } = await conclude(thread.number, answer);
      if (result === "holds") await onChange();
      else setInk(FADED[result]);
    } catch (error) {
      setInk(error instanceof NexusError ? error.message : "That did not work.");
    }
  }

  /** Addresses in a clue can be followed. */
  const linked = (text: string) =>
    text.split(/(\S+\.\S+(?=, U-\d{5})|U-\d{5})/).map((part, i, all) => {
      const place = /^U-\d{5}$/.test(part) ? part : /^U-\d{5}$/.test(all[i + 2] ?? "") && i % 2 ? all[i + 2] : null;
      if (!onVisit || !place) return part;
      return (
        <button key={i} className="underline decoration-dotted underline-offset-4" onClick={() => onVisit(place, part === place ? undefined : part)}>
          {part}
        </button>
      );
    });

  const words = (items: string[], label: string) => (
    <ul aria-label={label} className="flex flex-wrap gap-x-5 gap-y-1">
      {items.map((item) => (
        <li key={item}>
          <button aria-pressed={!!struck[item]} title="Strike out" onClick={() => strike(item)}
            className={`py-0.5 text-left ${struck[item] ? "line-through opacity-50" : ""}`}>
            {item}
          </button>
        </li>
      ))}
    </ul>
  );

  return (
    <article className="mt-8">
      <header className="flex items-start gap-5">
        <Mark sigil={thread.sigil} size={72} />
        <div>
          <h2 className="text-2xl italic">{thread.title}</h2>
          <p className="mt-1 max-w-[52ch] text-lg leading-snug">
            {thread.account || `It is ${thread.artifact}.`}
          </p>
          {thread.whisper && <p className="mt-1 text-lg line-through opacity-60">{thread.whisper}</p>}
        </div>
      </header>

      {thread.stages.map((stage) => {
        const found = thread.found.filter((one) => one.stage === stage.n);
        return (
          <section key={stage.n} className="mt-9 border-t border-[#2a2723]/40 pt-5">
            {stage.begun && <h3 className="max-w-[60ch] text-xl leading-snug">{linked(stage.question)}</h3>}
            {stage.begun && stage.answer === null && stage.lists.length > 0 && (
              <div className="mt-3 space-y-2 text-lg">
                {words(stage.options, "Who it could be")}
                {words(stage.lists[0], "Habits")}
                {words(stage.lists[1], "Marks")}
              </div>
            )}
            {!found.length && stage.leads.map((lead) => <p key={lead} className="mt-2 text-lg italic">{linked(lead)}</p>)}
            <ul className="mt-4 space-y-3">
              {found.map((one) => (
                <li key={one.n} className="border-l-2 border-[#2a2723]/40 pl-4">
                  <p className="max-w-[62ch] text-lg leading-snug italic">{linked(one.text)}</p>
                  <p className="mt-0.5 font-dial text-[0.65rem]">
                    {{ page: `On ${one.host}`, letter: `With a letter from ${one.host}`, search: "In a search", signal: "Heard" }[one.channel]}, {one.universe_id}
                    {one.found_on !== null && `, on day ${(one.found_on % 365) + 1} there`}
                  </p>
                </li>
              ))}
            </ul>
            {stage.answer !== null ? (
              <p className="mt-4 text-2xl">{stage.answer}.</p>
            ) : (
              stage.begun && stage.options.length > 0 && (
                <div className="mt-5">
                  <p className="text-lg">Write down that it is</p>
                  <div className="mt-2 flex flex-wrap gap-3">
                    {stage.options.map((option) => (
                      <button key={option} onClick={() => write(option)} className="border border-[#2a2723] px-4 py-2 text-lg hover:bg-[#2a2723] hover:text-[#e6e0cf]">
                        {option}
                      </button>
                    ))}
                  </div>
                </div>
              )
            )}
          </section>
        );
      })}
      <p role="status" className="mt-4 min-h-7 text-lg italic">{ink}</p>
      {thread.opened && (
        <p className="mt-2 text-xl">
          It answered. {linked(thread.opened)}
        </p>
      )}
    </article>
  );
}

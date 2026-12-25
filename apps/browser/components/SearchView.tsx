"use client";

import { type FormEvent, type MouseEvent, useCallback, useEffect, useRef, useState } from "react";
import {
  expectVisit,
  type Finding,
  getSearches,
  keep,
  NexusError,
  type RealityDetail,
  type SearchAnswer,
  search,
  searchFurther,
  type SearchEntry,
  useProgress,
} from "@/lib/nexus";
import { useSession } from "@/stores/session";
import { Sigil } from "./Realities";
import Trace from "./Trace";

/** Realities written by hand have no colours of their own. */
const PLAIN = ["#ece7d6", "#241d2b", "#7a2436", "#b9ad8c", "#ddd6bf"] as const;
/** How long a pointer rests on a result before it counts as interest. */
const REST = 250;

const explain = (error: unknown) =>
  error instanceof NexusError ? error.message : "That did not work.";

/** The search engine of one reality. Mount it with a key per query. An empty query is its front page. */
export default function SearchView({
  reality,
  detail,
  query,
  onHover,
}: {
  reality: string;
  detail: RealityDetail | null;
  query: string;
  onHover: (address: string) => void;
}) {
  const { go } = useSession.getState();
  const [answer, setAnswer] = useState<SearchAnswer | null>(null);
  const [past, setPast] = useState<SearchEntry[] | null>(null);
  const [further, setFurther] = useState(false);
  const [problem, setProblem] = useState("");
  const [kept, setKept] = useState<number[]>([]);
  const current = useRef(true);
  const progress = useProgress((all) => all[`${reality} ?${query}`]);
  const [ground, ink, accent, , panel] = detail?.identity?.palettes[0] ?? PLAIN;

  const lookFurther = useCallback(async () => {
    setFurther(true);
    setProblem("");
    try {
      const more = await searchFurther(reality, query);
      if (current.current) setAnswer(more);
    } catch (error) {
      if (current.current) setProblem(explain(error));
    } finally {
      if (current.current) setFurther(false);
    }
  }, [reality, query]);

  useEffect(() => {
    current.current = true;
    if (query) {
      const ask = () =>
        search(reality, query).then(
          (found) => {
            if (!current.current) return;
            setAnswer(found);
            if (found.indexing) ask();
            else if (found.reach === "now") lookFurther();
          },
          (error) => current.current && setProblem(explain(error)),
        );
      ask();
    } else {
      getSearches(reality).then(
        (found) => current.current && setPast(found),
        (error) => current.current && setProblem(explain(error)),
      );
    }
    return () => {
      current.current = false;
    };
  }, [reality, query, lookFurther]);

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const asked = String(new FormData(event.currentTarget).get("query")).trim();
    if (asked) go(`?${asked}`);
  }

  const shown = answer?.results ?? [];
  return (
    <main
      className="h-full overflow-auto font-engraved"
      style={{ background: ground, color: ink }}
    >
      <div className="max-w-3xl px-5 py-7 sm:px-12 sm:py-10">
        <form onSubmit={submit} role="search" className="flex flex-wrap items-center gap-x-5 gap-y-3">
          <h1 className="flex items-center gap-3 text-3xl italic" style={{ color: accent }}>
            {detail && <Sigil reality={detail} size={30} />}
            Oracle
          </h1>
          <span className="flex min-w-60 flex-1">
            <input
              name="query"
              type="search"
              aria-label={`Search ${detail?.name ?? reality}`}
              defaultValue={query}
              maxLength={200}
              autoComplete="off"
              autoFocus={!query}
              className="min-w-0 flex-1 border-2 px-3 py-2 text-lg"
              style={{ borderColor: ink, background: panel, color: ink }}
            />
            <button className="px-5 py-2 text-lg" style={{ background: ink, color: ground }}>
              Search
            </button>
          </span>
        </form>

        {problem && (
          <p role="alert" className="mt-6 border-l-4 pl-4 text-lg" style={{ borderColor: accent }}>
            {problem}
          </p>
        )}

        {!query && (
          <section className="mt-10">
            <p className="max-w-[48ch] text-xl">
              {detail && `Everything ${detail.name} has put on its wires, as far as anyone has heard.`}
            </p>
            {!!past?.length && (
              <>
                <h2 className="mt-8 text-lg italic">Looked for before</h2>
                <ul className="mt-2">
                  {past.map((each) => (
                    <li key={each.query}>
                      <button
                        className="py-1.5 text-left text-xl underline decoration-1 underline-offset-4"
                        style={{ color: accent }}
                        onClick={() => go(`?${each.query}`)}
                      >
                        {each.query}
                      </button>
                    </li>
                  ))}
                </ul>
              </>
            )}
          </section>
        )}

        {answer && (
          <>
            <p className="mt-6 font-dial text-[0.7rem]">
              {answer.indexing
                ? "Still reading through the archive. More will appear."
                : shown.length === 0
                ? "Nothing is known about that yet."
                : `${shown.length}${shown.length === 20 ? " nearest" : ""} ${shown.length === 1 ? "page" : "pages"} in ${answer.seconds} s`}
            </p>
            {answer.also.length > 0 && (
              <p className="mt-2 text-lg">
                Around here also:{" "}
                {answer.also.map((name, i) => (
                  <span key={name}>
                    {i > 0 && ", "}
                    <button className="italic underline underline-offset-4" style={{ color: accent }}
                      onClick={() => go(`?${name}`)}>
                      {name}
                    </button>
                  </span>
                ))}
              </p>
            )}
            {answer.strays?.map((stray) => (
              <section key={stray.n} aria-label="No address" className={`mt-7 ${kept.includes(stray.n) ? "opacity-60" : "faint"}`}>
                <p className="mb-1 font-dial text-[0.7rem]">No address. It was not here a moment ago.</p>
                <Trace sigil={stray.sigil} text={stray.text}>
                  <button className="mt-1 underline underline-offset-4" style={{ color: accent }} disabled={kept.includes(stray.n)}
                    onClick={() => keep(stray).then(() => setKept([...kept, stray.n]), () => {})}>
                    {kept.includes(stray.n) ? "It is in your journal now" : "Keep it"}
                  </button>
                </Trace>
              </section>
            ))}
            <ol className="mt-7 space-y-7" aria-label="Results">
              {shown.map((finding) => (
                <Result key={finding.address} reality={reality} finding={finding} accent={accent} onHover={onHover} />
              ))}
            </ol>
          </>
        )}

        <div role="status" className="mt-9 text-lg italic">
          {further &&
            `Listening further out, where nobody has looked. ${progress?.characters ? `${progress.characters.toLocaleString("en")} characters received.` : ""}`}
        </div>
        {answer && !further && (answer.reach === "offer" || answer.reach === "now") && (
          <button className="border-2 px-5 py-2.5 text-lg" style={{ borderColor: ink }} onClick={lookFurther}>
            {problem ? "Try again" : "Look further out"}
          </button>
        )}
      </div>
    </main>
  );
}

function Result({
  reality,
  finding,
  accent,
  onHover,
}: {
  reality: string;
  finding: Finding;
  accent: string;
  onHover: (address: string) => void;
}) {
  const { go, openTab } = useSession.getState();
  const { address } = finding;
  const resting = useRef<ReturnType<typeof setTimeout>>(undefined);
  useEffect(() => () => clearTimeout(resting.current), []);

  function open(event: MouseEvent) {
    event.preventDefault();
    if (event.button === 1 || event.ctrlKey || event.metaKey) openTab(address, undefined, false);
    else if (event.button === 0) go(address);
  }
  function point() {
    onHover(address);
    clearTimeout(resting.current);
    if (!finding.opened) resting.current = setTimeout(() => expectVisit(reality, address), REST);
  }
  function leave() {
    onHover("");
    clearTimeout(resting.current);
  }

  return (
    <li>
      <a
        href={`elsewhere://${address}`}
        onClick={open}
        onAuxClick={open}
        onMouseEnter={point}
        onFocus={point}
        onMouseLeave={leave}
        onBlur={leave}
        className="text-2xl leading-tight underline decoration-1 underline-offset-4"
        style={{ color: accent }}
      >
        {finding.title}
      </a>
      <p className="mt-1 font-dial text-[0.7rem] break-words">
        {address}
        {finding.site_name !== finding.title && ` · ${finding.site_name}`}
      </p>
      <p className="mt-1.5 max-w-[62ch] text-lg leading-snug">
        {finding.excerpt.map((part, i) =>
          part.hit ? (
            <mark key={i} className="bg-transparent font-bold text-inherit">
              {part.text}
            </mark>
          ) : (
            part.text
          ),
        )}
      </p>
    </li>
  );
}

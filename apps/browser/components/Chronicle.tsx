"use client";

import { type ReactNode, useCallback, useEffect, useRef, useState } from "react";
import {
  type Chronicle as Pages,
  type Development,
  type Domain,
  getChronicle,
  imagineFurther,
  NexusError,
  type RealityDetail,
  type WorldTime,
  windClock,
} from "@/lib/nexus";
import { useSession } from "@/stores/session";
import { Sigil } from "./Realities";

const PLAIN = ["#ece7d6", "#241d2b", "#7a2436", "#b9ad8c", "#ddd6bf"] as const;
const FIELDS: [Domain, string][] = [
  ["economy", "Trade"],
  ["politics", "Rule"],
  ["culture", "Manners"],
  ["technology", "Works"],
  ["environment", "Land"],
];
/** World days in one real day. */
const PACES: [number, string][] = [
  [1, "a day a day"],
  [24, "a day an hour"],
  [120, "a season a day"],
  [365, "a year a day"],
];

const explain = (error: unknown) =>
  error instanceof NexusError ? error.message : "That did not work.";

/** What has happened in a reality since it was found, and the clock it happens by. */
export default function Chronicle({
  reality,
  detail,
  time,
  onTime,
}: {
  reality: string;
  detail: RealityDetail | null;
  time: WorldTime | null;
  onTime: (time: WorldTime) => void;
}) {
  const { go } = useSession.getState();
  const [domain, setDomain] = useState<Domain | undefined>();
  const [pages, setPages] = useState<Pages | null>(null);
  const [busy, setBusy] = useState(false);
  const [listening, setListening] = useState(false);
  const [problem, setProblem] = useState("");
  const here = useRef(true);
  const asked = useRef(false);
  const [ground, ink, accent, second, panel] = detail?.identity?.palettes[0] ?? PLAIN;

  const further = useCallback(async () => {
    setListening(true);
    try {
      await imagineFurther(reality);
      const fresh = await getChronicle(reality, domain);
      if (here.current) setPages(fresh);
    } catch (error) {
      if (here.current) setProblem(explain(error));
    } finally {
      if (here.current) setListening(false);
    }
  }, [reality, domain]);

  useEffect(() => {
    here.current = true;
    getChronicle(reality, domain).then(
      (found) => {
        if (!here.current) return;
        setPages(found);
        if (found.further === "now" && !asked.current) {
          asked.current = true;
          further();
        }
      },
      (error) => here.current && setProblem(explain(error)),
    );
    return () => {
      here.current = false;
    };
  }, [reality, domain, time?.passed, further]);

  async function older() {
    const last = pages!.events.at(-1)!.seq;
    const more = await getChronicle(reality, domain, last).catch(() => null);
    if (more && here.current) setPages({ ...pages!, more: more.more, events: [...pages!.events, ...more.events] });
  }

  async function wind(change: Parameters<typeof windClock>[1]) {
    setBusy(true);
    setProblem("");
    try {
      onTime(await windClock(reality, change));
    } catch (error) {
      setProblem(explain(error));
    } finally {
      if (here.current) setBusy(false);
    }
  }

  const button = (label: string, act: () => void, pressed?: boolean): ReactNode => (
    <button
      key={label}
      className="border-2 px-4 py-2 text-lg disabled:opacity-50"
      style={pressed ? { background: ink, color: ground, borderColor: ink } : { borderColor: ink }}
      aria-pressed={pressed}
      disabled={busy || !time}
      onClick={act}
    >
      {label}
    </button>
  );

  return (
    <main className="h-full overflow-auto font-engraved" style={{ background: ground, color: ink }}>
      <div className="max-w-3xl px-5 py-7 sm:px-12 sm:py-10">
        <h1 className="flex items-center gap-3 text-3xl italic" style={{ color: accent }}>
          {detail && <Sigil reality={detail} size={30} />}
          The chronicle of {detail?.name ?? reality}
        </h1>
        {time && (
          <p className="mt-2 text-xl">
            Day {time.day} of {time.year}.{" "}
            {time.running ? "Time goes on here whether or not anybody looks." : "Time stands still here."}
          </p>
        )}

        <section aria-label="The clock" className="mt-5 p-4" style={{ background: panel }}>
          <div className="flex flex-wrap gap-3">
            {button(time?.running ? "Hold time still" : "Let time run", () => wind({ running: !time?.running }))}
            {button("Let a season pass", () => wind({ skip: 91 }))}
            {button("Let a year pass", () => wind({ skip: 365 }))}
          </div>
          <label className="mt-3 flex flex-wrap items-baseline gap-3 text-lg">
            How fast it runs
            <select
              value={time?.pace ?? ""}
              disabled={busy || !time}
              onChange={(event) => wind({ pace: Number(event.target.value) })}
              className="border-b-2 bg-transparent px-1 py-1"
              style={{ borderColor: ink, background: panel }}
            >
              {time && !PACES.some(([pace]) => pace === time.pace) && <option value={time.pace}>{time.pace} days a day</option>}
              {PACES.map(([pace, name]) => (
                <option key={pace} value={pace}>
                  {name}
                </option>
              ))}
            </select>
          </label>
        </section>

        {problem && (
          <p role="alert" className="mt-5 border-l-4 pl-4 text-lg" style={{ borderColor: accent }}>
            {problem}
          </p>
        )}

        {!!time?.passed && (
          <nav aria-label="Fields of life" className="mt-7 flex flex-wrap gap-x-5 gap-y-1 text-lg">
            {[[undefined, "Everything"] as const, ...FIELDS].map(([field, name]) => (
              <button
                key={name}
                aria-pressed={domain === field}
                className={`py-1 decoration-2 underline-offset-4 ${domain === field ? "underline" : ""}`}
                style={{ color: domain === field ? accent : undefined }}
                onClick={() => setDomain(field)}
              >
                {name}
              </button>
            ))}
          </nav>
        )}

        <p role="status" className="mt-4 min-h-7 text-lg italic">
          {busy ? "Living through it." : listening ? "Something else happened. Listening for what it was." : ""}
        </p>
        {pages?.events.length === 0 && !busy && <p className="text-xl italic">Nothing has been written down yet.</p>}
        <ol aria-label="Events">
          {pages?.events.map((event, n) => (
            <Entry
              key={event.seq}
              event={event}
              heading={pages.events[n - 1]?.year !== event.year}
              accent={accent}
              second={second}
              onFollow={(headline) => go(`?${headline}`)}
            />
          ))}
        </ol>
        {pages?.more && (
          <button className="mt-6 border-2 px-5 py-2.5 text-lg" style={{ borderColor: ink }} onClick={older}>
            Further back
          </button>
        )}
        {pages?.further === "offer" && !listening && (
          <button className="mt-6 ml-3 border-2 px-5 py-2.5 text-lg" style={{ borderColor: ink }} onClick={further}>
            Listen for more
          </button>
        )}
      </div>
    </main>
  );
}

function Entry({
  event,
  heading,
  accent,
  second,
  onFollow,
}: {
  event: Development;
  heading: boolean;
  accent: string;
  second: string;
  onFollow: (headline: string) => void;
}) {
  return (
    <li>
      {heading && (
        <h2 className="mt-7 mb-2 text-2xl italic" style={{ color: accent }}>
          {event.year}
        </h2>
      )}
      <div className="flex gap-4 border-l-4 py-2 pl-4" style={{ borderColor: event.weight > 2 ? accent : second }}>
        <span className="w-14 shrink-0 pt-1.5 font-dial text-[0.7rem]">Day {event.day}</span>
        <div>
          <p className={event.weight > 1 ? "text-xl leading-snug" : "text-lg leading-snug"}>{event.statement}</p>
          {event.because && <p className="mt-0.5 text-base italic">After: {event.because}</p>}
          {event.weight > 1 && (
            <button className="mt-0.5 text-base underline underline-offset-4" style={{ color: accent }} onClick={() => onFollow(event.headline)}>
              What was written about it
            </button>
          )}
        </div>
      </div>
    </li>
  );
}

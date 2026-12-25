"use client";

import { type FormEvent, useEffect, useState } from "react";
import {
  arriveNow,
  getHistory,
  getReality,
  getTime,
  type HistoryEntry,
  type RealityDetail,
  type WorldTime,
} from "@/lib/nexus";
import { type Entry, useSession } from "@/stores/session";
import Chronicle from "./Chronicle";
import Correspondence from "./Correspondence";
import Journal from "./Journal";
import Letters from "./Letters";
import PageView from "./PageView";
import Realities, { Sigil } from "./Realities";
import SearchView from "./SearchView";

const control =
  "grid h-9 min-w-9 place-items-center border border-ink/50 px-2 hover:bg-ink hover:text-enamel disabled:pointer-events-none disabled:opacity-40";

const nameOf = ({ address, title }: Entry) =>
  address === "#" ? "Journal" : address === "~" ? "Chronicle" : address[0] === "@" ? (title ?? "Correspondence") : address === "?" ? "Oracle" : address[0] === "?" ? `${address.slice(1)}, in Oracle` : (title ?? address);

const Arrow = ({ flip = false }) => (
  <svg viewBox="0 0 20 20" width="16" height="16" aria-hidden
    className={flip ? "-scale-x-100" : ""}>
    <path d="M17 10H4m6-6-6 6 6 6" fill="none" stroke="currentColor" strokeWidth="2" />
  </svg>
);

export default function Shell({ reality }: { reality: string }) {
  const session = useSession((state) => state.sessions[reality]);
  const { go, step, openTab, closeTab, selectTab, leave, enter } =
    useSession.getState();
  const [detail, setDetail] = useState<RealityDetail | null>(null);
  const [history, setHistory] = useState<HistoryEntry[] | null>(null);
  const [hover, setHover] = useState("");
  const [note, setNote] = useState("");
  const [editions, setEditions] = useState(false);
  const [switching, setSwitching] = useState(false);
  const [letters, setLetters] = useState(false);
  const [time, setTime] = useState<WorldTime | null>(null);
  const [away, setAway] = useState<WorldTime["away"]>(null);

  useEffect(() => {
    getReality(reality).then(setDetail, () => {});
    let current = true;
    arriveNow(reality).then(
      (found) => {
        if (!current) return;
        setTime(found);
        setAway(found.away);
      },
      () => {},
    );
    // The world's clock is slow enough to look at once a minute.
    const look = setInterval(() => getTime(reality).then((found) => current && setTime(found), () => {}), 60_000);
    return () => {
      current = false;
      clearInterval(look);
    };
  }, [reality]);

  const tab = session.tabs.find(({ id }) => id === session.active)!;
  const entry = tab.entries[tab.index];
  const searching = entry.address[0] === "?";
  const writing = entry.address[0] === "@";
  const chronicle = entry.address === "~";
  const journal = entry.address === "#";

  function navigate(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const typed = String(new FormData(event.currentTarget).get("address")).trim();
    const asked = typed
      .toLowerCase()
      .replace(/^[a-z]+:\/\//, "")
      .replace(/\/+$/, "");
    setNote("");
    setEditions(false);
    // Whatever is not an address is something to search for.
    go(/^[a-z0-9-]+(\.[a-z0-9-]+)+(\/\S*)?$/.test(asked) ? asked : `?${typed.slice(0, 200)}`);
  }

  async function toggleHistory() {
    if (history) return setHistory(null);
    setEditions(false);
    setLetters(false);
    try {
      setHistory(await getHistory(reality));
    } catch {
      setNote("History could not be read because NEXUS is not answering.");
    }
  }

  return (
    <div className="flex h-dvh flex-col bg-enamel font-dial text-xs text-ink">
      {detail?.identity && (
        <div className="flex h-1.5 shrink-0" aria-hidden>
          {detail.identity.palettes.map(([, , accent], i) => (
            <span key={i} className="flex-1" style={{ background: accent }} />
          ))}
        </div>
      )}
      <div className="flex items-end gap-1 overflow-x-auto bg-enamel-dark px-2 pt-2">
        {session.tabs.map((each) => {
          const at = each.entries[each.index];
          const active = each.id === session.active;
          return (
            <div
              key={each.id}
              className={`flex max-w-60 min-w-32 shrink-0 items-center border border-b-0 border-ink/40 ${active ? "bg-enamel" : "bg-enamel-dark"}`}
            >
              <button
                className="min-w-0 flex-1 truncate px-3 py-2.5 text-left"
                aria-current={active ? "page" : undefined}
                title={nameOf(at)}
                onClick={() => selectTab(each.id)}
              >
                {nameOf(at)}
              </button>
              {session.tabs.length > 1 && (
                <button
                  className="px-2.5 py-2.5 hover:text-signal-ink"
                  aria-label={`Close ${nameOf(at)}`}
                  onClick={() => closeTab(each.id)}
                >
                  ×
                </button>
              )}
            </div>
          );
        })}
        <button
          className="shrink-0 px-3 py-2.5 hover:text-signal-ink"
          aria-label="New tab"
          disabled={!detail}
          onClick={() => detail && openTab(detail.entry_address)}
        >
          +
        </button>
      </div>

      <div className="flex flex-wrap items-center gap-2 border-b border-ink/40 p-2">
        <button className={control} aria-label="Back" disabled={tab.index === 0}
          onClick={() => step(-1)}>
          <Arrow />
        </button>
        <button className={control} aria-label="Forward"
          disabled={tab.index === tab.entries.length - 1} onClick={() => step(1)}>
          <Arrow flip />
        </button>
        <form
          onSubmit={navigate}
          className="order-last flex h-9 min-w-0 basis-full items-center border border-ink/50 bg-white/60 focus-within:border-signal-ink sm:order-none sm:flex-1 sm:basis-0"
        >
          <button
            type="button"
            aria-label={`${reality}. Go to another reality`}
            aria-expanded={switching}
            onClick={() => setSwitching(!switching)}
            className="flex h-full items-center gap-2 border-r border-ink/30 px-3 whitespace-nowrap hover:bg-ink hover:text-enamel"
          >
            {detail && <Sigil reality={detail} size={18} />}
            {reality}
          </button>
          <input
            key={`${tab.id} ${tab.index} ${entry.address}`}
            name="address"
            aria-label="Address"
            defaultValue={writing || chronicle || journal ? "" : searching ? entry.address.slice(1) : entry.address}
            placeholder="An address, or words to search for"
            list="sites"
            spellCheck={false}
            autoCapitalize="none"
            autoComplete="off"
            onFocus={(event) => event.currentTarget.select()}
            className="h-full min-w-0 flex-1 bg-transparent px-3 text-sm outline-none"
          />
          <datalist id="sites">
            {detail?.sites.map((site) => (
              <option key={site.host} value={site.host}>
                {site.name}
              </option>
            ))}
          </datalist>
        </form>
        <button
          className={control}
          onClick={() => {
            setEditions(false);
            go("?");
          }}
        >
          Search
        </button>
        <button
          className={control}
          onClick={() => {
            setEditions(false);
            setAway(null);
            go("~");
          }}
        >
          Chronicle
        </button>
        <button
          className={control}
          aria-expanded={letters}
          onClick={() => {
            setHistory(null);
            setEditions(false);
            setLetters(!letters);
          }}
        >
          Letters
        </button>
        <button className={control} aria-expanded={!!history} onClick={toggleHistory}>
          History
        </button>
        <button
          className={control}
          aria-expanded={editions}
          disabled={searching || writing || chronicle || journal}
          onClick={() => {
            setHistory(null);
            setLetters(false);
            setEditions(!editions);
          }}
        >
          Editions
        </button>
        <button className={control} onClick={leave}>
          Leave
        </button>
        <button
          className={control}
          onClick={() => {
            setEditions(false);
            go("#");
          }}
        >
          Journal
        </button>
      </div>
      {note && (
        <p role="alert" className="border-b border-ink/40 px-4 py-2">
          {note}
        </p>
      )}

      {away && !chronicle && (
        <section aria-label="While you were away" className="flex flex-wrap items-start gap-x-6 gap-y-1 border-b border-ink/40 px-4 py-2 font-engraved text-lg">
          <div className="min-w-0 flex-1">
            <h2 className="italic">
              {away.days === 1 ? "A day has" : `${away.days} days have`} passed here since you left.
            </h2>
            {away.events.map((event) => (
              <p key={event.seq} className="leading-snug">
                {event.statement}
              </p>
            ))}
          </div>
          <button className="underline underline-offset-4 hover:text-signal-ink" onClick={() => setAway(null)}>
            Go on
          </button>
        </section>
      )}

      <div className="relative min-h-0 flex-1">
        {searching ? (
          <SearchView
            key={`${tab.id} ${tab.index} ${entry.address}`}
            reality={reality}
            detail={detail}
            query={entry.address.slice(1)}
            onHover={setHover}
          />
        ) : journal ? (
          <Journal
            key={`${tab.id} ${tab.index}`}
            onVisit={(place, address) => {
              if (place === reality) go(address ?? detail?.entry_address ?? entry.address);
              else
                getReality(place).then(
                  (other) => {
                    enter(other.id, other.entry_address);
                    if (address) useSession.getState().go(address);
                  },
                  () => setNote(`Nothing answers at ${place} yet.`),
                );
            }}
          />
        ) : chronicle ? (
          <Chronicle key={`${tab.id} ${tab.index}`} reality={reality} detail={detail} time={time} onTime={setTime} />
        ) : writing ? (
          <Correspondence
            key={`${tab.id} ${tab.index} ${entry.address}`}
            reality={reality}
            detail={detail}
            address={entry.address}
          />
        ) : (
          <PageView
            key={`${tab.id} ${tab.index} ${entry.address}`}
            reality={reality}
            entry={entry}
            onHover={setHover}
            editionsOpen={editions}
            closeEditions={() => setEditions(false)}
          />
        )}
        {switching && (
          <Realities
            current={reality}
            onChoose={(next) => enter(next.id, next.entry_address)}
          />
        )}
        {letters && (
          <Letters
            reality={reality}
            onChoose={(person) => {
              go(`@${person.id}`);
              setLetters(false);
            }}
          />
        )}
        {history && (
          <aside
            aria-label="History"
            className="absolute inset-y-0 right-0 w-full max-w-sm overflow-auto border-l border-ink/40 bg-enamel p-4"
          >
            <h2 className="mb-3 font-engraved text-2xl italic">Where you have been</h2>
            <ol>
              {history.map((past, i) => (
                <li key={i} className="border-t border-ink/25">
                  <button
                    className="block w-full py-2.5 text-left hover:text-signal-ink"
                    onClick={() => {
                      go(past.address);
                      setHistory(null);
                    }}
                  >
                    <span className="block font-engraved text-lg leading-tight">{past.title}</span>
                    <span className="block truncate">{past.address}</span>
                    <time dateTime={past.visited_at}>
                      {new Date(past.visited_at).toLocaleString()}
                    </time>
                  </button>
                </li>
              ))}
            </ol>
          </aside>
        )}
      </div>

      <footer className="flex justify-between gap-4 border-t border-ink/40 px-3 py-1.5">
        <span className="truncate">{hover || detail?.name}</span>
        {detail && (
          <span className="shrink-0">
            {time?.passed ? `Day ${time.day} of ${time.year}` : (time?.year ?? detail.year)}, stability {detail.stability.toFixed(2)}
          </span>
        )}
      </footer>
    </div>
  );
}

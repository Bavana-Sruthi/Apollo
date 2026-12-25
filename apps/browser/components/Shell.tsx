"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import {
  arriveNow,
  type Bookmark,
  getBookmarks,
  getHistory,
  getReality,
  getTime,
  type HistoryEntry,
  type RealityDetail,
  setBookmark,
  useLine,
  type WorldTime,
} from "@/lib/nexus";
import { type Entry, useSession } from "@/stores/session";
import AddressBar from "./AddressBar";
import Chronicle from "./Chronicle";
import Correspondence from "./Correspondence";
import Help from "./Help";
import Instrument from "./Instrument";
import Journal from "./Journal";
import Letters from "./Letters";
import PageView from "./PageView";
import Realities, { Sigil } from "./Realities";
import SearchView from "./SearchView";
import { Button, Drawer, Icon, IconButton } from "./ui";

const nameOf = ({ address, title }: Entry) =>
  address === "#" ? "Journal" : address === "~" ? "Chronicle" : address[0] === "@" ? (title ?? "Correspondence") : address === "?" ? "Oracle" : address[0] === "?" ? `${address.slice(1)}, in Oracle` : (title ?? address);

type Beside = "realities" | "letters" | "history" | "bookmarks" | "editions";

export default function Shell({ reality }: { reality: string }) {
  const session = useSession((state) => state.sessions[reality]);
  const { go, step, openTab, closeTab, selectTab, leave, enter } = useSession.getState();
  const [detail, setDetail] = useState<RealityDetail | null>(null);
  const [hover, setHover] = useState("");
  const [note, setNote] = useState("");
  const [beside, setBeside] = useState<Beside | null>(null);
  const [over, setOver] = useState<"settings" | "help" | null>(null);
  const [bare, setBare] = useState(false);
  const [marks, setMarks] = useState<Bookmark[]>([]);
  const [time, setTime] = useState<WorldTime | null>(null);
  const [away, setAway] = useState<WorldTime["away"]>(null);
  const field = useRef<HTMLInputElement>(null);
  const back = useLine((line) => line.since);
  const putAway = useCallback(() => setBeside(null), []);

  useEffect(() => {
    let current = true;
    getReality(reality).then((found) => current && setDetail(found), (error) => {
      // It was in an archive that another has taken the place of.
      if (current && error.code === "404") leave();
    });
    getBookmarks(reality).then((found) => current && setMarks(found), () => {});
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
  }, [reality, back, leave]);

  const tab = session.tabs.find(({ id }) => id === session.active)!;
  const entry = tab.entries[tab.index];
  const searching = entry.address[0] === "?";
  const writing = entry.address[0] === "@";
  const chronicle = entry.address === "~";
  const journal = entry.address === "#";
  const page = !searching && !writing && !chronicle && !journal;
  const marked = page && marks.some(({ address }) => address === entry.address);

  function navigate(typed: string) {
    const words = typed.trim();
    if (!words) return;
    setNote("");
    setBeside(null);
    if (words[0] === "?" && words.length > 1) return go(words.slice(0, 201));
    const asked = words
      .toLowerCase()
      .replace(/^[a-z]+:\/\//, "")
      .replace(/\/+$/, "");
    // Whatever is not an address is something to search for.
    go(/^[a-z0-9-]+(\.[a-z0-9-]+)+(\/\S*)?$/.test(asked) ? asked : `?${words.slice(0, 200)}`);
  }
  const toggle = (what: Beside) => setBeside((now) => (now === what ? null : what));
  const visit = (address: string) => {
    setBeside(null);
    go(address);
  };
  const mark = () => page && setBookmark(reality, entry.address, !marked).then(setMarks, () => setNote("That could not be kept, because NEXUS is not answering."));

  function whole(on: boolean) {
    setBare(on);
    if (on) document.documentElement.requestFullscreen?.().catch(() => {});
    else if (document.fullscreenElement) document.exitFullscreen().catch(() => {});
  }
  useEffect(() => {
    // Leaving the whole screen in the way the browser offers brings everything back.
    const changed = () => !document.fullscreenElement && setBare(false);
    document.addEventListener("fullscreenchange", changed);
    return () => document.removeEventListener("fullscreenchange", changed);
  }, []);

  /** Keys, wherever they are pressed: the frame a page is in passes them on. True if one was meant for the instrument. */
  function key(event: KeyboardEvent): boolean {
    const target = event.target as HTMLElement | null;
    const typing = !!target?.closest?.("input, textarea, select");
    const control = event.ctrlKey || event.metaKey;
    const letter = event.key.toLowerCase();
    if ((control && letter === "l") || (!typing && !control && !event.altKey && event.key === "/")) {
      field.current?.focus();
      field.current?.select();
    } else if (control && letter === "k") visit("?");
    else if (control && letter === "d") mark();
    else if (event.altKey && !control && event.key === "ArrowLeft") step(-1);
    else if (event.altKey && !control && event.key === "ArrowRight") step(1);
    else if (event.altKey && !control && letter === "t") {
      if (detail) openTab(detail.entry_address);
    } else if (event.altKey && !control && letter === "w") closeTab(tab.id);
    else if (event.altKey && !control && letter === "b") toggle("bookmarks");
    else if (event.altKey && !control && letter === "h") toggle("history");
    else if (event.altKey && !control && letter === "j") visit("#");
    else if (event.altKey && !control && letter === "f") whole(!bare);
    else if (event.altKey && !control && /^[1-9]$/.test(event.key)) {
      const chosen = session.tabs[Number(event.key) - 1];
      if (chosen) selectTab(chosen.id);
    } else if (event.key === "Escape" && (beside || bare)) {
      if (beside) setBeside(null);
      else whole(false);
    } else if (!typing && event.key === "?") setOver("help");
    else return false;
    event.preventDefault();
    return true;
  }
  const latest = useRef(key);
  useEffect(() => {
    latest.current = key;
  });
  const onKey = useCallback((event: KeyboardEvent) => latest.current(event), []);
  useEffect(() => {
    const pressed = (event: KeyboardEvent) => void onKey(event);
    addEventListener("keydown", pressed);
    return () => removeEventListener("keydown", pressed);
  }, [onKey]);

  const rail = (
    <nav aria-label="Instrument" className="flex shrink-0 justify-between border-rule bg-panel max-sm:order-last max-sm:border-t sm:w-14 sm:flex-col sm:items-center sm:border-r sm:py-2">
      <div className="flex max-sm:contents sm:flex-col sm:gap-1">
        <IconButton icon="search" label="Search" keys="Ctrl K" pressed={searching} onClick={() => visit("?")} />
        <IconButton icon="chronicle" label="Chronicle" pressed={chronicle} onClick={() => {
          setAway(null);
          visit("~");
        }} />
        <IconButton icon="letters" label="Letters" aria-expanded={beside === "letters"} pressed={writing || beside === "letters"} onClick={() => toggle("letters")} />
        <IconButton icon="journal" label="Journal" keys="Alt J" pressed={journal} onClick={() => visit("#")} />
        <IconButton icon="bookmark" label="Bookmarks" keys="Alt B" aria-expanded={beside === "bookmarks"} pressed={beside === "bookmarks"} onClick={() => toggle("bookmarks")} />
        <IconButton icon="history" label="History" keys="Alt H" aria-expanded={beside === "history"} pressed={beside === "history"} onClick={() => toggle("history")} />
      </div>
      <div className="flex max-sm:contents sm:flex-col sm:gap-1">
        <IconButton icon="help" label="Keys and hints" keys="?" className="max-sm:hidden" onClick={() => setOver("help")} />
        <IconButton icon="settings" label="Settings" onClick={() => setOver("settings")} />
        <IconButton icon="leave" label="Leave" onClick={leave} />
      </div>
    </nav>
  );

  return (
    <div className="flex h-dvh flex-col bg-panel font-dial text-xs text-ivory">
      {!bare && (
        <>
          {detail?.identity && (
            <div className="flex h-1 shrink-0" aria-hidden>
              {detail.identity.palettes.map(([, , accent], i) => (
                <span key={i} className="flex-1" style={{ background: accent }} />
              ))}
            </div>
          )}
          <div className="flex shrink-0 items-end gap-px overflow-x-auto bg-deep px-2 pt-2 sm:pl-14">
            {session.tabs.map((each) => {
              const at = each.entries[each.index];
              const active = each.id === session.active;
              return (
                <div key={each.id} className={`group flex max-w-60 min-w-32 shrink-0 items-center border-t-2 ${active ? "border-gold bg-panel" : "border-transparent text-faded hover:bg-panel/60"}`}>
                  <button
                    className="min-w-0 flex-1 truncate px-3 py-2.5 text-left"
                    aria-current={active ? "page" : undefined}
                    title={nameOf(at)}
                    onClick={() => selectTab(each.id)}
                    onAuxClick={(event) => event.button === 1 && closeTab(each.id)}
                  >
                    {nameOf(at)}
                  </button>
                  {session.tabs.length > 1 && (
                    <button className="px-2 py-2.5 text-faded hover:text-gold" aria-label={`Close ${nameOf(at)}`} onClick={() => closeTab(each.id)}>
                      <Icon name="close" size={13} />
                    </button>
                  )}
                </div>
              );
            })}
            <button className="shrink-0 px-2.5 py-2.5 text-faded hover:text-gold disabled:opacity-40" aria-label="New tab" title="New tab (Alt T)" disabled={!detail} onClick={() => detail && openTab(detail.entry_address)}>
              <Icon name="add" size={15} />
            </button>
          </div>

          <div className="flex shrink-0 flex-wrap items-center gap-1 border-b border-rule p-2">
            <IconButton icon="back" label="Back" keys="Alt ←" disabled={tab.index === 0} onClick={() => step(-1)} />
            <IconButton icon="forward" label="Forward" keys="Alt →" disabled={tab.index === tab.entries.length - 1} onClick={() => step(1)} />
            <AddressBar key={`${tab.id} ${tab.index} ${entry.address}`} reality={reality} field={field} onGo={navigate}
              value={writing || chronicle || journal ? "" : searching ? entry.address.slice(1) : entry.address}>
              <button
                type="button"
                aria-label={`${reality}. Go to another reality`}
                title={detail?.name}
                aria-expanded={beside === "realities"}
                onClick={() => toggle("realities")}
                className="flex h-full items-center gap-2 border-r border-rule px-3 whitespace-nowrap text-gold hover:bg-raised"
              >
                {detail && <Sigil reality={detail} size={18} />}
                {reality}
              </button>
            </AddressBar>
            <IconButton icon="bookmark" label={marked ? "Forget this page" : "Mark this page"} keys="Ctrl D" pressed={marked} filled={marked} disabled={!page} onClick={mark} />
            <IconButton icon="editions" label="Editions" aria-expanded={beside === "editions"} pressed={beside === "editions"} disabled={!page} onClick={() => toggle("editions")} />
            <IconButton icon="full" label="Only the page" keys="Alt F" onClick={() => whole(true)} />
          </div>
          {note && (
            <p role="alert" className="flex items-center justify-between gap-4 border-b border-rule px-4 py-2 font-engraved text-body">
              {note}
              <IconButton icon="close" label="Put this away" className="-my-2" onClick={() => setNote("")} />
            </p>
          )}

          {away && !chronicle && (
            <section aria-label="While you were away" className="settle flex flex-wrap items-start gap-x-6 gap-y-1 border-b border-rule px-5 py-3 font-engraved text-body">
              <div className="min-w-0 flex-1">
                <h2 className="text-gold italic">{away.days === 1 ? "A day has" : `${away.days} days have`} passed here since you left.</h2>
                {away.events.map((event) => (
                  <p key={event.seq} className="max-w-[80ch] leading-snug">{event.statement}</p>
                ))}
              </div>
              <Button kind="quiet" onClick={() => setAway(null)}>Go on</Button>
            </section>
          )}
        </>
      )}

      <div className="flex min-h-0 flex-1 max-sm:flex-col">
        {!bare && rail}
        <div className="relative min-h-0 min-w-0 flex-1">
          {searching ? (
            <SearchView key={`${tab.id} ${tab.index} ${entry.address}`} reality={reality} detail={detail} query={entry.address.slice(1)} onHover={setHover} />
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
            <Correspondence key={`${tab.id} ${tab.index} ${entry.address}`} reality={reality} detail={detail} address={entry.address} />
          ) : (
            <PageView
              key={`${tab.id} ${tab.index} ${entry.address}`}
              reality={reality}
              entry={entry}
              onHover={setHover}
              onKey={onKey}
              onSettings={() => setOver("settings")}
              editionsOpen={beside === "editions"}
              closeEditions={putAway}
              bare={bare}
            />
          )}
          {beside === "realities" && <Realities current={reality} onClose={putAway} onChoose={(next) => enter(next.id, next.entry_address)} />}
          {beside === "letters" && <Letters reality={reality} onClose={putAway} onChoose={(person) => visit(`@${person.id}`)} />}
          {beside === "history" && <History reality={reality} onClose={putAway} onChoose={visit} />}
          {beside === "bookmarks" && (
            <Drawer label="Bookmarks" title="Pages you marked" onClose={putAway}>
              {!marks.length && <p className="font-engraved text-body">None yet. The ribbon beside the address marks a page, so that you find it again.</p>}
              <ol>
                {marks.map((one) => (
                  <li key={one.address} className="flex items-center border-t border-rule">
                    <button className="min-w-0 flex-1 py-2.5 text-left hover:text-gold" onClick={() => visit(one.address)}>
                      <span className="block font-engraved text-body leading-tight">{one.title}</span>
                      <span className="block truncate text-faded">{one.address}</span>
                    </button>
                    <IconButton icon="close" label={`Forget ${one.title}`} onClick={() => setBookmark(reality, one.address, false).then(setMarks, () => {})} />
                  </li>
                ))}
              </ol>
            </Drawer>
          )}
          {bare && (
            <button type="button" onClick={() => whole(false)} className="absolute top-3 right-3 z-20 flex items-center gap-2 border border-rule bg-panel px-3 py-2 opacity-30 transition-opacity hover:opacity-100 focus-visible:opacity-100">
              <Icon name="less" size={16} /> Bring the instrument back
            </button>
          )}
        </div>
      </div>

      {!bare && (
        <footer className="flex shrink-0 justify-between gap-4 border-t border-rule px-4 py-1.5 text-dial text-faded">
          <span className="truncate">{hover || detail?.name}</span>
          <span className="flex shrink-0 gap-4">
            <span className="max-md:hidden" title="Every world is invented, by a model on this computer.">Fiction</span>
            {detail && (
              <span>
                {time?.passed ? `Day ${time.day} of ${time.year}` : (time?.year ?? detail.year)}, stability {detail.stability.toFixed(2)}
              </span>
            )}
          </span>
        </footer>
      )}
      {detail && <Arrival key={reality} detail={detail} />}
      {over === "settings" && <Instrument onClose={() => setOver(null)} />}
      {over === "help" && <Help onClose={() => setOver(null)} />}
    </div>
  );
}

let arrived = "";

/** The moment of stepping through: the sigil of the place, and then the place. Nothing waits for it. */
function Arrival({ detail }: { detail: RealityDetail }) {
  const [fresh] = useState(() => arrived !== detail.id);
  useEffect(() => {
    arrived = detail.id;
    return () => {
      arrived = "";
    };
  }, [detail.id]);
  if (!fresh) return null;
  const [ground, , accent] = detail.identity?.palettes[0] ?? ["#0c1424", "", "#d3ad66"];
  return (
    <div aria-hidden className="arrival pointer-events-none fixed inset-0 z-40 grid place-items-center" style={{ background: ground, color: accent }}>
      <svg viewBox="0 0 100 100" width="min(42vmin, 20rem)" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round">
        <path pathLength={1} d={detail.identity?.sigil ?? "M50 4 60 40 96 50 60 60 50 96 40 60 4 50 40 40Z"} />
      </svg>
    </div>
  );
}

function History({ reality, onClose, onChoose }: { reality: string; onClose: () => void; onChoose: (address: string) => void }) {
  const [past, setPast] = useState<HistoryEntry[] | null>(null);
  const [lost, setLost] = useState(false);
  useEffect(() => {
    getHistory(reality).then(setPast, () => setLost(true));
  }, [reality]);
  return (
    <Drawer label="History" title="Where you have been" onClose={onClose}>
      {lost && <p role="alert" className="font-engraved text-body text-rust">It cannot be read, because NEXUS is not answering.</p>}
      {past?.length === 0 && <p className="font-engraved text-body">Nowhere yet.</p>}
      <ol>
        {past?.map((one, i) => (
          <li key={i} className="border-t border-rule">
            <button className="block w-full py-2.5 text-left hover:text-gold" onClick={() => onChoose(one.address)}>
              <span className="block font-engraved text-body leading-tight">{one.title}</span>
              <span className="block truncate text-faded">{one.address}</span>
              <time className="text-faded" dateTime={one.visited_at}>{new Date(one.visited_at).toLocaleString()}</time>
            </button>
          </li>
        ))}
      </ol>
    </Drawer>
  );
}

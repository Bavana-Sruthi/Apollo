"use client";

import { motion } from "motion/react";
import { type FormEvent, useCallback, useEffect, useState } from "react";
import {
  type Atlas as Map,
  getAtlas,
  getSystem,
  hear,
  hearAgain,
  listRealities,
  listSignals,
  NexusError,
  type Reality,
  release,
  seek,
  type Signal,
  type System,
  useLine,
} from "@/lib/nexus";
import { useStill } from "@/lib/look";
import { play } from "@/lib/sound";
import { useSession } from "@/stores/session";
import Atlas from "./Atlas";
import Help from "./Help";
import Instrument from "./Instrument";
import Journal from "./Journal";
import Seeking from "./Seeking";
import StarChart, { positionOf } from "./StarChart";
import { Sigil } from "./Realities";
import { Button, IconButton } from "./ui";
import Welcome from "./Welcome";

export default function Portal() {
  const enter = useSession((state) => state.enter);
  const still = useStill();
  const back = useLine((line) => line.since);
  const [realities, setRealities] = useState<Reality[] | null>(null);
  const [lost, setLost] = useState(false);
  const [wish, setWish] = useState("");
  const [answer, setAnswer] = useState("");
  const [opening, setOpening] = useState<Reality | null>(null);
  const [signal, setSignal] = useState<Signal | null>(null);
  const [view, setView] = useState<"door" | "atlas" | "journal">("door");
  const [atlas, setAtlas] = useState<Map | null>(null);
  const [looking, setLooking] = useState<string | null>(null);
  const [way, setWay] = useState<string[]>([]);
  const [system, setSystem] = useState<System | null>(null);
  const [over, setOver] = useState<"guide" | "settings" | "help" | null>(null);
  const chart = useCallback(() => getAtlas().then(setAtlas, () => {}), []);

  const listen = useCallback(
    () =>
      listRealities().then(
        (found) => {
          setRealities(found);
          setLost(false);
        },
        () => setLost(true),
      ),
    [],
  );
  useEffect(() => {
    listen();
    chart();
    getSystem().then((found) => {
      setSystem(found);
      // Only if nothing can be written yet does the guide come by itself. Otherwise it offers.
      if (found.model.state === "model_missing" && !found.settings.welcomed) setOver((shown) => shown ?? "guide");
    }, () => {});
    // A search goes on in NEXUS even if this page was closed.
    listSignals().then(
      ([underway]) => underway && setSignal((shown) => shown ?? underway),
      () => {},
    );
  }, [listen, chart, back]);

  useEffect(() => {
    const key = (event: KeyboardEvent) => {
      const typing = (event.target as HTMLElement).closest?.("input, textarea, select");
      if (event.key === "?" && !typing) setOver("help");
    };
    addEventListener("keydown", key);
    return () => removeEventListener("keydown", key);
  }, []);

  const following = signal?.state === "seeking" ? signal.id : null;
  useEffect(() => {
    if (following === null) return;
    let current = true;
    const timer = setInterval(
      () =>
        hear(following).then(
          async (heard) => {
            if (heard.state === "found") await Promise.all([listen(), chart()]);
            if (current && heard.state === "found") play("found");
            if (current && heard.state === "lost") play("lost");
            if (current) setSignal(heard.state === "released" ? null : heard);
          },
          () => {}, // NEXUS may be restarting; it will pick the search up again
        ),
      900,
    );
    return () => {
      current = false;
      clearInterval(timer);
    };
  }, [following, listen, chart]);

  async function search(what: { wish?: string; universe_id?: string }) {
    setAnswer("");
    try {
      setSignal(await seek(what));
    } catch (error) {
      setAnswer(
        error instanceof NexusError && error.code === "silent"
          ? error.message
          : "NEXUS is not answering, so nothing can be heard.",
      );
    }
  }

  async function again() {
    try {
      setSignal(await hearAgain(signal!.id));
    } catch {
      search(signal!.wish ? { wish: signal!.wish } : { universe_id: signal!.universe_id });
    }
  }

  function open(reality: Reality) {
    if (opening) return;
    if (still) enter(reality.id, reality.entry_address);
    else setOpening(reality);
  }

  function submit(event: FormEvent) {
    event.preventDefault();
    const asked = wish.trim();
    if (!asked) return setAnswer("Name a reality first, or pick one from the chart.");
    if (!realities) return setAnswer("NEXUS is not answering, so no portal can open.");
    const found = realities.find(
      ({ id, name }) =>
        id === asked.toUpperCase() || name.toLowerCase() === asked.toLowerCase(),
    );
    if (found) return open(found);
    const place = /^u-?(\d{1,5})$/i.exec(asked);
    search(place ? { universe_id: `U-${place[1].padStart(5, "0")}` } : { wish: asked });
  }

  const found =
    signal?.state === "found"
      ? (realities?.find(({ id }) => id === signal.universe_id) ?? null)
      : null;
  const target = opening && positionOf(opening.id);

  const recent = (realities ?? []).filter((one) => one.last_visited).sort((a, b) => b.last_visited!.localeCompare(a.last_visited!)).slice(0, 3);
  const overlay =
    over === "guide" ? (
      <Welcome onClose={() => {
        setOver(null);
        getSystem().then(setSystem, () => {});
      }} onSeek={(asked) => {
        setOver(null);
        setSystem((now) => now && { ...now, settings: { ...now.settings, welcomed: true } });
        search({ wish: asked });
      }} />
    ) : over === "settings" ? (
      <Instrument onClose={() => {
        setOver(null);
        listen();
        chart();
      }} onGuide={() => setOver("guide")} />
    ) : over === "help" ? (
      <Help onClose={() => setOver(null)} />
    ) : null;

  if (view === "journal")
    return (
      <div className="flex h-dvh flex-col">
        <div className="border-b border-rule bg-panel px-6 py-2 sm:px-12">
          <Button kind="quiet" onClick={() => setView("door")}>Close the journal</Button>
        </div>
        <div className="min-h-0 flex-1">
          <Journal
            onVisit={(id, address) => {
              const place = realities?.find((one) => one.id === id);
              if (!place) return;
              enter(place.id, place.entry_address);
              if (address) useSession.getState().go(address);
            }}
          />
        </div>
      </div>
    );

  return (
    <main className="relative grid min-h-dvh overflow-hidden lg:grid-cols-[minmax(24rem,5fr)_7fr]">
      <motion.section
        className="z-10 flex flex-col justify-center gap-7 px-6 py-8 sm:px-12"
        animate={{ opacity: opening ? 0 : 1 }}
        transition={{ duration: 0.3 }}
      >
        <header className="flex items-start justify-between gap-6">
          <div>
            <p className="text-3xl tracking-[0.32em] sm:text-4xl">ELSEWHERE</p>
            <p className="mt-2 font-dial text-dial text-faded">The internet of worlds that never existed</p>
          </div>
          <div className="flex text-faded">
            <IconButton icon="help" label="Keys and hints" keys="?" onClick={() => setOver("help")} />
            <IconButton icon="settings" label="Settings" onClick={() => setOver("settings")} />
          </div>
        </header>
        {view === "atlas" && atlas ? (
          <Atlas
            atlas={atlas}
            realities={realities ?? []}
            chosen={realities?.find(({ id }) => id === looking) ?? null}
            onChoose={setLooking}
            onOpen={open}
            onChange={chart}
            onRoute={setWay}
            onJournal={() => setView("journal")}
            onBack={() => {
              setView("door");
              setLooking(null);
              setWay([]);
            }}
          />
        ) : signal ? (
          <Seeking
            signal={signal}
            found={found}
            onEnter={open}
            onRelease={() => {
              release(signal.id).catch(() => {});
              setSignal(null);
            }}
            onAgain={again}
            onBack={() => {
              setSignal(null);
              setWish("");
            }}
          />
        ) : (
          <>
            <h1 className="max-w-[11ch] text-name text-balance italic">Where would you like to exist?</h1>
            <form onSubmit={submit} className="max-w-xl">
              <label htmlFor="wish" className="sr-only">
                Reality ID or name
              </label>
              <input
                id="wish"
                value={wish}
                onChange={(event) => {
                  setWish(event.target.value);
                  setAnswer("");
                }}
                placeholder="A reality ID, or a world you can imagine"
                autoComplete="off"
                maxLength={500}
                className="w-full border-0 border-b border-edge bg-transparent py-3 text-title placeholder:text-faded/80 placeholder:italic focus:border-gold focus:outline-none"
              />
              <p role="status" className="min-h-14 pt-3 text-body text-sky italic">
                {answer}
              </p>
              <div className="flex flex-wrap items-center gap-x-5 gap-y-3">
                <Button kind="main" type="submit">Open portal</Button>
                <Button className="py-3" onClick={() => search({})}>Surprise me</Button>
              </div>
            </form>
            {system && !system.settings.welcomed && (
              <p className="settle max-w-xl border-l-2 border-gold pl-4 text-body">
                First time here?{" "}
                <Button kind="quiet" className="py-0" onClick={() => setOver("guide")}>Let the instrument show you round</Button>
              </p>
            )}
            {recent.length > 0 && (
              <section aria-label="Where you were last" className="max-w-xl">
                <h2 className="font-dial text-dial text-faded">Where you were last</h2>
                <ul className="mt-2 flex flex-wrap gap-x-7 gap-y-2">
                  {recent.map((one) => (
                    <li key={one.id}>
                      <button type="button" onClick={() => open(one)} className="flex items-center gap-2.5 py-1 text-body italic hover:text-gold">
                        <span className="text-gold"><Sigil reality={one} size={22} /></span>
                        {one.name}
                      </button>
                    </li>
                  ))}
                </ul>
              </section>
            )}
          </>
        )}
        {view === "door" && (
          <p className="flex gap-7">
            <Button kind="quiet" onClick={() => setView("atlas")} disabled={!atlas}>Atlas</Button>
            <Button kind="quiet" onClick={() => setView("journal")}>Journal</Button>
          </p>
        )}
        <footer className="font-dial text-dial leading-6 text-faded">
          <p>
            Known realities: ∞. Charted: {realities?.length ?? "?"}.{" "}
            {lost ? "Connection lost." : realities ? "Connection stable." : "Listening."}
          </p>
          <p>Every one of them is invented, by a model on this computer. Nothing in them is real.</p>
        </footer>
      </motion.section>
      <motion.div
        className="mx-auto aspect-square w-[min(100vw,115vh)] self-center max-lg:-mb-24 lg:sticky lg:top-[calc((100dvh-min(58vw,115vh))/2)] lg:-mr-[4vw] lg:self-start"
        style={target ? { transformOrigin: `${target.x / 10}% ${target.y / 10}%` } : undefined}
        animate={opening ? { scale: 26, opacity: [1, 1, 0] } : { scale: 1 }}
        transition={{ duration: 1.1, ease: [0.7, 0, 0.9, 0.5] }}
        onAnimationComplete={() => opening && enter(opening.id, opening.entry_address)}
      >
        <StarChart
          realities={realities ?? []}
          chosen={opening?.id ?? (view === "atlas" ? (looking ?? undefined) : found?.id)}
          signal={signal}
          atlas={atlas}
          way={way}
          inspecting={view === "atlas"}
          onChoose={view === "atlas" ? (reality) => setLooking(reality.id) : open}
        />
      </motion.div>
      {overlay}
    </main>
  );
}

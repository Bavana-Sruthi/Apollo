"use client";

import { motion, useReducedMotion } from "motion/react";
import { type FormEvent, useCallback, useEffect, useState } from "react";
import {
  type Atlas as Map,
  getAtlas,
  hear,
  listRealities,
  listSignals,
  NexusError,
  type Reality,
  release,
  seek,
  type Signal,
} from "@/lib/nexus";
import { useSession } from "@/stores/session";
import Atlas from "./Atlas";
import Journal from "./Journal";
import Seeking from "./Seeking";
import StarChart, { positionOf } from "./StarChart";

export default function Portal() {
  const enter = useSession((state) => state.enter);
  const still = useReducedMotion();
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
    // A search goes on in NEXUS even if this page was closed.
    listSignals().then(
      ([underway]) => underway && setSignal((shown) => shown ?? underway),
      () => {},
    );
  }, [listen, chart]);

  const following = signal?.state === "seeking" ? signal.id : null;
  useEffect(() => {
    if (following === null) return;
    let current = true;
    const timer = setInterval(
      () =>
        hear(following).then(
          async (heard) => {
            if (heard.state === "found") await Promise.all([listen(), chart()]);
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

  if (view === "journal")
    return (
      <div className="flex h-dvh flex-col">
        <button className="bg-chart px-6 py-3 text-left text-lg underline underline-offset-4 sm:px-12" onClick={() => setView("door")}>
          Close the journal
        </button>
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
    <main className="relative grid min-h-dvh overflow-hidden bg-chart lg:grid-cols-[minmax(24rem,5fr)_7fr]">
      <motion.section
        className="z-10 flex flex-col justify-center gap-7 px-6 py-10 sm:px-12"
        animate={{ opacity: opening ? 0 : 1 }}
        transition={{ duration: 0.3 }}
      >
        <header>
          <p className="text-3xl tracking-[0.32em] sm:text-4xl">ELSEWHERE</p>
          <p className="mt-2 font-dial text-[0.7rem]">Interdimensional browser, v0.2</p>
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
            onAgain={() =>
              search(signal.wish ? { wish: signal.wish } : { universe_id: signal.universe_id })
            }
            onBack={() => {
              setSignal(null);
              setWish("");
            }}
          />
        ) : (
          <>
        <h1 className="max-w-[11ch] text-5xl leading-[1.02] text-balance italic sm:text-7xl">
          Where would you like to exist?
        </h1>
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
            placeholder="Enter a reality ID or imagine a world..."
            autoComplete="off"
            maxLength={500}
            className="w-full border-0 border-b-2 border-line bg-transparent py-3 text-xl placeholder:text-line/70 focus:border-signal focus:outline-none"
          />
          <p role="status" className="min-h-14 pt-3 text-lg">
            {answer}
          </p>
          <div className="flex flex-wrap items-center gap-x-6 gap-y-3">
            <button className="bg-signal px-6 py-3 text-xl text-chart-deep hover:bg-line">
              Open portal
            </button>
            <button
              type="button"
              onClick={() => search({})}
              className="border border-line/60 px-6 py-3 text-xl hover:border-signal"
            >
              Surprise me
            </button>
          </div>
        </form>
          </>
        )}
        {view === "door" && (
          <p className="flex gap-6 text-lg">
            <button className="underline underline-offset-4 hover:text-signal" onClick={() => setView("atlas")} disabled={!atlas}>
              Atlas
            </button>
            <button className="underline underline-offset-4 hover:text-signal" onClick={() => setView("journal")}>
              Journal
            </button>
          </p>
        )}
        <p className="font-dial text-[0.7rem] leading-6">
          Known realities: ∞. Charted: {realities?.length ?? "?"}.{" "}
          {lost ? (
            <>
              Connection lost.{" "}
              <button onClick={listen} className="underline underline-offset-4">
                Listen again
              </button>
            </>
          ) : realities ? (
            "Connection stable."
          ) : (
            "Listening."
          )}
        </p>
      </motion.section>
      <motion.div
        className="mx-auto aspect-square w-[min(100vw,115vh)] self-center max-lg:-mb-24 lg:sticky lg:top-[calc((100dvh-min(58vw,115vh))/2)] lg:-mr-[4vw] lg:self-start"
        style={
          target
            ? { transformOrigin: `${target.x / 10}% ${target.y / 10}%` }
            : undefined
        }
        animate={opening ? { scale: 26, opacity: [1, 1, 0] } : { scale: 1 }}
        transition={{ duration: 1.1, ease: [0.7, 0, 0.9, 0.5] }}
        onAnimationComplete={() =>
          opening && enter(opening.id, opening.entry_address)
        }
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
    </main>
  );
}

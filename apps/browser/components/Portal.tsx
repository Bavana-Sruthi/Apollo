"use client";

import { motion, useReducedMotion } from "motion/react";
import { type FormEvent, useCallback, useEffect, useState } from "react";
import { listRealities, type Reality } from "@/lib/nexus";
import { useSession } from "@/stores/session";
import StarChart, { positionOf } from "./StarChart";

export default function Portal() {
  const enter = useSession((state) => state.enter);
  const still = useReducedMotion();
  const [realities, setRealities] = useState<Reality[] | null>(null);
  const [lost, setLost] = useState(false);
  const [wish, setWish] = useState("");
  const [answer, setAnswer] = useState("");
  const [opening, setOpening] = useState<Reality | null>(null);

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
  }, [listen]);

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
    setAnswer(
      /^u-?\d+$/i.test(asked)
        ? `Nothing answers at ${asked.toUpperCase()}.`
        : "Imagined worlds are still sealed. For now, only charted realities open.",
    );
  }

  const target = opening && positionOf(opening.id);

  return (
    <main className="relative grid min-h-dvh overflow-hidden bg-chart lg:grid-cols-[minmax(24rem,5fr)_7fr]">
      <motion.section
        className="z-10 flex flex-col justify-center gap-7 px-6 py-10 sm:px-12"
        animate={{ opacity: opening ? 0 : 1 }}
        transition={{ duration: 0.3 }}
      >
        <header>
          <p className="text-3xl tracking-[0.32em] sm:text-4xl">ELSEWHERE</p>
          <p className="mt-2 font-dial text-[0.7rem]">Interdimensional browser, v0.1</p>
        </header>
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
              disabled
              className="border border-dashed border-line/60 px-6 py-3 text-xl text-line/80"
            >
              Surprise me (sealed)
            </button>
          </div>
        </form>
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
        className="mx-auto aspect-square w-[min(100vw,115vh)] self-center max-lg:-mb-24 lg:-mr-[4vw]"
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
          chosen={opening?.id}
          onChoose={open}
        />
      </motion.div>
    </main>
  );
}

"use client";

import { useEffect } from "react";
import { useLine } from "@/lib/nexus";
import { useLook, useStill } from "@/lib/look";
import { ambient } from "@/lib/sound";
import { useSession } from "@/stores/session";
import Portal from "./Portal";
import Shell from "./Shell";

export default function Threshold() {
  const reality = useSession((state) => state.reality);
  const still = useStill();
  const wanted = useLook((look) => look.ambient);
  const volume = useLook((look) => look.volume);
  const line = useLine();

  useEffect(() => {
    document.documentElement.toggleAttribute("data-still", still);
  }, [still]);

  useEffect(() => {
    ambient(reality);
    if (!wanted) return;
    // A browser lets nothing sound before somebody has touched the page.
    const wake = () => ambient(reality);
    addEventListener("pointerdown", wake, { once: true });
    addEventListener("keydown", wake, { once: true });
    return () => {
      removeEventListener("pointerdown", wake);
      removeEventListener("keydown", wake);
    };
  }, [reality, wanted, volume]);

  return (
    <>
      {reality ? <Shell key={reality} reality={reality} /> : <Portal />}
      {line.lost && (
        <div role="alert" className="settle fixed inset-x-0 bottom-0 z-50 flex flex-wrap items-center gap-x-4 border-t border-rust bg-deep px-5 py-3 text-body">
          <span className="faint size-2 rounded-full bg-rust" aria-hidden />
          The line is dead. Listening for it.
          <span className="text-note text-faded">Nothing is lost. If it stays like this, start ELSEWHERE again.</span>
        </div>
      )}
    </>
  );
}

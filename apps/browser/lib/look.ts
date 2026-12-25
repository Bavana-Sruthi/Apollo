import { useSyncExternalStore } from "react";
import { create } from "zustand";
import { persist } from "zustand/middleware";

/** How the instrument looks and sounds on this screen. It has nothing to do with any universe, so it stays in this browser. */
export type Look = {
  /** `auto` does as the system does. */
  motion: "auto" | "less" | "full";
  ambient: boolean;
  touches: boolean;
  /** 0 to 1 */
  volume: number;
  set: (change: Partial<Omit<Look, "set">>) => void;
};

export const useLook = create<Look>()(
  persist(
    (set) => ({ motion: "auto", ambient: false, touches: false, volume: 0.5, set: (change) => set(change) }),
    { name: "elsewhere look" },
  ),
);

const system = () => matchMedia("(prefers-reduced-motion: reduce)");
const watch = (changed: () => void) => {
  const query = system();
  query.addEventListener("change", changed);
  return () => query.removeEventListener("change", changed);
};

/** Whether nothing should move. */
export function useStill() {
  const motion = useLook((look) => look.motion);
  const asked = useSyncExternalStore(watch, () => system().matches, () => false);
  return motion === "less" || (motion === "auto" && asked);
}

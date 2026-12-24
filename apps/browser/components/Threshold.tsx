"use client";

import { useSession } from "@/stores/session";
import Portal from "./Portal";
import Shell from "./Shell";

export default function Threshold() {
  const reality = useSession((state) => state.reality);
  return reality ? <Shell key={reality} reality={reality} /> : <Portal />;
}

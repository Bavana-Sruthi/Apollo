"use client";

import dynamic from "next/dynamic";

// Everything here depends on what this browser remembers, so none of it is
// rendered on the server.
const Threshold = dynamic(() => import("./Threshold"), { ssr: false });

export default function Elsewhere() {
  return <Threshold />;
}

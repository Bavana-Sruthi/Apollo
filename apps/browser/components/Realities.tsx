import { useEffect, useState } from "react";
import { Drawer } from "./ui";
import { listRealities, type Reality } from "@/lib/nexus";

/** Every reality found so far. Each keeps its own tabs. */
export default function Realities({
  current,
  onChoose,
  onClose,
}: {
  current: string;
  onClose: () => void;
  onChoose: (reality: Reality) => void;
}) {
  const [realities, setRealities] = useState<Reality[] | null>(null);
  const [lost, setLost] = useState(false);
  useEffect(() => {
    listRealities().then(setRealities, () => setLost(true));
  }, []);

  return (
    <Drawer label="Realities" title="Charted realities" side="left" onClose={onClose}>
      {lost && <p role="alert">NEXUS is not answering.</p>}
      <ol>
        {realities?.map((reality) => (
          <li key={reality.id} className="border-t border-rule">
            <button
              className="flex w-full items-center gap-4 py-3 text-left hover:text-gold disabled:pointer-events-none"
              disabled={reality.id === current}
              aria-current={reality.id === current || undefined}
              onClick={() => onChoose(reality)}
            >
              <Sigil reality={reality} />
              <span className="min-w-0">
                <span className="block font-engraved text-lg leading-tight">
                  {reality.name}
                </span>
                <span className="block">
                  {reality.id}, {reality.year}
                  {reality.id === current && ", you are here"}
                </span>
              </span>
            </button>
          </li>
        ))}
      </ol>
    </Drawer>
  );
}

export function Sigil({
  reality,
  size = 34,
}: {
  reality: Pick<Reality, "identity">;
  size?: number;
}) {
  return (
    <svg viewBox="0 0 100 100" width={size} height={size} className="shrink-0" aria-hidden
      fill="none" stroke="currentColor" strokeWidth="5" strokeLinecap="round" strokeLinejoin="round">
      <path d={reality.identity?.sigil ?? "M50 4 60 40 96 50 60 60 50 96 40 60 4 50 40 40Z"} />
    </svg>
  );
}

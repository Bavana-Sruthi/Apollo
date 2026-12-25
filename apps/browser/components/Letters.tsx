import { useEffect, useState } from "react";
import { type Inhabitant, listInhabitants } from "@/lib/nexus";

/** Everybody the visitor has been in touch with here. */
export default function Letters({
  reality,
  onChoose,
}: {
  reality: string;
  onChoose: (person: Inhabitant) => void;
}) {
  const [people, setPeople] = useState<Awaited<ReturnType<typeof listInhabitants>> | null>(null);
  const [lost, setLost] = useState(false);
  useEffect(() => {
    listInhabitants(reality).then(setPeople, () => setLost(true));
  }, [reality]);

  return (
    <aside
      aria-label="Letters"
      className="absolute inset-y-0 right-0 z-10 w-full max-w-sm overflow-auto border-l border-ink/40 bg-enamel p-4"
    >
      <h2 className="mb-3 font-engraved text-2xl italic">Who you write to</h2>
      {lost && <p role="alert">NEXUS is not answering.</p>}
      {people?.length === 0 && (
        <p className="font-engraved text-lg leading-snug">
          Nobody yet. The people at the other end of a page are named beneath it.
        </p>
      )}
      <ol>
        {people?.map((person) => (
          <li key={person.id} className="border-t border-ink/25">
            <button className="block w-full py-2.5 text-left hover:text-signal-ink" onClick={() => onChoose(person)}>
              <span className="block font-engraved text-lg leading-tight">{person.name}</span>
              <span className="block">{person.occupation}</span>
              {person.unanswered && <span className="block text-signal-ink">Has not answered yet</span>}
              {person.last_at && (
                <time dateTime={person.last_at}>{new Date(person.last_at).toLocaleString()}</time>
              )}
            </button>
          </li>
        ))}
      </ol>
    </aside>
  );
}

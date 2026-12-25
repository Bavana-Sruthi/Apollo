import { useEffect, useState } from "react";
import { type Acquaintance, getPeople, meet, NexusError } from "@/lib/nexus";
import { useSession } from "@/stores/session";

/** Under every page: who is at the other end of it. */
export default function People({ reality, address }: { reality: string; address: string }) {
  const { go } = useSession.getState();
  const [people, setPeople] = useState<Acquaintance[]>([]);
  const [asking, setAsking] = useState<string | null>(null);
  const [note, setNote] = useState("");

  useEffect(() => {
    let current = true;
    getPeople(reality, address).then(
      (found) => current && setPeople(found.people),
      () => {},
    );
    return () => {
      current = false;
    };
  }, [reality, address]);

  async function choose(person: Acquaintance) {
    if (person.silent) return setNote(`Returned unopened. ${person.silent}`);
    if (person.id) return go(`@${person.id}`);
    setNote("");
    setAsking(person.name ?? person.role);
    try {
      const { id } = await meet(reality, address, person.name);
      // Unless the reader has gone somewhere else meanwhile.
      const { sessions } = useSession.getState();
      const tab = sessions[reality].tabs.find((each) => each.id === sessions[reality].active);
      if (tab?.entries[tab.index].address === address) go(`@${id}`);
    } catch (error) {
      setNote(error instanceof NexusError ? error.message : "Nobody came to the door.");
    } finally {
      setAsking(null);
    }
  }

  if (!people.length) return null;
  return (
    <section
      aria-label="People here"
      className="flex shrink-0 flex-wrap items-center gap-x-4 gap-y-1 border-t border-ink/40 bg-enamel px-3 py-2"
    >
      <h2>Write to</h2>
      {people.map((person) => (
        <button
          key={person.name ?? ""}
          title={person.name ? person.role : undefined}
          disabled={!!asking}
          onClick={() => choose(person)}
          className={`font-engraved text-lg leading-tight decoration-1 hover:text-signal-ink disabled:opacity-50 ${person.silent ? "line-through" : "underline underline-offset-4"}`}
        >
          {person.name ?? person.role}
        </button>
      ))}
      <p role="status" className="basis-full font-engraved text-lg italic empty:hidden">
        {asking ? `Finding out who answers to “${asking}”.` : note}
      </p>
    </section>
  );
}

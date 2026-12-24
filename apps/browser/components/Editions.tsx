import { useEffect, useState } from "react";
import {
  type EditionEntry,
  getEditions,
  NexusError,
  showEdition,
  type WebPage,
} from "@/lib/nexus";

/** Every edition of a page is kept. This picks one, or has another written. */
export default function Editions({
  reality,
  page,
  failure,
  onPage,
  onRewrite,
}: {
  reality: string;
  page: WebPage;
  /** Why the last attempt at a new edition failed. */
  failure: string;
  onPage: (page: WebPage) => void;
  onRewrite: () => void;
}) {
  const [editions, setEditions] = useState<EditionEntry[] | null>(null);
  const [problem, setProblem] = useState(failure);

  const explain = (error: unknown) =>
    setProblem(
      error instanceof NexusError ? error.message : "That did not work.",
    );

  useEffect(() => {
    getEditions(reality, page.address).then(setEditions, explain);
  }, [reality, page.address]);

  return (
    <aside
      aria-label="Editions"
      className="absolute inset-y-0 right-0 w-full max-w-sm overflow-auto border-l border-ink/40 bg-enamel p-4"
    >
      <h2 className="font-engraved text-2xl italic">Editions of this page</h2>
      <p className="mt-2 font-engraved text-lg leading-snug">
        A new edition says things differently. What this page has already made
        true stays true, and older editions are kept.
      </p>
      <button
        className="mt-4 mb-4 bg-signal-ink px-4 py-2.5 text-white hover:bg-ink"
        onClick={onRewrite}
      >
        Listen for a new edition
      </button>
      {problem && (
        <p role="alert" className="mb-4 border border-signal-ink p-2">
          {problem}
        </p>
      )}
      <ol>
        {editions?.map((each) => {
          const shown = each.edition === page.edition;
          return (
            <li key={each.edition} className="border-t border-ink/25">
              <button
                className="block w-full py-2.5 text-left hover:text-signal-ink disabled:pointer-events-none"
                disabled={shown}
                aria-current={shown || undefined}
                onClick={() =>
                  showEdition(reality, page.address, each.edition).then(
                    onPage,
                    explain,
                  )
                }
              >
                <span className="block font-engraved text-lg leading-tight">
                  {each.title}
                </span>
                <span>
                  Edition {each.edition}
                  {shown && ", showing now"}
                </span>
                <time className="block" dateTime={each.created_at}>
                  {new Date(each.created_at).toLocaleString()}
                </time>
              </button>
            </li>
          );
        })}
      </ol>
    </aside>
  );
}

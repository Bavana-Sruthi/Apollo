"use client";

import { useEffect, useMemo, useState } from "react";
import { expectVisit, keep, NexusError, visit, type WebPage, writeEdition } from "@/lib/nexus";
import { type Entry, useSession } from "@/stores/session";
import Editions from "./Editions";
import People from "./People";
import Tuning from "./Tuning";

const SCHEME = "elsewhere://";
/** How long a pointer rests on a link before it counts as interest. */
const REST = 250;
const POLICY = "default-src 'none'; style-src 'unsafe-inline'";

const ADVICE: Record<string, string> = {
  no_credentials:
    "NEXUS is set to a cloud model without credentials. Set MODEL_PROVIDER=ollama in the .env file to use a local one, then restart NEXUS.",
  offline: "New pages are written on this computer by Ollama. Start it, then try again. Pages already discovered still open.",
  model_missing: "Run that command once, then try again. Pages already discovered still open.",
  out_of_memory: "Close some programs, or choose a smaller model in the .env file, then try again.",
  timeout: "It may still be loading, or this computer may be busy. Try again in a moment.",
  bad_answer: "Local models sometimes lose the thread. Trying again usually works.",
  spend_cap:
    "Pages already discovered still open. To write more today, raise DAILY_SPEND_CAP_USD in the .env file and restart NEXUS.",
  unreachable: "Start NEXUS, then try again.",
};

/**
 * Shows one address. Mount it with a key per address.
 *
 * The frame gets same-origin access so clicks can be handled from out here, and
 * deliberately no allow-scripts: the two together would undo the sandbox.
 */
export default function PageView({
  reality,
  entry,
  onHover,
  editionsOpen,
  closeEditions,
}: {
  reality: string;
  entry: Entry;
  onHover: (address: string) => void;
  editionsOpen: boolean;
  closeEditions: () => void;
}) {
  const { go, openTab, arrived } = useSession.getState();
  const [page, setPage] = useState<WebPage | null>(null);
  const [problem, setProblem] = useState<NexusError | null>(null);
  const [attempt, setAttempt] = useState(0);
  const [rewriting, setRewriting] = useState(false);
  const [failure, setFailure] = useState("");
  const [kept, setKept] = useState(false);
  const { address, source } = entry;

  useEffect(() => {
    let current = true;
    visit(reality, address, source).then(
      (found) => {
        if (!current) return;
        setPage(found);
        arrived(reality, address, found.address, found.title);
      },
      (error) => current && setProblem(error),
    );
    return () => {
      current = false;
    };
  }, [reality, address, source, attempt, arrived]);

  const document = useMemo(
    () =>
      page &&
      `<!doctype html><html lang="en"><head><meta charset="utf-8">` +
        `<meta http-equiv="Content-Security-Policy" content="${POLICY}">` +
        `<meta name="viewport" content="width=device-width">` +
        `<style>${page.css}</style></head><body>${page.html}</body></html>`,
    [page],
  );

  if (problem) {
    return (
      <div className="h-full overflow-auto bg-chart p-8 font-engraved text-line sm:p-16" role="alert">
        <h2 className="text-4xl italic">{address} did not come through</h2>
        <p className="mt-5 max-w-[60ch] text-xl">{problem.message}</p>
        <p className="mt-3 max-w-[60ch] text-xl">{ADVICE[problem.code]}</p>
        <button
          className="mt-8 bg-signal px-6 py-3 text-xl text-chart-deep hover:bg-line"
          onClick={() => {
            setProblem(null);
            setAttempt(attempt + 1);
          }}
        >
          Try again
        </button>
      </div>
    );
  }
  if (!page || !document || rewriting)
    return <Tuning reality={reality} address={address} again={rewriting} />;

  function show(next: WebPage) {
    setPage(next);
    setFailure("");
    arrived(reality, address, next.address, next.title);
    closeEditions();
  }

  async function rewrite() {
    setRewriting(true);
    try {
      show(await writeEdition(reality, page!.address, page!.edition));
    } catch (error) {
      setFailure(error instanceof NexusError ? error.message : "That did not work.");
    } finally {
      setRewriting(false);
    }
  }

  function wire(frame: HTMLIFrameElement) {
    const inside = frame.contentDocument;
    if (!inside) return;
    const linkAt = (event: Event) =>
      (event.target as Element | null)?.closest?.("a[href]") ?? null;

    const follow = (event: MouseEvent) => {
      const link = linkAt(event);
      if (!link) return;
      event.preventDefault();
      const href = link.getAttribute("href")!;
      const stray = /^anomaly:(\d+)\.(\d+)$/.exec(href);
      if (stray) {
        // It stays on the page, only fainter.
        keep({ mystery: Number(stray[1]), n: Number(stray[2]) }).then(() => {
          setKept(true);
          const trace = link.closest<HTMLElement>(".stray");
          if (trace) Object.assign(trace.style, { animation: "none", opacity: "0.5" });
        }, () => {});
        return;
      }
      if (href.startsWith("#")) {
        inside.getElementById(href.slice(1))?.scrollIntoView();
      } else if (href.startsWith(SCHEME)) {
        const next = href.slice(SCHEME.length);
        if (event.button === 1 || event.ctrlKey || event.metaKey)
          openTab(next, address, false);
        else if (event.button === 0) go(next, address);
      }
    };
    inside.addEventListener("click", follow);
    inside.addEventListener("auxclick", follow);
    let resting: ReturnType<typeof setTimeout> | undefined;
    const point = (event: Event) => {
      const href = linkAt(event)?.getAttribute("href") ?? "";
      const target = href.startsWith(SCHEME) ? href.slice(SCHEME.length) : "";
      onHover(target);
      clearTimeout(resting);
      if (target && target !== address)
        resting = setTimeout(() => expectVisit(reality, target, address), REST);
    };
    inside.addEventListener("mouseover", point);
    inside.addEventListener("focusin", point);
  }

  return (
    <div className="flex h-full flex-col">
      <iframe
        title={page.title}
        sandbox="allow-same-origin"
        srcDoc={document}
        className="block min-h-0 w-full flex-1 border-0 bg-white"
        onLoad={(event) => wire(event.currentTarget)}
      />
      {kept && (
        <p role="status" className="shrink-0 border-t border-ink/40 bg-enamel px-3 py-2 font-engraved text-lg italic">
          It is in your journal now.{" "}
          <button className="underline underline-offset-4 hover:text-signal-ink" onClick={() => go("#")}>
            Look at it
          </button>
        </p>
      )}
      {!!page.since?.length && (
        <section aria-label="Out of date" className="flex shrink-0 flex-wrap items-center gap-x-4 border-t border-ink/40 bg-enamel px-3 py-2">
          <p className="min-w-0 flex-1 truncate" title={page.since.join(" ")}>
            Written {page.age} days ago. Since then: {page.since.at(-1)}
          </p>
          <button
            className="font-engraved text-lg underline decoration-1 underline-offset-4 hover:text-signal-ink"
            onClick={rewrite}
          >
            See what it says now
          </button>
          {failure && !editionsOpen && <p role="alert" className="basis-full">{failure}</p>}
        </section>
      )}
      <People key={page.edition} reality={reality} address={page.address} />
      {editionsOpen && (
        <Editions
          reality={reality}
          page={page}
          failure={failure}
          onPage={show}
          onRewrite={rewrite}
        />
      )}
    </div>
  );
}

"use client";

import { useEffect, useMemo, useState } from "react";
import { abandon, expectVisit, keep, NexusError, useLine, visit, type WebPage, writeEdition } from "@/lib/nexus";
import { play } from "@/lib/sound";
import { type Entry, useSession } from "@/stores/session";
import Editions from "./Editions";
import People from "./People";
import Tuning from "./Tuning";
import { Button } from "./ui";

const SCHEME = "elsewhere://";
/** How long a pointer rests on a link before it counts as interest. */
const REST = 250;
const POLICY = "default-src 'none'; style-src 'unsafe-inline'";

const ADVICE: Record<string, string> = {
  no_credentials: "ELSEWHERE is set to a model on somebody else's computer, without the means to use it. Choose a local one in the settings.",
  offline: "New pages are written on this computer by Ollama, which is not answering. It is usually back within a few seconds. Pages you have found still open.",
  model_missing: "It can be fetched in the settings, once. Pages you have found still open.",
  out_of_memory: "The next attempt asks for less. If it goes on, close something large, or let the processor do it in the settings.",
  timeout: "The model may still be loading, or this computer may be busy.",
  bad_answer: "A small model sometimes loses the thread. Trying again usually works.",
  model_error: "Trying again usually works. The log in the settings says more.",
  bad_address: "An address looks like somewhere.uni/something, without spaces.",
  unreachable: "ELSEWHERE is listening for it, and tries again by itself.",
  archive_closed: "It is being woken, and this is tried again by itself.",
  cancelled: "Nothing of it was kept, and it can be asked for again.",
};
/** What can be put right in the settings. */
const IN_SETTINGS = ["no_credentials", "offline", "model_missing", "out_of_memory", "model_error"];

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
  onKey,
  onSettings,
  editionsOpen,
  closeEditions,
  bare,
}: {
  reality: string;
  entry: Entry;
  onHover: (address: string) => void;
  /** Keys pressed inside a page. */
  onKey: (event: KeyboardEvent) => boolean;
  onSettings: () => void;
  editionsOpen: boolean;
  closeEditions: () => void;
  /** Only the page, without anything around it. */
  bare?: boolean;
}) {
  const { go, openTab, arrived } = useSession.getState();
  const [page, setPage] = useState<WebPage | null>(null);
  const [problem, setProblem] = useState<NexusError | null>(null);
  const [attempt, setAttempt] = useState(0);
  const [rewriting, setRewriting] = useState(false);
  const [failure, setFailure] = useState("");
  const [kept, setKept] = useState(false);
  const { address, source } = entry;
  const back = useLine((line) => line.since);
  const failedAt = problem?.code === "unreachable" || problem?.code === "archive_closed" ? back : null;
  const [seenBack, setSeenBack] = useState(back);
  // The line is there again, so what failed for want of it is tried again.
  if (back !== seenBack) {
    setSeenBack(back);
    if (failedAt !== null) {
      setProblem(null);
      setAttempt(attempt + 1);
    }
  }

  useEffect(() => {
    let current = true;
    visit(reality, address, source).then(
      (found) => {
        if (!current) return;
        setPage(found);
        if (found.discovered) play("arrive");
        if (found.html.includes('class="stray"')) play("stray");
        arrived(reality, address, found.address, found.title);
      },
      (error) => {
        if (!current) return;
        setProblem(error);
        if (error.code !== "cancelled") play("lost");
      },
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
    const gone = problem.code === "cancelled";
    return (
      <div className="settle flex h-full flex-col justify-center overflow-auto bg-night p-8 font-engraved text-ivory sm:p-16" role={gone ? "status" : "alert"}>
        <h2 className="max-w-[24ch] text-4xl text-balance break-words italic sm:text-5xl">{gone ? `${address} was let go` : `${address} did not come through`}</h2>
        {!gone && <p className="mt-5 max-w-[60ch] text-body text-rust">{problem.message}</p>}
        <p className="mt-3 max-w-[60ch] text-body">{ADVICE[problem.code] ?? "Trying again may help."}</p>
        <div className="mt-8 flex flex-wrap items-center gap-6">
          <Button kind="main" onClick={() => {
            setProblem(null);
            setAttempt(attempt + 1);
          }}>
            {gone ? "Tune in again" : "Try again"}
          </Button>
          {IN_SETTINGS.includes(problem.code) && <Button onClick={onSettings}>Look at the settings</Button>}
        </div>
      </div>
    );
  }
  if (!page || !document || rewriting)
    return <Tuning reality={reality} address={address} again={rewriting} onLetGo={() => {
      // The visit that is waiting for it is told, and says so above. If it was never begun there is nobody to tell.
      abandon(reality, address).then(({ abandoned }) => !abandoned && !rewriting && setProblem(new NexusError("cancelled", "")), () => {});
    }} />;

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
      setFailure(error instanceof NexusError ? (error.code === "cancelled" ? "" : error.message) : "That did not work.");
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
          play("stray");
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
    inside.addEventListener("keydown", (event) => void onKey(event));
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
      {kept && !bare && (
        <p role="status" className="settle shrink-0 border-t border-rule bg-panel px-4 py-2 font-engraved text-body text-sky italic">
          It is in your journal now.{" "}
          <Button kind="quiet" className="py-0" onClick={() => go("#")}>Look at it</Button>
        </p>
      )}
      {!bare && !!page.since?.length && (
        <section aria-label="Out of date" className="flex shrink-0 flex-wrap items-center gap-x-5 border-t border-rule bg-panel px-4 py-2">
          <p className="min-w-0 flex-1 truncate" title={page.since.join(" ")}>
            Written {page.age} days ago. Since then: {page.since.at(-1)}
          </p>
          <Button kind="quiet" className="py-0" onClick={rewrite}>See what it says now</Button>
          {failure && !editionsOpen && <p role="alert" className="basis-full text-rust">{failure}</p>}
        </section>
      )}
      {!bare && <People key={page.edition} reality={reality} address={page.address} />}
      {editionsOpen && (
        <Editions
          reality={reality}
          page={page}
          failure={failure}
          onPage={show}
          onRewrite={rewrite}
          onClose={closeEditions}
        />
      )}
    </div>
  );
}

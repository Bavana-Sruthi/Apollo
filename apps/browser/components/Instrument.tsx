"use client";

import { type ReactNode, useCallback, useEffect, useRef, useState } from "react";
import {
  backUp,
  bringIn,
  changeSettings,
  checkBackup,
  clearDrafts,
  exportAt,
  fetchModel,
  getHoldings,
  getLog,
  getSystem,
  type Holdings,
  listRealities,
  NexusError,
  order,
  type Reality,
  removeAside,
  removeBackup,
  restoreBackup,
  type Settings,
  stopFetching,
  type System,
} from "@/lib/nexus";
import { useLook } from "@/lib/look";
import { play } from "@/lib/sound";
import { Button, Choice, Dialog, Meter, Problem, size, Switch } from "./ui";

export type Panel = "writing" | "look" | "archive" | "condition";
const PANELS: [Panel, string][] = [
  ["writing", "Writing"],
  ["look", "Look and sound"],
  ["archive", "Archive"],
  ["condition", "Condition"],
];

const some = (count: number, what: string) => `${count.toLocaleString("en")} ${what}${count === 1 ? "" : "s"}`;
const explain = (error: unknown) => (error instanceof NexusError ? error.message : "That did not work.");

/** What the instrument says of itself, looked up every few seconds while somebody is looking. */
export function useSystem(every = 4000) {
  const [system, setSystem] = useState<System | null>(null);
  const [problem, setProblem] = useState("");
  const look = useCallback(
    () => getSystem().then((found) => {
      setSystem(found);
      setProblem("");
    }, (error) => setProblem(explain(error))),
    [],
  );
  useEffect(() => {
    let timer: ReturnType<typeof setTimeout>;
    let here = true;
    const again = () => look().finally(() => {
      if (here) timer = setTimeout(again, every);
    });
    again();
    return () => {
      here = false;
      clearTimeout(timer);
    };
  }, [look, every]);
  return { system, problem, look };
}

/** The back of the instrument: everything that can be set, and how it is doing. */
export default function Instrument({ panel = "writing", onClose, onGuide }: { panel?: Panel; onClose: () => void; onGuide?: () => void }) {
  const [shown, setShown] = useState<Panel>(panel);
  const { system, problem, look } = useSystem();
  return (
    <Dialog title="The back of the instrument" wide onClose={onClose}>
      <div className="grid gap-x-12 gap-y-6 md:grid-cols-[10rem_1fr]">
        <nav aria-label="Settings" className="flex flex-wrap gap-x-6 gap-y-1 self-start md:sticky md:top-0 md:flex-col">
          {PANELS.map(([each, name]) => (
            <button key={each} type="button" aria-current={each === shown || undefined} onClick={() => setShown(each)}
              className={`py-1.5 text-left text-body ${each === shown ? "text-gold italic" : "text-faded hover:text-ivory"}`}>
              {name}
            </button>
          ))}
          {onGuide && <button type="button" onClick={onGuide} className="py-1.5 text-left text-body text-faded hover:text-ivory md:mt-4">Show me round</button>}
        </nav>
        <div className="min-h-[56dvh] min-w-0">
          {problem && <div className="mb-5"><Problem>{problem}</Problem></div>}
          {shown === "look" ? <LookPanel /> : shown === "archive" ? <ArchivePanel system={system} onChange={look} /> : !system ? (
            <p role="status" className="text-body text-faded italic">Reading the dials.</p>
          ) : shown === "writing" ? <WritingPanel system={system} onChange={look} /> : <ConditionPanel system={system} onChange={look} />}
        </div>
      </div>
    </Dialog>
  );
}

function WritingPanel({ system, onChange }: { system: System; onChange: () => void }) {
  const [problem, setProblem] = useState("");
  const { settings, changed, model } = system;
  const change = (what: Parameters<typeof changeSettings>[0]) => {
    setProblem("");
    play("touch");
    changeSettings(what).then(onChange, (error) => setProblem(explain(error)));
  };
  const models = [...new Set([settings.model, ...(model.installed ?? []).map((one) => one.name)])];
  return (
    <>
      <p className="mb-5 max-w-[62ch] text-body">
        Pages, people and worlds are written on this computer by a language model. Nothing is sent anywhere. {system.advice.said}
      </p>
      {problem && <div className="mb-5"><Problem>{problem}</Problem></div>}
      <Choice label="Written by" value={settings.model} options={models.map((name) => [name, name] as const)} onChange={(name) => change({ model: name })}
        note={model.state === "model_missing" ? <Fetch system={system} onChange={onChange} /> : "Only one is ever in memory. qwen3:4b is what ELSEWHERE was made and measured with; larger ones are slower on most computers."} />
      <Choice label="Runs on" value={settings.inference} options={[["auto", "Whatever works"], ["gpu", "Graphics card"], ["cpu", "Processor"]] as const} onChange={(inference) => change({ inference })}
        note="“Whatever works” uses the graphics card, falls back to the processor if that fails, and tries the card again later." />
      <Choice label="Attention" value={settings.context} options={[[2048, "Short"], [4096, "Usual"], [8192, "Long"]] as const} onChange={(context) => change({ context })}
        note="How much the model can have in mind at once. Long needs more than 4 GB on the graphics card." />
      <Choice label="Writes ahead" value={settings.write_ahead} options={[[0, "Never"], [1, "One page"], [2, "Two pages"], [4, "Four pages"]] as const} onChange={(write_ahead) => change({ write_ahead })}
        note="While you read, the pages you are likeliest to open next are written. It stops by itself when memory is short." />
      <Choice label="Lets go of the model" value={settings.idle_minutes} options={[[2, "after 2 minutes"], [15, "after 15"], [60, "after an hour"]] as const} onChange={(idle_minutes) => change({ idle_minutes })}
        note="Once nobody has asked for anything. Loading it again takes about ten seconds." />
      <Choice label="Time in new worlds" value={settings.world_days} options={[[0, "stands still"], [1, "a day a day"], [24, "a day an hour"], [120, "a season a day"]] as const} onChange={(world_days) => change({ world_days })}
        note="For worlds found from now on. Each has a clock of its own in its chronicle." />
      {changed.filter((key) => key !== "welcomed").length > 0 && (
        <Button kind="quiet" className="mt-4" onClick={() => change({ model: null, inference: null, context: null, write_ahead: null, idle_minutes: null, world_days: null, memory_tight_mb: null })}>
          Back to how it came
        </Button>
      )}
    </>
  );
}

/** Asks for a model that is not there, and shows it arriving. */
export function Fetch({ system, onChange }: { system: System; onChange: () => void }) {
  const [problem, setProblem] = useState("");
  const { fetching, settings } = system;
  const running = fetching?.state === "running";
  const share = fetching?.total_bytes ? fetching.done_bytes / fetching.total_bytes : null;
  return (
    <span className="block">
      {running ? (
        <span className="block max-w-md">
          <Meter label={`${fetching.model} is arriving`} share={share ?? 0} warn={2} say={share === null ? "asking" : `${size(fetching.done_bytes)} of ${size(fetching.total_bytes)}`} />
          <Button kind="quiet" onClick={() => stopFetching().then(onChange, () => {})}>Stop. What has arrived is kept</Button>
        </span>
      ) : (
        <>
          <span className="block max-w-[58ch]">
            {settings.model} is not on this computer yet. It is fetched once from ollama.com, {settings.model === "qwen3:4b" ? "2.5 GB" : "several GB"}. This is the only time ELSEWHERE needs the internet.
          </span>
          {(problem || fetching?.problem) && <span className="mt-2 block text-rust">{problem || fetching?.problem}</span>}
          <Button kind="main" className="mt-4" onClick={() => {
            setProblem("");
            fetchModel(settings.model).then(onChange, (error) => setProblem(explain(error)));
          }}>
            {fetching?.state === "stopped" || fetching?.state === "failed" ? "Go on fetching it" : `Fetch ${settings.model}`}
          </Button>
        </>
      )}
    </span>
  );
}

function LookPanel() {
  const { motion, ambient, touches, volume, set } = useLook();
  return (
    <>
      <Choice label="Movement" value={motion} options={[["auto", "As this computer does"], ["full", "All of it"], ["less", "None"]] as const} onChange={(next) => set({ motion: next })} />
      <Switch label="The sound of the room" on={ambient} onChange={(on) => set({ ambient: on })} note="A low tone, a different one in every world." />
      <Switch label="Small sounds" on={touches} onChange={(on) => {
        set({ touches: on });
        if (on) play("found");
      }} note="When something is found, arrives, or does not belong. Nothing is only heard: whatever sounds can also be seen." />
      <div className="flex flex-wrap items-center border-t border-rule py-4">
        <label htmlFor="volume" className="w-full text-body sm:w-56">Loudness</label>
        <input id="volume" type="range" min={0} max={1} step={0.05} value={volume} disabled={!ambient && !touches} onChange={(event) => set({ volume: Number(event.target.value) })}
          onPointerUp={() => play("arrive")} className="w-56 disabled:opacity-40" />
      </div>
      <p className="mt-4 max-w-[62ch] text-note text-faded">These are kept in this browser. Websites in other worlds look as they were made and are never recoloured.</p>
    </>
  );
}

/** Asks once more before something that cannot be undone. */
function Certain({ children, question, yes, onYes }: { children: ReactNode; question: ReactNode; yes: string; onYes: () => Promise<unknown> }) {
  const [asking, setAsking] = useState(false);
  const [busy, setBusy] = useState(false);
  if (!asking) return <Button kind="quiet" className="text-note" onClick={() => setAsking(true)}>{children}</Button>;
  return (
    <div role="alertdialog" aria-label={yes} className="settle mt-2 w-full border-l-2 border-gold pl-4">
      <p className="max-w-[58ch] text-note">{question}</p>
      <div className="mt-2 flex gap-5">
        <Button className="px-4 py-1.5 text-note" autoFocus disabled={busy} onClick={() => {
          setBusy(true);
          onYes().finally(() => {
            setBusy(false);
            setAsking(false);
          });
        }}>{busy ? "One moment." : yes}</Button>
        <Button kind="quiet" className="text-note" disabled={busy} onClick={() => setAsking(false)}>Leave it</Button>
      </div>
    </div>
  );
}

function ArchivePanel({ system, onChange }: { system: System | null; onChange: () => void }) {
  const [holdings, setHoldings] = useState<Holdings | null>(null);
  const [realities, setRealities] = useState<Reality[]>([]);
  const [said, setSaid] = useState("");
  const [problem, setProblem] = useState("");
  const [busy, setBusy] = useState(false);
  const file = useRef<HTMLInputElement>(null);
  const look = useCallback(() => Promise.all([getHoldings().then(setHoldings), listRealities().then(setRealities)]).catch((error) => setProblem(explain(error))), []);
  useEffect(() => void look(), [look]);

  async function act(what: () => Promise<string>) {
    setProblem("");
    setSaid("");
    setBusy(true);
    try {
      setSaid(await what());
      play("found");
      await look();
      onChange();
    } catch (error) {
      play("lost");
      setProblem(explain(error));
    } finally {
      setBusy(false);
    }
  }
  const day = (at: string) => new Date(at).toLocaleString();

  return (
    <>
      <p className="max-w-[62ch] text-body">
        Everything that was ever found, written or said is in the archive on this computer
        {system && holdings && `: ${some(system.archive.universes, "world")}, ${some(system.archive.pages, "page")}, ${some(system.archive.messages, "letter")}, ${size(holdings.bytes)}`}.
      </p>
      <div role="status" className="mt-3 min-h-7 text-body text-gold italic">{busy ? "One moment." : said}</div>
      {problem && <Problem>{problem}</Problem>}

      <section className="mt-4 border-t border-rule pt-5" aria-label="Backups">
        <h3 className="text-title italic">Backups</h3>
        <p className="mt-1 max-w-[62ch] text-note text-faded">One is made every week by itself, and before a new version changes the archive. Copy them to another disk now and then: {holdings?.folder}</p>
        <Button kind="main" className="mt-4" disabled={busy} onClick={() => act(async () => {
          const made = await backUp();
          return `Backed up and read back: ${made.rows.toLocaleString("en")} entries, ${size(made.bytes)}.`;
        })}>Make a backup</Button>
        <ul className="mt-5">
          {holdings?.backups.map((one) => (
            <li key={one.name} className="flex flex-wrap items-baseline gap-x-6 gap-y-1 border-t border-rule py-2.5">
              <span className="min-w-60 flex-1 text-note">{day(one.made_at)}<span className="ml-3 font-dial text-dial text-faded">{size(one.bytes)}{one.automatic ? ", by itself" : ""}</span></span>
              <Button kind="quiet" className="text-note" disabled={busy} onClick={() => act(async () => {
                const found = await checkBackup(one.name);
                return `It is whole: ${some(found.universes, "world")} and ${some(found.pages, "page")}, from ${day(found.made_at)}.`;
              })}>Check it</Button>
              <Certain yes="Put this back" question={<>The archive will be as it was on {day(one.made_at)}. What is in it now is set aside, not deleted, and can be discarded below.</>}
                onYes={() => act(async () => {
                  const done = await restoreBackup(one.name);
                  return `The archive is as it was, with ${some(done.universes, "world")}.`;
                })}>Put it back</Certain>
              <Certain yes="Delete this backup" question="This backup will be gone for good. The archive is not touched." onYes={() => act(async () => {
                await removeBackup(one.name);
                return "That backup is gone.";
              })}>Delete</Certain>
            </li>
          ))}
        </ul>
      </section>

      {!!holdings?.set_aside.length && (
        <section className="mt-7 border-t border-rule pt-5" aria-label="Set aside">
          <h3 className="text-title italic">Set aside</h3>
          <p className="mt-1 max-w-[62ch] text-note text-faded">What the archive was before a backup was put back.</p>
          <ul className="mt-3">
            {holdings.set_aside.map((one) => (
              <li key={one.name} className="flex flex-wrap items-baseline gap-x-6 border-t border-rule py-2.5">
                <span className="flex-1 font-dial text-dial">{one.name.slice(-14).replace(/(\d{4})(\d\d)(\d\d)(\d\d)(\d\d)\d\d/, "$1-$2-$3 $4:$5")}, {size(one.bytes)}</span>
                <Certain yes="Discard it" question="Everything that was only in there will be gone for good." onYes={() => act(async () => {
                  await removeAside(one.name);
                  return "It is gone.";
                })}>Discard</Certain>
              </li>
            ))}
          </ul>
        </section>
      )}

      <section className="mt-7 border-t border-rule pt-5" aria-label="Single worlds">
        <h3 className="text-title italic">One world at a time</h3>
        <p className="mt-1 max-w-[62ch] text-note text-faded">A file with everything about one world, letters included, that another ELSEWHERE can take in. It says nothing about any other world.</p>
        <ul className="mt-3 max-h-64 overflow-auto">
          {realities.map((one) => (
            <li key={one.id} className="flex items-baseline justify-between gap-6 border-t border-rule py-2 pr-2">
              <span className="text-note">{one.name} <span className="ml-2 font-dial text-dial text-faded">{one.id}</span></span>
              <a href={exportAt(one.id)} download className="text-note underline decoration-rule underline-offset-[5px] hover:text-gold">Pack it</a>
            </li>
          ))}
        </ul>
        <input ref={file} type="file" accept=".elsewhere" className="sr-only" tabIndex={-1} aria-label="A world somebody packed" onChange={(event) => {
          const chosen = event.target.files?.[0];
          event.target.value = "";
          if (chosen) act(async () => {
            const found = await bringIn(chosen);
            return `${found.name} is on the chart now, at ${found.id}.`;
          });
        }} />
        <Button className="mt-4" disabled={busy} onClick={() => file.current?.click()}>Take in a world somebody packed</Button>
      </section>

      <section className="mt-7 border-t border-rule pt-5" aria-label="Room">
        <h3 className="text-title italic">Room</h3>
        <div className="mt-2 flex flex-wrap items-baseline gap-x-6 text-note">
          <span className="flex-1">{holdings?.drafts ?? 0} pages were written ahead and not opened yet. {system && `${size(system.computer.disk_free_bytes)} free on this disk.`}</span>
          <Button kind="quiet" className="text-note" disabled={busy || !holdings?.drafts} onClick={() => act(async () => `${(await clearDrafts()).removed} are gone. They are written again if somebody goes there.`)}>Throw them away</Button>
        </div>
      </section>
    </>
  );
}

const LEVELS = { calm: "There is room.", tight: "Memory is short, so nothing is written ahead.", critical: "Memory is very short, so the model leaves as soon as it can." };
const STATES: Record<string, string> = { ready: "ready", offline: "Ollama is not answering", model_missing: "the model is not here yet", no_credentials: "not signed in" };

function ConditionPanel({ system, onChange }: { system: System; onChange: () => void }) {
  const { computer, model, nexus, archive, memory } = system;
  const [log, setLog] = useState<Awaited<ReturnType<typeof getLog>> | null>(null);
  const [said, setSaid] = useState("");
  const act = (what: Parameters<typeof order>[0], done: string) => () => {
    setSaid("");
    return order(what).then((answer) => {
      setSaid(answer.done ? done : "Not now, somebody is waiting for a page.");
      setTimeout(onChange, 1500);
    }, (error) => setSaid(explain(error)));
  };
  const loaded = model.loaded;
  const services: [string, string, boolean][] = [
    ["NEXUS", `running for ${nexus.up_seconds < 90 ? "a moment" : nexus.up_seconds < 5400 ? `${Math.round(nexus.up_seconds / 60)} minutes` : `${Math.round(nexus.up_seconds / 3600)} hours`}, ${nexus.memory_mb ?? "?"} MB`, true],
    ["Archive", `PostgreSQL ${archive.version.split(" ")[0]}, ${size(archive.bytes)}`, true],
    ["Model", `${STATES[model.state] ?? model.state}${loaded ? `, loaded, ${Math.round((100 * loaded.vram_bytes) / loaded.bytes)}% on the graphics card` : model.state === "ready" ? ", not loaded" : ""}`, model.state === "ready"],
  ];
  return (
    <>
      <dl>
        {services.map(([name, state, fine]) => (
          <div key={name} className="flex flex-wrap gap-x-4 border-t border-rule py-3">
            <dt className="w-32 text-body">{name}</dt>
            <dd className={`flex-1 font-dial text-dial leading-6 ${fine ? "text-faded" : "text-rust"}`}>{state}</dd>
          </div>
        ))}
      </dl>
      {model.state === "model_missing" && <div className="my-4"><Fetch system={system} onChange={onChange} /></div>}
      <div className="mt-4 grid gap-x-10 sm:grid-cols-2">
        <Meter label="Memory" share={1 - computer.free_mb / computer.memory_mb} say={`${(computer.free_mb / 1024).toFixed(1)} of ${Math.round(computer.memory_mb / 1024)} GB free`} />
        {computer.gpu ? (
          <Meter label="Graphics card" share={computer.gpu.used_mb / computer.gpu.total_mb} warn={1.1} say={`${(computer.gpu.used_mb / 1024).toFixed(1)} of ${(computer.gpu.total_mb / 1024).toFixed(1)} GB used${computer.gpu.busy_percent === null ? "" : `, ${computer.gpu.busy_percent}% busy`}`} />
        ) : (
          <Meter label="Graphics card" share={null} say="none that says anything" />
        )}
      </div>
      <p className="mt-3 text-note text-faded">
        {LEVELS[memory.level]} {computer.gpu?.name}{computer.gpu && ", "}{computer.cores} cores, {computer.system}. ELSEWHERE {system.version}.
        {model.asks_for && ` The model asks for ${model.asks_for}.`}
        <span className="mt-1 block">© 2026 Bavana Sruthi. Apache License 2.0. The work of others in it is listed in THIRD_PARTY_NOTICES.md.</span>
      </p>

      <section className="mt-6 border-t border-rule pt-5" aria-label="Putting it right">
        <h3 className="text-title italic">Putting it right</h3>
        <div className="mt-3 flex flex-wrap gap-3">
          <Button className="px-4 py-2 text-note" onClick={act("unload", "The model has left memory.")}>Let go of the model</Button>
          <Button className="px-4 py-2 text-note" onClick={act("recover", "It will try the graphics card with the next page.")}>Try the graphics card again</Button>
          {system.supervised && <Button className="px-4 py-2 text-note" onClick={act("restart-everything", "Starting again. This takes a few seconds.")}>Start everything again</Button>}
        </div>
        <p role="status" className="mt-3 min-h-6 text-note text-gold italic">{said}</p>
        {system.supervised && (
          <Certain yes="Close ELSEWHERE" question="Everything is kept. What is being written now is not. This window will have nothing to talk to until ELSEWHERE is started again." onYes={act("stop", "ELSEWHERE is closing. You can close this window.")}>Close ELSEWHERE</Certain>
        )}
      </section>

      <section className="mt-6 border-t border-rule pt-5" aria-label="Log">
        <Button kind="quiet" aria-expanded={!!log} onClick={() => (log ? setLog(null) : getLog().then(setLog, (error) => setSaid(explain(error))))}>{log ? "Put the log away" : "Show the log"}</Button>
        {log && (
          <>
            <pre tabIndex={0} aria-label="The last lines of the log" className="mt-3 max-h-80 overflow-auto bg-deep p-3 font-dial text-[0.68rem] leading-5 whitespace-pre-wrap">
              {log.lines.slice(-150).map((line, n) => (
                <span key={n} className={`block ${line.level === "error" ? "text-rust" : line.level === "warning" ? "text-gold" : "text-faded"}`}>{new Date(line.at * 1000).toLocaleTimeString()} {line.text}</span>
              ))}
              {!log.lines.length && "Nothing has been written down."}
            </pre>
            <div className="mt-2 flex flex-wrap gap-6">
              <Button kind="quiet" className="text-note" onClick={() => navigator.clipboard.writeText(log.lines.map((line) => `${new Date(line.at * 1000).toISOString()} ${line.level} ${line.text}`).join("\n")).then(() => setSaid("Copied."), () => {})}>Copy it</Button>
              {log.folder && <span className="font-dial text-dial leading-7 text-faded">Older ones: {log.folder}</span>}
            </div>
          </>
        )}
      </section>
    </>
  );
}

/** The settings that suit this computer, if they are not the ones it has. */
export const wanting = (advice: System["advice"]["settings"], now: Settings) =>
  Object.fromEntries(Object.entries(advice).filter(([key, value]) => now[key as keyof Settings] !== value)) as Partial<Settings>;

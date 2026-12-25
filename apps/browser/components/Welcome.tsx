"use client";

import { useState } from "react";
import { changeSettings, type System } from "@/lib/nexus";
import { Fetch, useSystem, wanting } from "./Instrument";
import { Button, Dialog, Icon, size } from "./ui";

/** Shows a first visitor round. Every step can be skipped, and nothing is fetched or changed without being asked for. */
export default function Welcome({ onClose, onSeek }: { onClose: () => void; onSeek: (wish: string) => void }) {
  const [step, setStep] = useState(0);
  const { system, problem, look } = useSystem(1500);
  const [wish, setWish] = useState(() => WISHES[Math.floor(Math.random() * WISHES.length)]);
  const ready = system?.model.state === "ready";

  const done = () => {
    changeSettings({ welcomed: true }).catch(() => {});
    onClose();
  };
  const titles = ["What this is", "What it runs on", "How it works here", "Somewhere to begin"];

  return (
    <Dialog title={titles[step]} onClose={done}>
      <ol className="mb-6 flex gap-2" aria-label="Steps">
        {titles.map((title, n) => (
          <li key={title} aria-current={n === step ? "step" : undefined} className={`h-1 flex-1 ${n <= step ? "bg-gold" : "bg-rule"}`}><span className="sr-only">{title}</span></li>
        ))}
      </ol>

      {step === 0 && (
        <div className="space-y-4 text-body">
          <p>ELSEWHERE tunes to realities that never existed, and lets you browse their internet. Each has its own laws, its own past, and people who find it all quite ordinary.</p>
          <p>A page is written the first time somebody opens its address, and stays as it was found. You can write to the people behind it. Time passes there, if you let it. Now and then something is in the wrong world.</p>
          <p className="border-l-2 border-gold pl-4">Every world, name, price and opinion in it is invented by a language model on this computer. None of it is real, and none of it leaves this computer.</p>
        </div>
      )}

      {step === 1 && (
        <div className="text-body">
          {problem && <p role="alert" className="text-rust">{problem}</p>}
          {!system ? <p role="status" className="text-faded italic">Reading the dials.</p> : (
            <>
              <Checks system={system} />
              {system.model.state === "model_missing" && <div className="mt-5 border-t border-rule pt-5"><Fetch system={system} onChange={look} /></div>}
              {system.model.state === "offline" && (
                <p className="mt-5">Ollama, which runs the model, is not answering. ELSEWHERE starts one of its own, so this usually passes within a few seconds. If it does not, close ELSEWHERE and start it again.</p>
              )}
            </>
          )}
        </div>
      )}

      {step === 2 && system && <Suits system={system} onChange={look} />}

      {step === 3 && (
        <form className="text-body" onSubmit={(event) => {
          event.preventDefault();
          changeSettings({ welcomed: true }).catch(() => {});
          onSeek(wish.trim());
        }}>
          <p>Say what kind of place you would like to find, as loosely as you like. Finding one takes a minute or two, and you can watch it come through.</p>
          <label htmlFor="first" className="sr-only">What kind of place</label>
          <textarea id="first" value={wish} maxLength={500} rows={2} onChange={(event) => setWish(event.target.value)}
            className="mt-5 w-full resize-none border-0 border-b border-edge bg-transparent py-2 text-title italic focus:border-gold focus:outline-none" />
          <Button kind="quiet" className="text-note" onClick={() => setWish((now) => WISHES[(WISHES.indexOf(now) + 1) % WISHES.length])}>Another idea</Button>
          {!ready && <p className="mt-4 text-note text-rust">The model is not here yet, so nothing new can be found. The Dream Economy is on the chart already, but its pages have to be written too.</p>}
          <div className="mt-7 flex flex-wrap items-center gap-6">
            <Button kind="main" type="submit" disabled={!ready || !wish.trim()}>Find it</Button>
            <Button kind="quiet" onClick={done}>I will look round by myself</Button>
          </div>
        </form>
      )}

      {step < 3 && (
        <div className="mt-8 flex flex-wrap items-center gap-6">
          <Button kind="main" disabled={step > 0 && !system} onClick={() => setStep(step + 1)}>Go on</Button>
          {step > 0 && <Button kind="quiet" onClick={() => setStep(step - 1)}>Back</Button>}
          <Button kind="quiet" className="ml-auto text-faded" onClick={done}>Skip this</Button>
        </div>
      )}
    </Dialog>
  );
}

function Checks({ system }: { system: System }) {
  const { computer, model, archive, fetching, advice } = system;
  const rows: [string, string, boolean | null][] = [
    ["Archive", `PostgreSQL ${archive.version.split(" ")[0]} is open`, true],
    ["Ollama", model.state === "offline" ? "not answering" : `${model.version ? `version ${model.version} ` : ""}is answering`, model.state !== "offline"],
    ["Model", model.state === "ready" ? `${system.settings.model} is here` : fetching?.state === "running" ? "on its way" : "not here yet", model.state === "ready"],
    ["Memory", `${Math.round(computer.memory_mb / 1024)} GB, ${(computer.free_mb / 1024).toFixed(1)} free now`, computer.memory_mb > 7500],
    ["Graphics card", computer.gpu ? `${computer.gpu.name}, ${Math.round(computer.gpu.total_mb / 1024)} GB` : "none that can help", computer.gpu ? true : null],
    ["Disk", `${size(computer.disk_free_bytes)} free`, computer.disk_free_bytes > (model.state === "ready" ? 2e9 : 6e9)],
  ];
  return (
    <>
      <dl>
        {rows.map(([name, said, fine]) => (
          <div key={name} className="flex items-baseline gap-4 border-t border-rule py-2.5">
            <span aria-hidden className={`size-2 shrink-0 self-center ${fine === null ? "border border-edge" : fine ? "bg-gold" : "bg-rust"}`} />
            <dt className="w-36">{name}</dt>
            <dd className={`flex-1 text-note ${fine === false ? "text-rust" : "text-faded"}`}>{said}</dd>
          </div>
        ))}
      </dl>
      <p className="mt-4 text-note text-faded">{advice.said}</p>
    </>
  );
}

function Suits({ system, onChange }: { system: System; onChange: () => void }) {
  const want = wanting(system.advice.settings, system.settings);
  const [applied, setApplied] = useState(false);
  return (
    <div className="space-y-4 text-body">
      <p>{system.advice.said} {Object.keys(want).length ? "The instrument can be set to suit this computer." : applied ? "The instrument is set to suit it." : "The instrument is set to suit it already."}</p>
      {!!Object.keys(want).length && (
        <Button onClick={() => changeSettings(want).then(() => {
          setApplied(true);
          onChange();
        }, () => {})}>Set it for me</Button>
      )}
      <ul className="space-y-3 border-t border-rule pt-4 text-note">
        {([["search", "Type an address, or words to search for, at the top of a page. Links go where you would expect."],
          ["letters", "Under every page are the people behind it. They answer letters, and remember you."],
          ["settings", "The back of the instrument has everything that can be set, backups, and how it is doing."],
          ["help", "Press ? anywhere to see the keys."]] as const).map(([icon, text]) => (
          <li key={icon} className="flex gap-4"><span className="text-gold"><Icon name={icon} size={22} /></span>{text}</li>
        ))}
      </ul>
      <p className="text-note text-faded">Once the model is here, nothing needs the internet. You can pull the plug.</p>
    </div>
  );
}

const WISHES = [
  "a country where every shadow has to be registered",
  "a town that votes on the weather",
  "a place where the sea left and sends letters",
  "somewhere silence is sold by the metre",
  "a republic run by its librarians",
  "a world in which every door remembers who used it",
  "an island where nobody is allowed to be on time",
];

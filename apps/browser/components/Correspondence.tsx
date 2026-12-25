"use client";

import { type FormEvent, Fragment, type KeyboardEvent, useEffect, useRef, useState } from "react";
import {
  getCorrespondence,
  type Inhabitant,
  type Medium,
  type Message,
  NexusError,
  type RealityDetail,
  write,
} from "@/lib/nexus";
import { useSession } from "@/stores/session";
import Trace from "./Trace";

const PLAIN = ["#ece7d6", "#241d2b", "#7a2436", "#b9ad8c", "#ddd6bf"] as const;

const WORDS: Record<Medium, { send: string; field: string; signed: string; empty: string; wait: string }> = {
  letter: {
    send: "Post it",
    field: "Your letter",
    signed: "Signed",
    empty: "Nothing has passed between you yet.",
    wait: "is reading your letter.",
  },
  message: {
    send: "Send",
    field: "Private message",
    signed: "Posting as",
    empty: "No messages between you.",
    wait: "is typing.",
  },
  portal: {
    send: "Submit enquiry",
    field: "Nature of your enquiry",
    signed: "Name of applicant",
    empty: "No enquiry is on file. Write in the space provided.",
    wait: "has your enquiry in front of them.",
  },
};

/** What passes between a visitor and one inhabitant, on whatever paper their site uses. */
export default function Correspondence({
  reality,
  detail,
  address,
}: {
  reality: string;
  detail: RealityDetail | null;
  /** `@` and their number. */
  address: string;
}) {
  const { go, arrived } = useSession.getState();
  const id = Number(address.slice(1));
  const [person, setPerson] = useState<Inhabitant | null>(null);
  const [messages, setMessages] = useState<Message[]>([]);
  /** The answer being written, or null when nobody is writing. */
  const [coming, setComing] = useState<string | null>(null);
  const [problem, setProblem] = useState("");
  const [draft, setDraft] = useState("");
  const [signed, setSigned] = useState(() => localStorage.getItem(`signed ${reality}`) ?? "");
  const here = useRef(true);
  const end = useRef<HTMLDivElement>(null);

  useEffect(() => {
    here.current = true;
    getCorrespondence(reality, id).then(
      ({ messages: past, ...who }) => {
        if (!here.current) return;
        setPerson(who);
        setMessages(past);
        arrived(reality, address, address, who.name);
      },
      (error) => here.current && setProblem(error instanceof NexusError ? error.message : "That did not work."),
    );
    return () => {
      here.current = false;
    };
  }, [reality, id, address, arrived]);

  useEffect(() => {
    end.current?.scrollIntoView({ block: "end" });
  }, [messages, coming]);

  async function send(text?: string) {
    setProblem("");
    setComing("");
    try {
      await write(reality, id, { text, signed }, (line) => {
        if (!here.current) return;
        if (line.kept) {
          const kept = line.kept;
          setDraft("");
          setMessages((past) => [...past, kept]);
        } else if (line.piece) {
          setComing((heard) => (heard ?? "") + line.piece);
        } else if (line.done) {
          const done = line.done;
          setMessages((past) => [...past, done]);
          setComing(null);
        }
      });
    } catch (error) {
      // They were still writing from before, or have finished by now. Either way the answer will be kept.
      if (!text && error instanceof NexusError && (error.code === "busy" || error.code === "nobody")) {
        for (let tries = 0; here.current && tries < 90; tries++) {
          const past = await getCorrespondence(reality, id).then((all) => all.messages, () => []);
          if (past.length && !past.at(-1)!.from_visitor) {
            if (here.current) setMessages(past);
            return;
          }
          await new Promise((resolve) => setTimeout(resolve, 2000));
        }
      }
      if (here.current) setProblem(error instanceof NexusError ? error.message : "That did not work.");
    } finally {
      if (here.current) setComing(null);
    }
  }

  function submit(event: FormEvent) {
    event.preventDefault();
    const text = draft.trim();
    if (!text || coming !== null) return;
    localStorage.setItem(`signed ${reality}`, signed.trim());
    send(text);
  }

  if (!person) {
    return (
      <p className="h-full bg-night p-8 font-engraved text-xl text-ivory italic sm:p-16" role={problem ? "alert" : "status"}>
        {problem || "Looking for the address."}
      </p>
    );
  }

  const [ground, ink, accent, second, panel] = person.colours ?? detail?.identity?.palettes[0] ?? PLAIN;
  const words = WORDS[person.medium];
  const portal = person.medium === "portal";
  const chat = person.medium === "message";
  const face = chat ? "font-dial text-sm leading-relaxed" : "text-xl leading-relaxed";
  const waiting = messages.at(-1)?.from_visitor && coming === null;

  const sheet = (message: Pick<Message, "from_visitor" | "text" | "signed"> & { aside?: Message["aside"] }, n: number) => {
    const mine = message.from_visitor;
    const who = mine ? message.signed || "You" : person.name;
    if (chat)
      return (
        <li key={n} className={`border-l-4 py-1 pl-4 ${face}`} style={{ borderColor: mine ? second : accent }}>
          <b style={{ color: mine ? ink : accent }}>{who}</b>
          <p className="whitespace-pre-wrap">{message.text}</p>
        </li>
      );
    if (portal)
      return (
        <li key={n} className="border-2" style={{ borderColor: ink }}>
          <h3 className="flex justify-between gap-4 px-4 py-1.5 font-dial text-[0.7rem]"
            style={{ background: mine ? panel : ink, color: mine ? ink : ground }}>
            <span>{mine ? `Enquiry from ${message.signed || "an unnamed applicant"}` : `Reply, per ${person.name}`}</span>
            <span>Sheet {n + 1}</span>
          </h3>
          <p className={`p-4 whitespace-pre-wrap ${face}`}>{message.text}</p>
        </li>
      );
    return (
      <li key={n} className={`max-w-[60ch] p-6 sm:p-8 ${mine ? "ml-auto" : ""} ${face}`}
        style={{ background: panel, borderTop: `3px solid ${mine ? second : accent}` }}>
        <p className="whitespace-pre-wrap">{message.text}</p>
        {(!mine || message.signed) && <p className="mt-4 text-right italic">{who}</p>}
      </li>
    );
  };

  return (
    <main className="h-full overflow-auto font-engraved" style={{ background: ground, color: ink }}>
      <div className="max-w-3xl px-5 py-7 sm:px-12 sm:py-10">
        <header className={portal ? "border-b-4 pb-4" : "pb-2"} style={{ borderColor: ink }}>
          {portal && <p className="font-dial text-[0.7rem]">{person.site_name}. Case {reality.slice(2)}/{person.id}</p>}
          <h1 className="text-3xl italic" style={{ color: accent }}>{person.name}</h1>
          <p className="mt-1 text-lg">
            {person.occupation},{" "}
            <button className="underline underline-offset-4" onClick={() => go(person.host)}>
              {person.keeper ? person.site_name : `found through ${person.site_name}`}
            </button>
          </p>
        </header>

        <ol className={`mt-7 ${chat ? "space-y-4" : "space-y-6"}`} aria-label="Correspondence" aria-live="polite">
          {messages.map((message, n) => (
            <Fragment key={message.id}>
              {sheet(message, n)}
              {message.aside && (
                <li className="ml-6 max-w-[60ch]" aria-label="Something else was in the envelope">
                  <p className="mb-1 font-dial text-[0.7rem]">Something else came with it. {person.name} did not write this.</p>
                  <Trace sigil={message.aside.sigil} text={message.aside.text} />
                </li>
              )}
            </Fragment>
          ))}
          {!!coming && sheet({ from_visitor: false, text: coming, signed: "" }, messages.length)}
        </ol>
        {!messages.length && coming === null && <p className="text-lg italic">{words.empty}</p>}
        <p role="status" className="mt-5 min-h-7 text-lg italic">
          {coming === "" && `${person.name} ${words.wait}`}
        </p>
        {problem && (
          <p role="alert" className="mt-2 border-l-4 pl-4 text-lg" style={{ borderColor: accent }}>{problem}</p>
        )}
        {waiting && (
          <button className="mt-3 border-2 px-5 py-2.5 text-lg" style={{ borderColor: ink }} onClick={() => send()}>
            Wait for an answer
          </button>
        )}
        <form onSubmit={submit} className="mt-6">
          <label className="block text-lg">
            {words.field}
            <textarea
              value={draft}
              maxLength={1500}
              rows={chat ? 2 : 5}
              onChange={(event) => setDraft(event.target.value)}
              onKeyDown={(event: KeyboardEvent) => {
                if (event.key === "Enter" && (event.ctrlKey || event.metaKey || (chat && !event.shiftKey))) submit(event);
              }}
              className={`mt-1 block w-full resize-y border-2 px-4 py-3 ${face}`}
              style={{ borderColor: ink, background: panel, color: ink }}
            />
          </label>
          <div className="mt-3 flex flex-wrap items-end gap-4">
            <label className="flex min-w-48 flex-1 items-baseline gap-3 text-lg">
              {words.signed}
              <input
                value={signed}
                maxLength={60}
                autoComplete="off"
                onChange={(event) => setSigned(event.target.value)}
                className="min-w-0 flex-1 border-b-2 bg-transparent px-1 py-1 italic"
                style={{ borderColor: ink }}
              />
            </label>
            <button className="px-6 py-2.5 text-lg disabled:opacity-50" disabled={!draft.trim() || coming !== null}
              style={{ background: ink, color: ground }}>
              {words.send}
            </button>
          </div>
        </form>
        <div ref={end} />
      </div>
    </main>
  );
}

import { create } from "zustand";

/** NEXUS serves this application itself, except during development. */
const NEXUS =
  process.env.NEXT_PUBLIC_NEXUS_URL ?? (process.env.NODE_ENV === "development" ? "http://localhost:8000" : "");

export type Identity = {
  /** ground, ink, accent, second, panel */
  palettes: [string, string, string, string, string][];
  /** An SVG path on a 100 x 100 field. */
  sigil: string;
};

export type Reality = {
  id: string;
  name: string;
  tagline: string;
  year: number;
  stability: number;
  entry_address: string;
  pages: number;
  last_visited: string | null;
  /** Realities written by hand have none. */
  identity: Identity | null;
};

/** A reality being looked for. */
export type Signal = {
  id: number;
  universe_id: string;
  state: "seeking" | "found" | "lost" | "released";
  problem: string | null;
  wish: string;
  stage: string;
  stages: string[];
  done: string[];
  /** What has come through so far. */
  readings: string[];
};

export type RealityDetail = Omit<
  Reality,
  "pages" | "last_visited"
> & {
  sites: { host: string; name: string; description: string }[];
};

export type WebPage = {
  address: string;
  title: string;
  site_name: string;
  css: string;
  html: string;
  created_at: string;
  edition: number;
  discovered?: boolean;
  /** World days since this edition was written, and what has happened since that concerns it. */
  age?: number;
  since?: string[];
};

export type HistoryEntry = {
  address: string;
  title: string;
  site_name: string;
  visited_at: string;
};

export type EditionEntry = {
  edition: number;
  title: string;
  created_at: string;
};

/** One search result. `opened` is false for a page nobody has been to. */
export type Finding = {
  address: string;
  title: string;
  site_name: string;
  opened: boolean;
  excerpt: { text: string; hit: boolean }[];
};

export type SearchAnswer = {
  query: string;
  /** What the people of this reality call things like it. */
  also: string[];
  results: Finding[];
  seconds: number;
  /** An old archive is still being indexed, so asking again will find more. */
  indexing: boolean;
  /** Whether to look further out: by itself, if asked to, not again, or not at all. */
  reach: "now" | "offer" | "done" | "never";
  strays: Stray[];
};

export type SearchEntry = {
  query: string;
  results: number;
  searched_at: string;
};

/** Somebody a page leads to. */
export type Acquaintance = {
  /** Null for whoever answers for the site, until they have been written to. */
  name: string | null;
  role: string;
  medium: Medium;
  id: number | null;
  /** Why no answer can be had from them. */
  silent: string | null;
};

/** How a site is written to: a letter, a private message, or a form. */
export type Medium = "letter" | "message" | "portal";

export type Inhabitant = {
  id: number;
  name: string;
  occupation: string;
  medium: Medium;
  keeper: boolean;
  site_name: string;
  host: string;
  colours: [string, string, string, string, string] | null;
};

export type Message = {
  id: number;
  from_visitor: boolean;
  text: string;
  signed: string;
  created_at: string;
  /** Something that came with it and was not written by them. */
  aside: Stray | null;
};

export type Domain = "economy" | "politics" | "culture" | "technology" | "environment";

/** Something that happened. */
export type Development = {
  seq: number;
  domain: Domain;
  /** 1 is a small matter, 3 is what everybody talks about. */
  weight: number;
  headline: string;
  statement: string;
  year: number;
  day: number;
  /** The headline of what led to it. */
  because?: string | null;
  led_to?: { seq: number; headline: string }[];
};

export type WorldTime = {
  year: number;
  day: number;
  running: boolean;
  /** World days in one real day. */
  pace: number;
  /** World days since the reality was found. */
  passed: number;
  /** What was missed since the last visit. */
  away: { days: number; events: Development[] } | null;
};

export type Chronicle = {
  events: Development[];
  more: boolean;
  /** Whether something nobody foresaw may be listened for: by itself, if asked to, or not now. */
  further: "now" | "offer" | "never";
};

/** Something that is not from where it was found. */
export type Stray = { mystery: number; n: number; text: string; kept: boolean; sigil: string };

export type Atlas = {
  /** Realities that can be reached from others. The rest are sealed. */
  open: string[];
  connections: { a: string; b: string; kind: "touch" | "double" | "artifact" | "parallel" | "origin"; said: string }[];
  /** Realities something can be heard from that is not of them. */
  signals: string[];
};

export type Thread = {
  number: number;
  title: string;
  account: string;
  whisper: string;
  told: boolean;
  artifact: string;
  sigil: string;
  found: { n: number; stage: number; universe_id: string; channel: "page" | "letter" | "search" | "signal"; host: string | null; found_on: number | null; text: string }[];
  stages: { n: number; kind: string; question: string; options: string[]; lists: string[][]; answer: string | null; begun: boolean; leads: string[] }[];
  opened: string | null;
};

export type Journal = { threads: Thread[]; notes: string };

export class NexusError extends Error {
  constructor(
    readonly code: string,
    message: string,
  ) {
    super(message);
  }
}

/** Whether NEXUS can be heard. `since` counts how often it has come back, so that what failed meanwhile can be tried again. */
export const useLine = create<{ lost: boolean; since: number }>()(() => ({ lost: false, since: 0 }));

let listening = false;
/** Once the line is dead, listens until there is something on it again. */
function lineLost() {
  if (listening) return;
  listening = true;
  useLine.setState({ lost: true });
  const ask = () =>
    fetch(`${NEXUS}/health`, { cache: "no-store", signal: AbortSignal.timeout(6000) }).then(
      (answer) => {
        if (!answer.ok) throw new Error();
        listening = false;
        useLine.setState((line) => ({ lost: false, since: line.since + 1 }));
      },
    ).catch(() => void setTimeout(ask, 1500));
  setTimeout(ask, 800);
}

async function call<T>(path: string, body?: unknown): Promise<T> {
  let response: Response;
  try {
    response = await fetch(NEXUS + path, {
      cache: "no-store",
      ...(body !== undefined && {
        method: "POST",
        ...(body instanceof Blob
          ? { body, headers: { "content-type": "application/octet-stream" } }
          : { headers: { "content-type": "application/json" }, body: JSON.stringify(body) }),
      }),
    });
  } catch {
    lineLost();
    throw new NexusError("unreachable", "NEXUS is not answering.");
  }
  if (response.status === 503 && (await response.clone().json().catch(() => ({}))).code === "archive_closed") lineLost();
  if (!response.ok) {
    const problem = await response.json().catch(() => ({}));
    throw new NexusError(
      problem.code ?? String(response.status),
      problem.message ?? "NEXUS returned an error.",
    );
  }
  return response.json();
}

export const listRealities = () => call<Reality[]>("/universes");

export const seek = (search: { wish?: string; universe_id?: string }) =>
  call<Signal>("/signals", search);

export const listSignals = () => call<Signal[]>("/signals");

export const hear = (id: number) => call<Signal>(`/signals/${id}`);

export const release = (id: number) =>
  call<Signal>(`/signals/${id}/release`, {});

/** Goes on with a signal that was lost, from what had come through. */
export const hearAgain = (id: number) => call<Signal>(`/signals/${id}/again`, {});

export const getReality = (id: string) =>
  call<RealityDetail>(`/universes/${id}`);

export const getHistory = (id: string) =>
  call<HistoryEntry[]>(`/universes/${id}/history`);

export type Bookmark = { address: string; title: string; created_at: string };

export const getBookmarks = (id: string) => call<Bookmark[]>(`/universes/${id}/bookmarks`);

export const setBookmark = (id: string, address: string, kept: boolean) => call<Bookmark[]>(`/universes/${id}/bookmarks`, { address, kept });

export type Suggestion = { kind: "bookmark" | "page" | "site" | "search"; what: string; title: string };

export const suggest = (id: string, typed: string) => call<Suggestion[]>(`/universes/${id}/suggestions?typed=${encodeURIComponent(typed.slice(0, 200))}`);

/** Nobody wants it any more. `address` may also be `?` and the words of a search. */
export const abandon = (id: string, address: string) => call<{ abandoned: boolean }>(`/universes/${id}/abandon`, { address });

export type Progress = {
  stage: "waiting" | "weaver" | "genesis" | "canon" | "oracle" | "echo" | "chronos";
  characters: number;
};

/** How far along the pages being written are, by `${reality} ${address}`. */
export const useProgress = create<Record<string, Progress | undefined>>()(
  () => ({}),
);

/** NEXUS answers within seconds, so a page that takes longer is asked for repeatedly. */
async function untilWritten<T extends object = WebPage>(
  id: string,
  address: string,
  path: string,
  body: unknown,
) {
  let dropped = 0;
  for (;;) {
    try {
      const answer = await call<T | { writing: Progress }>(
        path,
        body,
      );
      if (!("writing" in answer)) return answer;
      dropped = 0;
      useProgress.setState({ [`${id} ${address}`]: answer.writing });
    } catch (error) {
      const lost = error instanceof NexusError && error.code === "unreachable";
      if (!lost || ++dropped > 3) throw error;
      await new Promise((resolve) => setTimeout(resolve, 1000));
    }
  }
}

const underway = new Map<string, Promise<WebPage>>();

/** Joins an identical visit already in flight, so it is only recorded once. */
export function visit(id: string, address: string, source?: string) {
  const key = `${id} ${address}`;
  let request = underway.get(key);
  if (!request) {
    request = untilWritten(id, address, `/universes/${id}/visit`, {
      address,
      source,
    }).finally(() => {
      underway.delete(key);
      useProgress.setState({ [key]: undefined });
    });
    underway.set(key, request);
  }
  return request;
}

export const search = (id: string, query: string) =>
  call<SearchAnswer>(`/universes/${id}/search`, { query });

/** Has the model find pages nobody has come across. Takes seconds, not milliseconds. */
export const searchFurther = (id: string, query: string) =>
  untilWritten<SearchAnswer>(id, `?${query}`, `/universes/${id}/search/further`, {
    query,
  }).finally(() =>
    useProgress.setState({ [`${id} ?${query}`]: undefined }),
  );

export const getSearches = (id: string) =>
  call<SearchEntry[]>(`/universes/${id}/searches`);

/** Tells NEXUS a page will probably be wanted, so it can start early. */
export function expectVisit(id: string, address: string, source?: string) {
  call(`/universes/${id}/expect`, { address, source }).catch(() => {});
}

export const getTime = (id: string) => call<WorldTime>(`/universes/${id}/time`);

/** The visitor is here, and has been told what they missed. */
export const arriveNow = (id: string) => call<WorldTime>(`/universes/${id}/time/arrive`, {});

export const windClock = (id: string, change: { running?: boolean; pace?: number; skip?: number }) =>
  call<WorldTime>(`/universes/${id}/time`, change);

export const getChronicle = (id: string, domain?: Domain, before?: number) =>
  call<Chronicle>(
    `/universes/${id}/chronicle?${new URLSearchParams({ ...(domain && { domain }), ...(before && { before: String(before) }) })}`,
  );

export const imagineFurther = (id: string) =>
  untilWritten<{ found: boolean }>(id, "~", `/universes/${id}/chronicle/further`, {}).finally(() =>
    useProgress.setState({ [`${id} ~`]: undefined }),
  );

export const getAtlas = () => call<Atlas>("/multiverse");

export const getRoute = (a: string, b: string) => call<{ way: string[] | null }>(`/multiverse/route?a=${a}&b=${b}`);

export const unseal = (id: string) => call<Atlas>(`/universes/${id}/unseal`, {});

export const listen = (id: string) => call<{ heard: Stray | null }>(`/universes/${id}/listen`, {});

export const getJournal = () => call<Journal>("/journal");

export const keep = ({ mystery, n }: Pick<Stray, "mystery" | "n">) => call<{ kept: boolean }>("/journal/keep", { mystery, n });

export const conclude = (mystery: number, answer: string) =>
  call<{ ink: "holds" | "fades" | "early" }>("/journal/conclude", { mystery, answer });

export const keepNotes = (text: string) => call<{ notes: string }>("/journal/notes", { text });

export const tell = (mystery: number) =>
  untilWritten<{ told: boolean }>("", `mystery ${mystery}`, `/journal/${mystery}/tell`, {}).finally(() =>
    useProgress.setState({ [` mystery ${mystery}`]: undefined }),
  );

export const getPeople = (id: string, address: string) =>
  call<{ site_name: string; people: Acquaintance[] }>(
    `/universes/${id}/people?address=${encodeURIComponent(address)}`,
  );

export const listInhabitants = (id: string) =>
  call<(Inhabitant & { last_at: string | null; unanswered: boolean })[]>(
    `/universes/${id}/inhabitants`,
  );

/** The first time, this is when somebody becomes who they are, which takes a few seconds. */
export const meet = (id: string, address: string, name: string | null) =>
  untilWritten<Inhabitant>(id, `@${address}`, `/universes/${id}/inhabitants`, {
    address,
    name,
  });

export const getCorrespondence = (id: string, person: number) =>
  call<Inhabitant & { messages: Message[] }>(
    `/universes/${id}/inhabitants/${person}`,
  );

type Line = {
  kept?: Message;
  waiting?: true;
  piece?: string;
  done?: Message;
  problem?: { code: string; message: string };
};

/**
 * Sends a message and hears the answer as it is written. Without text, asks again for an
 * answer that did not come. NEXUS keeps the answer even if nobody is listening any more.
 */
export async function write(
  id: string,
  person: number,
  body: { text?: string; signed?: string },
  hear: (line: Line) => void,
) {
  let response: Response;
  try {
    response = await fetch(`${NEXUS}/universes/${id}/inhabitants/${person}/messages`, {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify(body),
    });
  } catch {
    throw new NexusError("unreachable", "NEXUS is not answering.");
  }
  if (!response.ok || !response.body)
    throw new NexusError(String(response.status), "That could not be sent.");
  const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
  let rest = "";
  let ended = false;
  try {
    for (;;) {
      const { value, done } = await reader.read();
      if (done) break;
      rest += value;
      const lines = rest.split("\n");
      rest = lines.pop()!;
      for (const each of lines) {
        const line: Line = JSON.parse(each);
        if (line.problem) throw new NexusError(line.problem.code, line.problem.message);
        ended ||= !!line.done;
        hear(line);
      }
    }
  } catch (error) {
    if (error instanceof NexusError) throw error;
  }
  if (!ended) throw new NexusError("unreachable", "The line went dead before the answer was finished.");
}

export const getEditions = (id: string, address: string) =>
  call<EditionEntry[]>(
    `/universes/${id}/editions?address=${encodeURIComponent(address)}`,
  );

/** Has a new edition written. `edition` is the one being replaced. */
export const writeEdition = (id: string, address: string, edition: number) =>
  untilWritten(id, address, `/universes/${id}/editions`, {
    address,
    edition,
  }).finally(() =>
    useProgress.setState({ [`${id} ${address}`]: undefined }),
  );

export const showEdition = (id: string, address: string, edition: number) =>
  call<WebPage>(`/universes/${id}/editions/show`, { address, edition });

// The back of the instrument

export type Settings = {
  model: string;
  inference: "auto" | "gpu" | "cpu";
  context: 2048 | 4096 | 8192;
  idle_minutes: number;
  write_ahead: number;
  memory_tight_mb: number;
  world_days: number;
  welcomed: boolean;
};

export type System = {
  version: string;
  /** Whether a launcher looks after NEXUS, which can then be started again from here. */
  supervised: boolean;
  computer: {
    system: string;
    cores: number;
    memory_mb: number;
    free_mb: number;
    reservable_mb: number;
    disk_free_bytes: number;
    gpu: { name: string; used_mb: number; total_mb: number; busy_percent: number | null; driver: string } | null;
  };
  advice: { said: string; settings: Partial<Settings>; enough: boolean };
  nexus: { memory_mb: number | null; up_seconds: number };
  archive: { bytes: number; version: string; universes: number; pages: number; drafts: number; messages: number };
  model: {
    provider: string;
    state: string;
    models?: Record<string, string>;
    version?: string | null;
    installed?: { name: string; bytes: number }[];
    loaded?: { name: string; bytes: number; vram_bytes: number } | null;
    asks_for?: string;
  };
  memory: { level: "calm" | "tight" | "critical"; free_mb: number; reservable_mb: number; model_loaded: boolean; writing_ahead: boolean };
  fetching: { model: string; state: "running" | "done" | "stopped" | "failed"; status: string; done_bytes: number; total_bytes: number; problem: string | null } | null;
  settings: Settings;
  changed: string[];
  busy: boolean;
};

export const getSystem = () => call<System>("/system");
/** `null` goes back to what the instrument would do by itself. */
export const changeSettings = (change: { [K in keyof Settings]?: Settings[K] | null }) => call<Settings>("/system/settings", change);
export const getLog = () => call<{ lines: { at: number; level: string; text: string }[]; folder: string | null }>("/system/log");
export const fetchModel = (model: string) => call<System["fetching"]>("/system/model/fetch", { model });
export const stopFetching = () => call("/system/model/fetch/stop", {});
export const order = (what: "unload" | "recover" | "restart" | "restart-everything" | "stop") => call<{ done: boolean }>(`/system/do/${what}`, {});

export type Holdings = {
  bytes: number;
  drafts: number;
  folder: string;
  backups: { name: string; bytes: number; made_at: string; automatic: boolean }[];
  /** Archives that a restoration has taken the place of. */
  set_aside: { name: string; bytes: number }[];
};

export const getHoldings = () => call<Holdings>("/archive");
export const backUp = () => call<{ name: string; bytes: number; rows: number }>("/archive/backup", {});
export const checkBackup = (name: string) => call<{ made_at: string; made_by: string; universes: number; pages: number }>("/archive/check", { name });
export const restoreBackup = (name: string) => call<{ set_aside: string; universes: number }>("/archive/restore", { name, confirm: name });
export const removeBackup = (name: string) => call("/archive/backups/remove", { name, confirm: name });
export const removeAside = (name: string) => call("/archive/set-aside/remove", { name, confirm: name });
export const clearDrafts = () => call<{ removed: number }>("/archive/drafts/clear", {});
export const exportAt = (id: string) => `${NEXUS}/universes/${id}/export`;
export const bringIn = (file: File) => call<{ id: string; name: string }>("/archive/import", file);

import { create } from "zustand";

const NEXUS = process.env.NEXT_PUBLIC_NEXUS_URL ?? "http://localhost:8000";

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
};

export type SearchEntry = {
  query: string;
  results: number;
  searched_at: string;
};

export class NexusError extends Error {
  constructor(
    readonly code: string,
    message: string,
  ) {
    super(message);
  }
}

async function call<T>(path: string, body?: unknown): Promise<T> {
  let response: Response;
  try {
    response = await fetch(NEXUS + path, {
      cache: "no-store",
      ...(body !== undefined && {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify(body),
      }),
    });
  } catch {
    throw new NexusError("unreachable", "NEXUS is not answering.");
  }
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

export const getReality = (id: string) =>
  call<RealityDetail>(`/universes/${id}`);

export const getHistory = (id: string) =>
  call<HistoryEntry[]>(`/universes/${id}/history`);

export type Progress = {
  stage: "waiting" | "weaver" | "genesis" | "canon" | "oracle";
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

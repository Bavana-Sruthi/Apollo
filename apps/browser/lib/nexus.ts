const NEXUS = process.env.NEXT_PUBLIC_NEXUS_URL ?? "http://localhost:8000";

export type Reality = {
  id: string;
  name: string;
  tagline: string;
  year: number;
  stability: number;
  entry_address: string;
  pages: number;
  last_visited: string | null;
};

export type RealityDetail = Omit<Reality, "pages" | "last_visited"> & {
  sites: { host: string; name: string; description: string }[];
};

export type WebPage = {
  address: string;
  title: string;
  site_name: string;
  css: string;
  html: string;
  created_at: string;
  discovered: boolean;
};

export type HistoryEntry = {
  address: string;
  title: string;
  site_name: string;
  visited_at: string;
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

export const getReality = (id: string) =>
  call<RealityDetail>(`/universes/${id}`);

export const getHistory = (id: string) =>
  call<HistoryEntry[]>(`/universes/${id}/history`);

const underway = new Map<string, Promise<WebPage>>();

/** Joins an identical visit already in flight, so it is only recorded once. */
export function visit(id: string, address: string, source?: string) {
  const key = `${id} ${address}`;
  let request = underway.get(key);
  if (!request) {
    request = call<WebPage>(`/universes/${id}/visit`, {
      address,
      source,
    }).finally(() => underway.delete(key));
    underway.set(key, request);
  }
  return request;
}

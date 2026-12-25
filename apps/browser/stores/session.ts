import { create } from "zustand";
import { persist } from "zustand/middleware";

/** An address, or `?` and the words that were searched for, `@` and the number of somebody written to, `~` for the chronicle, or `#` for the journal. */
export type Entry = { address: string; title?: string; source?: string };
export type Tab = { id: string; entries: Entry[]; index: number };
export type Session = { tabs: Tab[]; active: string };

type State = {
  /** The reality being browsed, or null at the portal. */
  reality: string | null;
  /** Each reality keeps its own tabs. */
  sessions: Record<string, Session>;
  enter: (reality: string, entryAddress: string) => void;
  leave: () => void;
  go: (address: string, source?: string) => void;
  step: (by: -1 | 1) => void;
  openTab: (address: string, source?: string, focus?: boolean) => void;
  closeTab: (id: string) => void;
  selectTab: (id: string) => void;
  arrived: (reality: string, asked: string, address: string, title: string) => void;
};

const newTab = (address: string, source?: string): Tab => ({
  id: crypto.randomUUID(),
  entries: [{ address, source }],
  index: 0,
});

export const useSession = create<State>()(
  persist(
    (set) => {
      const edit = (change: (session: Session) => Session) =>
        set((state) =>
          state.reality
            ? {
                sessions: {
                  ...state.sessions,
                  [state.reality]: change(state.sessions[state.reality]),
                },
              }
            : {},
        );
      const editActive = (change: (tab: Tab) => Tab) =>
        edit((session) => ({
          ...session,
          tabs: session.tabs.map((tab) =>
            tab.id === session.active ? change(tab) : tab,
          ),
        }));

      return {
        reality: null,
        sessions: {},
        enter: (reality, entryAddress) =>
          set((state) => {
            if (state.sessions[reality]) return { reality };
            const tab = newTab(entryAddress);
            return {
              reality,
              sessions: {
                ...state.sessions,
                [reality]: { tabs: [tab], active: tab.id },
              },
            };
          }),
        leave: () => set({ reality: null }),
        go: (address, source) =>
          editActive((tab) =>
            tab.entries[tab.index].address === address
              ? tab
              : {
                  ...tab,
                  entries: [
                    ...tab.entries.slice(0, tab.index + 1),
                    { address, source },
                  ],
                  index: tab.index + 1,
                },
          ),
        step: (by) =>
          editActive((tab) => ({
            ...tab,
            index: Math.min(
              Math.max(tab.index + by, 0),
              tab.entries.length - 1,
            ),
          })),
        openTab: (address, source, focus = true) =>
          edit((session) => {
            const tab = newTab(address, source);
            return {
              tabs: [...session.tabs, tab],
              active: focus ? tab.id : session.active,
            };
          }),
        closeTab: (id) =>
          edit((session) => {
            if (session.tabs.length === 1) return session;
            const at = session.tabs.findIndex((tab) => tab.id === id);
            const tabs = session.tabs.filter((tab) => tab.id !== id);
            return {
              tabs,
              active:
                session.active === id
                  ? tabs[Math.min(at, tabs.length - 1)].id
                  : session.active,
            };
          }),
        selectTab: (id) => edit((session) => ({ ...session, active: id })),
        // The server settles the final spelling of an address.
        arrived: (reality, asked, address, title) =>
          set((state) => ({
            sessions: {
              ...state.sessions,
              [reality]: {
                ...state.sessions[reality],
                tabs: state.sessions[reality].tabs.map((tab) => ({
                  ...tab,
                  entries: tab.entries.map((entry) =>
                    entry.address === asked
                      ? { ...entry, address, title }
                      : entry,
                  ),
                })),
              },
            },
          })),
      };
    },
    { name: "elsewhere" },
  ),
);

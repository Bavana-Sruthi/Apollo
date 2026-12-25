import { Dialog } from "./ui";

export const KEYS: [string, string][] = [
  ["Ctrl L  or  /", "Go to the address field"],
  ["Ctrl K", "Search this reality"],
  ["Alt ←  Alt →", "Back and forward"],
  ["Alt T  Alt W", "A new tab, and close this one"],
  ["Alt 1 to 9", "Go to a tab"],
  ["Ctrl D", "Bookmark this page"],
  ["Alt B  Alt H  Alt J", "Bookmarks, history, journal"],
  ["Alt F", "Only the page, on the whole screen"],
  ["Ctrl click", "Open a link in a new tab"],
  ["Escape", "Put away whatever is in front"],
  ["?", "This"],
];

export default function Help({ onClose }: { onClose: () => void }) {
  return (
    <Dialog title="Keys and hints" onClose={onClose}>
      <dl>
        {KEYS.map(([keys, what]) => (
          <div key={keys} className="flex flex-wrap items-baseline gap-x-4 border-t border-rule py-2">
            <dt className="w-52 font-dial text-dial text-gold">{keys}</dt>
            <dd className="flex-1 text-body">{what}</dd>
          </div>
        ))}
      </dl>
      <p className="mt-5 text-note text-faded">
        Search takes words in “quotes”, words to leave out with a minus, and site:address. Letters are sent with Ctrl Enter. A page that has been found stays as it is; Editions has it written again.
      </p>
    </Dialog>
  );
}

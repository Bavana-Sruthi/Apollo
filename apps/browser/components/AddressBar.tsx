import { type FormEvent, type KeyboardEvent, type RefObject, useEffect, useRef, useState } from "react";
import { suggest, type Suggestion } from "@/lib/nexus";
import { Icon, type IconName } from "./ui";

const ICONS: Record<Suggestion["kind"], IconName> = { bookmark: "bookmark", page: "history", site: "forward", search: "search" };

/** Takes an address, or words to look for, and suggests both. Mount it with a key per place. */
export default function AddressBar({ reality, value, field, onGo, children }: {
  reality: string;
  value: string;
  field: RefObject<HTMLInputElement | null>;
  onGo: (typed: string) => void;
  /** What stands before the field. */
  children: React.ReactNode;
}) {
  const [found, setFound] = useState<Suggestion[]>([]);
  const [at, setAt] = useState(-1);
  const [open, setOpen] = useState(false);
  const asked = useRef(0);
  useEffect(() => () => clearTimeout(asked.current), []);

  function ask(typed: string) {
    clearTimeout(asked.current);
    setAt(-1);
    asked.current = window.setTimeout(() => suggest(reality, typed).then(setFound, () => setFound([])), 90);
  }
  function choose(one: Suggestion) {
    setOpen(false);
    onGo(one.kind === "search" ? `?${one.what}` : one.what);
  }
  function submit(event: FormEvent) {
    event.preventDefault();
    clearTimeout(asked.current);
    setOpen(false);
    if (at >= 0 && found[at]) return choose(found[at]);
    onGo(field.current!.value);
  }
  function key(event: KeyboardEvent) {
    if (event.key === "ArrowDown" || event.key === "ArrowUp") {
      event.preventDefault();
      if (!open) {
        ask(field.current!.value === value ? "" : field.current!.value);
        return setOpen(true);
      }
      const step = event.key === "ArrowDown" ? 1 : -1;
      // -1 is what was typed, which is one of the places to stop at.
      setAt((now) => ((now + 1 + step + found.length + 1) % (found.length + 1)) - 1);
    } else if (event.key === "Escape" && open) {
      event.stopPropagation();
      setOpen(false);
    }
  }
  const shown = open && found.length > 0;
  return (
    <form onSubmit={submit} className="relative order-last flex h-10 min-w-0 basis-full items-center border border-rule bg-deep focus-within:border-gold sm:order-none sm:flex-1 sm:basis-0">
      {children}
      <input
        ref={field}
        name="address"
        role="combobox"
        aria-label="Address"
        aria-expanded={shown}
        aria-controls="suggestions"
        aria-autocomplete="list"
        aria-activedescendant={shown && at >= 0 ? `suggestion-${at}` : undefined}
        defaultValue={value}
        placeholder="An address, or words to search for"
        spellCheck={false}
        autoCapitalize="none"
        autoComplete="off"
        maxLength={300}
        onFocus={(event) => event.currentTarget.select()}
        onChange={(event) => {
          setOpen(true);
          ask(event.target.value);
        }}
        onKeyDown={key}
        onBlur={() => setOpen(false)}
        className="h-full min-w-0 flex-1 bg-transparent px-3 text-sm outline-none placeholder:text-faded/80"
      />
      <ul id="suggestions" role="listbox" aria-label="Suggestions" hidden={!shown}
        className="absolute inset-x-0 top-full z-30 mt-1 max-h-[60vh] overflow-auto border border-rule bg-panel py-1">
        {found.map((one, n) => (
          <li key={`${one.kind} ${one.what}`} id={`suggestion-${n}`} role="option" aria-selected={n === at}
            // Before the field loses the focus, which would put this away.
            onPointerDown={(event) => {
              event.preventDefault();
              choose(one);
            }}
            className={`flex cursor-pointer items-center gap-3 px-3 py-2 ${n === at ? "bg-raised text-gold" : "hover:bg-raised"}`}>
            <span className="text-faded"><Icon name={ICONS[one.kind]} size={15} /></span>
            <span className="min-w-0 flex-1 truncate">
              {one.title && <span className="mr-3 font-engraved text-note">{one.title}</span>}
              <span className={one.title ? "text-faded" : "font-engraved text-note"}>{one.what}</span>
            </span>
          </li>
        ))}
      </ul>
    </form>
  );
}

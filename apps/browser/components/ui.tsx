"use client";

import { type ButtonHTMLAttributes, type ReactNode, useEffect, useId, useRef, useState } from "react";

/** The parts the instrument is made of. What each is for is in docs/design-system.md. */

const PATHS = {
  back: "M16 10H4m5-5-5 5 5 5",
  forward: "M4 10h12m-5-5 5 5-5 5",
  search: "M13 13l4 4M8.5 14a5.5 5.5 0 1 1 0-11 5.5 5.5 0 0 1 0 11Z",
  chronicle: "M10 3a7 7 0 1 1 0 14 7 7 0 0 1 0-14Zm0 3v4l3 2",
  letters: "M3 5h14v10H3zM3 6l7 5 7-5",
  journal: "M5 3h10v14H5zM8 3v14M10.5 7H13m-2.5 3H13",
  bookmark: "M6 3h8v14l-4-3.5L6 17Z",
  history: "M4 6v4h4M4.5 10A6 6 0 1 1 6 14.5M10 7v3.5l2.5 1.5",
  editions: "M6 6h10v11H6zM4 14V4h9",
  settings: "M3 6h8m4 0h2M3 14h2m4 0h8M13 8.2a2.2 2.2 0 1 0 0-4.4 2.2 2.2 0 0 0 0 4.4ZM7 16.2a2.2 2.2 0 1 0 0-4.4 2.2 2.2 0 0 0 0 4.4Z",
  leave: "M8 4H4v12h4M8 10h9m-3.5-3.5L17 10l-3.5 3.5",
  full: "M4 8V4h4m4 0h4v4m0 4v4h-4m-4 0H4v-4",
  less: "M8 4v4H4m12 0h-4V4m0 12v-4h4M4 12h4v4",
  close: "M5 5l10 10M15 5 5 15",
  add: "M10 4v12M4 10h12",
  help: "M7.5 7.5a2.5 2.5 0 1 1 3.7 2.2c-.8.4-1.2 1-1.2 1.8M10 14.5v.5",
  atlas: "M5 6.5a1.5 1.5 0 1 1 0-3 1.5 1.5 0 0 1 0 3Zm10 3a1.5 1.5 0 1 1 0-3 1.5 1.5 0 0 1 0 3Zm-7 7a1.5 1.5 0 1 1 0-3 1.5 1.5 0 0 1 0 3ZM6.3 5.6l7.3 2M14 9.3l-5 4.5M5.5 6.4 7.5 13.6",
} as const;
export type IconName = keyof typeof PATHS;

export const Icon = ({ name, size = 20, filled = false }: { name: IconName; size?: number; filled?: boolean }) => (
  <svg viewBox="0 0 20 20" width={size} height={size} aria-hidden className="shrink-0" fill={filled ? "currentColor" : "none"} stroke="currentColor"
    strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round">
    <path d={PATHS[name]} />
  </svg>
);

const KINDS = {
  /** The one thing to do here. */
  main: "bg-gold px-6 py-3 text-body text-deep hover:bg-ivory",
  plain: "border border-edge px-5 py-2.5 text-body hover:border-gold hover:text-gold",
  quiet: "py-1 text-body underline decoration-rule decoration-1 underline-offset-[5px] hover:text-gold hover:decoration-gold",
};

export function Button({ kind = "plain", className = "", ...rest }: ButtonHTMLAttributes<HTMLButtonElement> & { kind?: keyof typeof KINDS }) {
  return <button type="button" className={`font-engraved transition-colors disabled:pointer-events-none disabled:opacity-45 ${KINDS[kind]} ${className}`} {...rest} />;
}

/** A control that is only a picture, with its name and its keys for whoever points at it. */
export function IconButton({
  icon,
  label,
  keys,
  pressed,
  filled,
  className = "",
  ...rest
}: ButtonHTMLAttributes<HTMLButtonElement> & { icon: IconName; label: string; keys?: string; pressed?: boolean; filled?: boolean }) {
  return (
    <button type="button" aria-label={label} title={keys ? `${label} (${keys})` : label}
      className={`grid size-10 shrink-0 place-items-center transition-colors hover:bg-raised hover:text-gold disabled:pointer-events-none disabled:opacity-35 ${pressed ? "bg-raised text-gold" : "text-faded"} ${className}`}
      {...rest}>
      <Icon name={icon} filled={filled} />
    </button>
  );
}

/** Something that slides in beside a page and can be put away again. */
export function Drawer({ label, title, side = "right", onClose, children }: {
  label: string;
  title: string;
  side?: "left" | "right";
  onClose: () => void;
  children: ReactNode;
}) {
  const here = useRef<HTMLElement>(null);
  useEffect(() => {
    const before = document.activeElement as HTMLElement | null;
    const close = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        event.stopPropagation();
        onClose();
        before?.focus();
      }
    };
    const panel = here.current!;
    panel.addEventListener("keydown", close);
    panel.focus({ preventScroll: true });
    return () => panel.removeEventListener("keydown", close);
  }, [onClose]);
  return (
    <aside ref={here} tabIndex={-1} aria-label={label}
      className={`settle absolute inset-y-0 z-20 flex w-full max-w-sm flex-col overflow-auto border-rule bg-panel p-5 outline-none ${side === "left" ? "left-0 border-r" : "right-0 border-l"}`}>
      <h2 className="mb-3 pr-10 text-title italic">{title}</h2>
      {children}
      {/* Last, so that whoever goes through this by key comes to what is in it first. Escape works from anywhere. */}
      <IconButton icon="close" label={`Close ${label.toLowerCase()}`} className="absolute! top-4 right-3" onClick={onClose} />
    </aside>
  );
}

/** In front of everything. The browser keeps the focus in it and closes it with Escape. */
export function Dialog({ title, onClose, wide, children }: { title: string; onClose: () => void; wide?: boolean; children: ReactNode }) {
  const here = useRef<HTMLDialogElement>(null);
  const name = useId();
  useEffect(() => {
    const dialog = here.current!;
    if (!dialog.open) dialog.showModal();
    return () => dialog.close();
  }, []);
  return (
    <dialog ref={here} aria-labelledby={name} onClose={onClose} onCancel={onClose}
      className={`settle m-auto max-h-[92dvh] font-engraved w-[calc(100%-1.5rem)] overflow-hidden border border-rule bg-panel p-0 text-ivory ${wide ? "max-w-5xl" : "max-w-xl"}`}>
      <div className="flex max-h-[92dvh] flex-col">
        <header className="flex items-start justify-between gap-6 border-b border-rule px-6 py-4 sm:px-8">
          <h2 id={name} className="text-title italic">{title}</h2>
          <IconButton icon="close" label="Close" className="-mr-3" onClick={onClose} />
        </header>
        <div className="min-h-0 flex-1 overflow-auto px-6 py-6 sm:px-8">{children}</div>
      </div>
    </dialog>
  );
}

/** One of a few. */
export function Choice<T extends string | number>({ label, value, options, onChange, note, disabled }: {
  label: string;
  value: T;
  options: readonly (readonly [T, string])[];
  onChange: (value: T) => void;
  note?: ReactNode;
  disabled?: boolean;
}) {
  const name = useId();
  // What was chosen shows at once, and goes back if it did not take.
  const [picked, setPicked] = useState<{ was: T; now: T } | null>(null);
  const shown = picked && picked.was === value ? picked.now : value;
  useEffect(() => {
    if (!picked) return;
    const timer = setTimeout(() => setPicked(null), 5000);
    return () => clearTimeout(timer);
  }, [picked]);
  return (
    <fieldset className="border-t border-rule py-4" disabled={disabled}>
      <legend className="float-left w-full pt-0.5 text-body sm:w-56">{label}</legend>
      <div className="flex flex-wrap gap-x-2 gap-y-2">
        {options.map(([each, text]) => (
          <label key={each} className={`relative border px-3 py-1.5 text-note transition-colors has-focus-visible:outline-2 has-focus-visible:outline-gold ${each === shown ? "border-gold text-gold" : "border-rule text-faded hover:border-edge hover:text-ivory"}`}>
            <input type="radio" name={name} checked={each === shown} onChange={() => {
              setPicked({ was: value, now: each });
              onChange(each);
            }} className="absolute inset-0 opacity-0" />
            {text}
          </label>
        ))}
      </div>
      {note && <p className="mt-2 max-w-[62ch] text-note text-faded sm:ml-56">{note}</p>}
    </fieldset>
  );
}

export function Switch({ label, on, onChange, note }: { label: string; on: boolean; onChange: (on: boolean) => void; note?: ReactNode }) {
  const id = useId();
  return (
    <div className="flex flex-wrap items-center border-t border-rule py-4">
      <label htmlFor={id} className="w-full text-body sm:w-56">{label}</label>
      <button id={id} type="button" role="switch" aria-checked={on} onClick={() => onChange(!on)}
        className={`relative h-7 w-13 border transition-colors ${on ? "border-gold bg-gold/25" : "border-edge"}`}>
        <span className={`absolute top-1 left-1 size-4.5 transition-transform ${on ? "translate-x-6 bg-gold" : "bg-faded"}`} />
      </button>
      {note && <p className="mt-2 w-full max-w-[62ch] text-note text-faded sm:ml-56">{note}</p>}
    </div>
  );
}

/** How much of something is used, as on a gauge. `say` is what it reads. */
export function Meter({ label, share, say, warn = 0.92 }: { label: string; share: number | null; say: string; warn?: number }) {
  const full = Math.min(1, Math.max(0, share ?? 0));
  return (
    <div className="border-t border-rule py-3">
      <p className="flex justify-between gap-4 text-note"><span>{label}</span><span className="font-dial text-dial text-faded">{say}</span></p>
      {share !== null && (
        <div className="mt-2 h-1.5 bg-deep" role="meter" aria-label={label} aria-valuemin={0} aria-valuemax={100} aria-valuenow={Math.round(full * 100)} aria-valuetext={say}>
          <div className={`h-full ${full > warn ? "bg-rust" : "bg-sky"}`} style={{ width: `${full * 100}%` }} />
        </div>
      )}
    </div>
  );
}

export const Problem = ({ children }: { children: ReactNode }) => (
  <p role="alert" className="border-l-2 border-rust py-0.5 pl-4 text-body text-rust">{children}</p>
);

/** Bytes as somebody would say them. */
export const size = (bytes: number) =>
  bytes >= 1e9 ? `${(bytes / 1e9).toFixed(1)} GB` : bytes >= 1e6 ? `${Math.round(bytes / 1e6)} MB` : `${Math.max(1, Math.round(bytes / 1e3))} KB`;

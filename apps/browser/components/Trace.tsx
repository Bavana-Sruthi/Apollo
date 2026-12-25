/** The mark that everything from one mystery carries. */
export function Mark({ sigil, size = 44 }: { sigil: string; size?: number }) {
  return (
    <svg viewBox="0 0 100 100" width={size} height={size} className="shrink-0" aria-hidden
      fill="none" stroke="currentColor" strokeWidth="4" strokeLinecap="round" strokeLinejoin="round">
      <path d={sigil} />
    </svg>
  );
}

/** Something that is not from here: what a clue looks like outside of a page. */
export default function Trace({ sigil, text, children }: { sigil: string; text: string; children?: React.ReactNode }) {
  return (
    <div className="flex items-start gap-4 font-engraved">
      <Mark sigil={sigil} />
      <div className="min-w-0">
        <p className="max-w-[58ch] text-lg leading-snug italic">{text}</p>
        {children}
      </div>
    </div>
  );
}

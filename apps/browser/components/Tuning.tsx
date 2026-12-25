import { type Progress, useProgress } from "@/lib/nexus";

function describe(progress?: Progress) {
  if (!progress) return "Listening.";
  if (progress.stage === "waiting") return "Another page is coming in first.";
  if (progress.stage === "canon") return "Checking it against what is known.";
  return progress.characters
    ? `${progress.characters.toLocaleString("en")} characters received.`
    : "Listening.";
}

export default function Tuning({
  reality,
  address,
  again,
}: {
  reality: string;
  address: string;
  /** A new edition of a page that already exists. */
  again?: boolean;
}) {
  const progress = useProgress((all) => all[`${reality} ${address}`]);
  return (
    <div
      role="status"
      className="tuning font-engraved text-line flex h-full flex-col justify-center gap-10 bg-chart px-8 sm:px-16"
    >
      <div className="relative h-16" aria-hidden>
        <div
          className="absolute inset-x-0 bottom-0 h-8 opacity-70"
          style={{
            background:
              "repeating-linear-gradient(90deg, var(--color-line) 0 1px, transparent 1px 12px)",
          }}
        />
        <div
          className="absolute inset-x-0 bottom-0 h-14 opacity-70"
          style={{
            background:
              "repeating-linear-gradient(90deg, var(--color-line) 0 1.5px, transparent 1.5px 60px)",
          }}
        />
        <div className="needle absolute -top-2 -bottom-3 w-[3px] bg-signal" />
      </div>
      <div>
        <h2 className="text-4xl text-balance break-words italic sm:text-5xl">
          Tuning in {address}
        </h2>
        <p className="mt-4 max-w-[52ch] text-xl">
          {again
            ? "Listening for another edition. The one you were reading is kept."
            : "Nobody from here has opened this page before. The first look can take a minute or so. After that it stays as you found it."}
        </p>
        <p className="mt-4 text-xl italic">{describe(progress)}</p>
      </div>
    </div>
  );
}

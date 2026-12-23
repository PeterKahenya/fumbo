import { countOf } from "@/lib/utils/format";
import type { Found, Place } from "@/lib/utils/run-view";

const MAX_DOTS = 60; // on one page; more than that no longer reads as an amount

/** Shapes as well as colours, so that neither is needed alone. */
const KINDS = [
  { kind: "added", label: "New", words: "new", mark: "rounded-full bg-accent" },
  {
    kind: "stored",
    label: "Already stored",
    words: "already stored",
    mark: "rounded-full border border-on-surface-subtle",
  },
  { kind: "revised", label: "Revised", words: "revised", mark: "rounded-none bg-warning" },
  {
    kind: "waiting",
    label: "Needs approval",
    words: "waiting for approval",
    mark: "rounded-none border-[1.5px] border-warning",
  },
] as const satisfies readonly { kind: keyof Found; [name: string]: string }[];

const totalOf = (found: Found): number => KINDS.reduce((sum, { kind }) => sum + found[kind], 0);

/** How much was found on each page of the source, a dot for each row. */
export function SourceDots({ places, current }: { places: Place[]; current: number | null }) {
  const most = Math.max(...places.map(({ found }) => totalOf(found)), 0);
  const rowsPerDot = Math.max(1, Math.ceil(most / MAX_DOTS));
  return (
    <div className="flex min-w-0 flex-col gap-lg">
      <div className="flex flex-wrap items-start justify-between gap-lg">
        <div>
          <h2 className="text-title-sm">The source, page by page</h2>
          <p className="text-caption text-on-surface-subtle">
            {rowsPerDot === 1
              ? "Each dot is a row found there"
              : `Each dot is about ${countOf(rowsPerDot, "row")} found there`}
          </p>
        </div>
        <ul className="flex flex-wrap gap-lg text-label-sm font-normal text-on-surface-muted">
          {KINDS.map(({ kind, label, mark }) => (
            <li key={kind} className="flex items-center gap-sm">
              <span aria-hidden="true" className={`size-[7px] ${mark}`} />
              {label}
            </li>
          ))}
        </ul>
      </div>
      {places.length ? (
        <div
          role="img"
          aria-label={places.map(inWords).join("; ")}
          className="grid min-h-[172px] grid-cols-[repeat(auto-fit,minmax(48px,1fr))] items-end gap-xs"
        >
          {places.map((place) => (
            <div
              key={place.index}
              title={inWords(place)}
              className={`flex flex-col items-center justify-end gap-md rounded-sm px-sm pt-md pb-sm transition-colors ${place.index === current ? "bg-accent-tint" : ""}`}
            >
              <Dots found={place.found} rowsPerDot={rowsPerDot} />
              <span
                className={`figure text-axis-tick ${place.index === current ? "text-on-surface" : "text-on-surface-subtle"}`}
              >
                {place.label}
              </span>
            </div>
          ))}
        </div>
      ) : (
        <p className="grid min-h-[172px] place-items-center text-on-surface-subtle">
          The pages appear once the source has been read.
        </p>
      )}
    </div>
  );
}

function inWords({ label, title, found }: Place): string {
  const parts = KINDS.filter(({ kind }) => found[kind]).map(
    ({ kind, words }) => `${found[kind]} ${words}`,
  );
  return `${label} ${title}: ${parts.join(", ") || "nothing found yet"}`;
}

function Dots({ found, rowsPerDot }: { found: Found; rowsPerDot: number }) {
  return (
    <span className="grid grid-cols-5 gap-[3px]">
      {KINDS.flatMap(({ kind, mark }) =>
        Array.from({ length: Math.ceil(found[kind] / rowsPerDot) }, (_, dot) => (
          <span key={`${kind}${dot}`} className={`size-[7px] animate-surface-enter ${mark}`} />
        )),
      )}
    </span>
  );
}

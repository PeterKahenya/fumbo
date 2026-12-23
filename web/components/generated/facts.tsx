import type { ReactNode } from "react";
import { Icon } from "@/components/ui/Icon";
import { Markdown } from "@/components/ui/Markdown";
import { StatTile } from "@/components/ui/StatTile";
import type { Callout as CalloutProps, Facts } from "@/lib/types/conversations";

function Titled({ title, children }: { title: Facts["title"]; children: ReactNode }) {
  return (
    <div className="flex min-w-0 flex-col gap-md">
      {title && <p className="text-title-sm">{title}</p>}
      {children}
    </div>
  );
}

/** Figures side by side, each on its tile. */
export function FactTiles({ title, items }: Facts) {
  return (
    <Titled title={title}>
      <div className="grid grid-cols-[repeat(auto-fit,minmax(min(100%,160px),1fr))] gap-md">
        {items.map(({ label, value, detail }, index) => (
          <StatTile key={index} label={label} value={value} note={detail} />
        ))}
      </div>
    </Titled>
  );
}

/** What happened, one thing after another. */
export function Timeline({ title, items }: Facts) {
  return (
    <Titled title={title}>
      <ol className="flex flex-col rounded-md border border-line bg-surface-card px-card-padding py-lg">
        {items.map(({ label, value, detail }, index) => (
          <li key={index} className="relative flex gap-lg pb-lg last:pb-0">
            <span
              aria-hidden="true"
              className={`relative mt-[7px] size-[7px] shrink-0 rounded-full bg-accent ${index < items.length - 1 ? "after:absolute after:top-[11px] after:left-[3px] after:h-[calc(100%+24px)] after:w-px after:bg-line" : ""}`}
            />
            <span className="min-w-0 break-words">
              <span className="block text-caption text-on-surface-subtle">{label}</span>
              <span className="block">{value}</span>
              {detail && <span className="block text-caption text-on-surface-muted">{detail}</span>}
            </span>
          </li>
        ))}
      </ol>
    </Titled>
  );
}

/** Names with their values, one pair to a line. */
export function KeyValueList({ title, items }: Facts) {
  return (
    <Titled title={title}>
      <dl className="divide-y divide-line rounded-md border border-line bg-surface-card text-body-sm">
        {items.map(({ label, value, detail }, index) => (
          <div key={index} className="flex justify-between gap-xl px-card-padding py-md">
            <dt className="min-w-0 break-words text-on-surface-muted">{label}</dt>
            <dd className="min-w-0 text-right break-words">
              <span className="figure">{value}</span>
              {detail && (
                <span className="block text-caption text-on-surface-subtle">{detail}</span>
              )}
            </dd>
          </div>
        ))}
      </dl>
    </Titled>
  );
}

/** Something to take note of. */
export function Callout({ text, tone }: CalloutProps) {
  const isWarning = tone === "warning";
  return (
    <div
      role="note"
      className="flex gap-lg rounded-md border border-line bg-surface-card p-card-padding text-body-sm"
    >
      <Icon
        name={isWarning ? "warning" : "info"}
        className={`mt-xxs shrink-0 ${isWarning ? "text-warning" : "text-on-surface-muted"}`}
      />
      <Markdown>{text}</Markdown>
    </div>
  );
}

"use client";

import { Button } from "@/components/ui/Button";
import type { LogLine, Mark } from "@/lib/utils/run-log";
import { formatDate, formatTimeOfDay } from "@/lib/utils/format";

const COLOURS: Partial<Record<Mark, string>> = {
  "✓": "text-good",
  "+": "text-good",
  "!": "text-critical-text",
  "⏸": "text-warning",
  "±": "text-warning",
};

type RunLogProps = {
  lines: LogLine[];
  /** Whether new lines are read out as they come. */
  isLive?: boolean;
};

/** A run's log: when, a mark, and a sentence. */
export function RunLog({ lines, isLive = false }: RunLogProps) {
  return (
    <ol role={isLive ? "log" : undefined} aria-label="Log" className="flex flex-col py-md">
      {lines.map((line) => (
        <li
          key={line.key}
          className={`grid grid-cols-[62px_14px_minmax(0,1fr)] items-baseline gap-md px-[14px] py-[3px] ${isLive ? "animate-surface-enter" : ""}`}
        >
          <time dateTime={line.at} className="figure text-figure-sm text-on-surface-subtle">
            {formatTimeOfDay(line.at)}
          </time>
          <span
            aria-hidden="true"
            className={`figure text-center ${COLOURS[line.mark] ?? "text-on-surface-subtle"}`}
          >
            {line.mark}
          </span>
          <span className="break-words whitespace-pre-line">{line.text}</span>
        </li>
      ))}
    </ol>
  );
}

/** Saves a log as a text file. */
export function DownloadLog({ lines, name }: { lines: LogLine[]; name: string }) {
  function download(): void {
    const text = lines.map(
      (line) => `${formatDate(line.at)} ${formatTimeOfDay(line.at)}  ${line.text}`,
    );
    const url = URL.createObjectURL(new Blob([`${text.join("\n")}\n`], { type: "text/plain" }));
    const link = document.createElement("a");
    link.href = url;
    link.download = `${name}.txt`;
    link.click();
    URL.revokeObjectURL(url);
  }
  return (
    <Button variant="ghost" size="small" icon="download" onClick={download}>
      Download
    </Button>
  );
}

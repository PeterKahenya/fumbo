"use client";

import Link from "next/link";
import { useCallback, useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { Icon } from "@/components/ui/Icon";
import { Loaded } from "@/components/ui/states";
import { useProvenance, type ValueRef } from "@/lib/hooks/useCatalogue";
import { useSession } from "@/lib/providers/AppProviders";
import { isAdmin } from "@/lib/types/auth";
import type { Provenance } from "@/lib/types/data";
import { pagesInWords } from "@/lib/utils/run-log";
import { runTitle } from "@/lib/utils/run-words";
import { formatStamp, formatValue, type ValueType } from "@/lib/utils/values";

const [WIDTH, ROOM_BELOW, MARGIN] = [320, 260, 8];

type ProvenanceTipProps = {
  of: ValueRef;
  /** The value on the page that it's about. */
  cell: HTMLElement;
  /** The value's column and table, in words. */
  title: string;
  column: ValueType;
  onEnter: () => void;
  onLeave: () => void;
};

/** Where a stored value came from: the source, its section, and the run that stored it. */
export function ProvenanceTip({ of, cell, title, column, onEnter, onLeave }: ProvenanceTipProps) {
  const { data, error, mutate } = useProvenance(of);
  const place = usePlaceBeside(cell);
  // On the page itself, since what is around a table may clip it.
  return createPortal(
    <div
      id="provenance"
      role="dialog"
      aria-label="Where this value came from"
      tabIndex={-1}
      onPointerEnter={onEnter}
      onPointerLeave={onLeave}
      className="fixed z-50 max-h-[320px] animate-surface-enter overflow-y-auto rounded-md border border-line bg-surface-panel p-lg text-caption shadow-tooltip"
      style={{ width: WIDTH, ...place }}
    >
      <p className="mb-md font-medium">{title}</p>
      <Loaded
        data={data}
        error={error}
        onRetry={mutate}
        loading={<p className="text-on-surface-subtle">Looking up its source</p>}
      >
        {(provenance) => <Details provenance={provenance} column={column} />}
      </Loaded>
    </div>,
    document.body,
  );
}

/** Follow a cell: below it, or above it near the bottom of the window. */
function usePlaceBeside(cell: HTMLElement): { left: number; top?: number; bottom?: number } {
  const measure = useCallback(() => {
    const { left, top, bottom } = cell.getBoundingClientRect();
    const furthest = window.innerWidth - WIDTH - MARGIN;
    const isLow = window.innerHeight - bottom < ROOM_BELOW && top > ROOM_BELOW;
    return {
      left: Math.max(MARGIN, Math.min(left, furthest)),
      ...(isLow ? { bottom: window.innerHeight - top + 4 } : { top: bottom + 4 }),
    };
  }, [cell]);
  const [place, setPlace] = useState(measure);
  const frame = useRef(0);
  useEffect(() => {
    const follow = () => {
      cancelAnimationFrame(frame.current);
      frame.current = requestAnimationFrame(() => setPlace(measure()));
    };
    window.addEventListener("scroll", follow, true);
    window.addEventListener("resize", follow);
    return () => {
      cancelAnimationFrame(frame.current);
      window.removeEventListener("scroll", follow, true);
      window.removeEventListener("resize", follow);
    };
  }, [measure]);
  return place;
}

function Details({ provenance, column }: { provenance: Provenance; column: ValueType }) {
  const canOpen = isAdmin(useSession());
  const { source, section, run, stored_at, is_revised, pending_revision } = provenance;
  return (
    <div className="flex flex-col gap-md text-on-surface-muted">
      {source ? (
        <div className="flex gap-md">
          <Icon
            name={source.kind === "file" ? "document" : "web-page"}
            size={13}
            className="mt-xxs text-on-surface-subtle"
          />
          <div className="min-w-0">
            <p className="break-words text-on-surface">{source.name}</p>
            {section && <p>{`${section.title}${pagesInWords(section.pages)}`}</p>}
            <p className="text-on-surface-subtle">{`Retrieved ${formatStamp(source.retrieved_at)}`}</p>
          </div>
        </div>
      ) : (
        <p>The source isn&apos;t kept any more.</p>
      )}
      <p>
        Stored by{" "}
        {canOpen ? (
          <Link href={`/runs/${run.id}`} className="text-on-surface underline">
            {runTitle(run)}
          </Link>
        ) : (
          runTitle(run)
        )}
        , {formatStamp(stored_at)}
      </p>
      {is_revised && <p className="text-on-surface">Corrected by a later source</p>}
      {pending_revision && (
        <div className="rounded-sm bg-warning-tint p-md text-on-surface">
          <p>{`A new value waits for approval: ${formatValue(pending_revision.value, column)}`}</p>
          <Link href={`/approvals/${pending_revision.approval_id}`} className="underline">
            Review the change
          </Link>
        </div>
      )}
    </div>
  );
}

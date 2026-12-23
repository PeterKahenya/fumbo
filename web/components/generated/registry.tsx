"use client";

import type { ComponentType, ReactNode } from "react";
import type { z } from "zod";
import { WidgetCard } from "@/components/dashboards/WidgetCard";
import { Button } from "@/components/ui/Button";
import { Icon } from "@/components/ui/Icon";
import { Markdown } from "@/components/ui/Markdown";
import { usePartData } from "@/lib/hooks/useConversations";
import {
  callout,
  chartPart,
  facts,
  noticePart,
  tablePart,
  textPart,
  type ChartPart,
  type TablePart,
} from "@/lib/types/conversations";
import { Callout, FactTiles, KeyValueList, Timeline } from "./facts";

type Draw = (given: unknown) => ReactNode;

/** Let a component be drawn from the model's contents, if they're what it takes. */
function drawn<Props extends object>(
  contents: z.ZodType<Props>,
  Component: ComponentType<Props>,
): Draw {
  return function draw(given) {
    const { data } = contents.safeParse(given);
    return data ? <Component {...data} /> : null;
  };
}

/** The components an answer may ask for by name. There are no others. */
const COMPONENTS = new Map<unknown, Draw>([
  ["MetricCard", drawn(facts, FactTiles)],
  ["Comparison", drawn(facts, FactTiles)],
  ["Timeline", drawn(facts, Timeline)],
  ["KeyValueList", drawn(facts, KeyValueList)],
  ["Callout", drawn(callout, Callout)],
]);

type GeneratedPartProps = {
  /** A part of an answer. It comes from a language model, so it's checked here. */
  part: unknown;
  messageId: string;
  /** Put a chart or table on a dashboard. */
  onPin: (index: number) => void;
};

/** One part of an answer, or a notice in place of one that can't be shown. */
export function GeneratedPart({ part, messageId, onPin }: GeneratedPartProps) {
  const text = textPart.safeParse(part).data;
  if (text) return <Markdown className="text-body-md">{text.text}</Markdown>;
  const notice = noticePart.safeParse(part).data;
  if (notice) return <Notice>{notice.text}</Notice>;
  const query = chartPart.safeParse(part).data ?? tablePart.safeParse(part).data;
  if (query) return <QueryPart part={query} messageId={messageId} onPin={onPin} />;
  const { kind, component } = (part ?? {}) as { kind?: unknown; component?: unknown };
  return (
    (kind === "ui" && COMPONENTS.get(component)?.(part)) || (
      <Notice>This part of the answer can&apos;t be shown.</Notice>
    )
  );
}

/** Something Fumbo says about its own answer. */
export function Notice({ children }: { children: ReactNode }) {
  return (
    <p className="flex gap-md text-body-sm text-on-surface-subtle">
      <Icon name="info" className="mt-xxs shrink-0" />
      <span className="min-w-0 break-words">{children}</span>
    </p>
  );
}

type QueryPartProps = Omit<GeneratedPartProps, "part"> & { part: ChartPart | TablePart };

function QueryPart({ part, messageId, onPin }: QueryPartProps) {
  const { kind, title, spec, index } = part;
  const { data, error, mutate } = usePartData(messageId, index);
  return (
    <div className="flex min-w-0 flex-col items-start gap-md">
      <div className={`flex w-full flex-col ${kind === "chart" ? "h-[290px]" : "max-h-[380px]"}`}>
        <WidgetCard title={title} spec={spec} data={data} error={error} onRetry={mutate} />
      </div>
      <Button variant="ghost" size="small" icon="pin" onClick={() => onPin(index)}>
        Pin to dashboard
      </Button>
    </div>
  );
}

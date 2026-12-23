"use client";

import { useState } from "react";
import { Button } from "@/components/ui/Button";
import { Dialog } from "@/components/ui/Dialog";
import { Loaded, Loading, Problem } from "@/components/ui/states";
import { pinPart } from "@/lib/api/conversations";
import { useAction } from "@/lib/hooks/useAction";
import { useDashboards } from "@/lib/hooks/useDashboards";
import { useSession } from "@/lib/providers/AppProviders";
import { showToast } from "@/lib/stores/ui-store";
import { isAdmin } from "@/lib/types/auth";
import type { DashboardSummary } from "@/lib/types/dashboards";
import { countOf } from "@/lib/utils/format";

type Target = { id: string | null; title: string; about: string };

/** The dashboards someone may pin to, the usual one first. */
function targetsOf(dashboards: readonly DashboardSummary[], canShare: boolean): Target[] {
  const own = dashboards.filter(({ scope, table_id }) => scope === "personal" && !table_id);
  const shared = canShare ? dashboards.filter(({ scope }) => scope === "shared") : [];
  const targets = own
    .toSorted((a, b) => Number(b.is_default) - Number(a.is_default))
    .map(({ id, title, widget_count }): Target => ({
      id,
      title,
      about: `Only you · ${countOf(widget_count, "widget")}`,
    }));
  if (!own.some(({ is_default }) => is_default)) {
    targets.unshift({ id: null, title: "My dashboard", about: "Only you · made when you pin" });
  }
  return [
    ...targets,
    ...shared.map(({ id, title }) => ({ id, title, about: "Shared with everyone" })),
  ];
}

type PinDialogProps = { messageId: string; index: number; onClose: () => void };

/** Choose the dashboard that a chart or table of an answer goes on. */
export function PinDialog({ messageId, index, onClose }: PinDialogProps) {
  const canShare = isAdmin(useSession());
  const { data: dashboards, error, mutate } = useDashboards();
  const [pickedId, setPickedId] = useState<string | null>();
  const targets = dashboards && targetsOf(dashboards, canShare);
  const target = pickedId === undefined ? targets?.[0] : targets?.find(({ id }) => id === pickedId);

  const { run, isBusy, problem } = useAction(async ({ id, title }: Target) => {
    await pinPart(messageId, index, id);
    showToast(`Pinned to ${title}.`);
    void mutate();
    onClose();
  });

  return (
    <Dialog
      title="Pin to a dashboard"
      onClose={onClose}
      actions={
        <>
          <Button onClick={onClose}>Cancel</Button>
          <Button
            variant="primary"
            icon="pin"
            disabled={!target || isBusy}
            onClick={() => target && run(target)}
          >
            Pin
          </Button>
        </>
      }
    >
      <div className="flex flex-col gap-lg">
        <p className="text-on-surface-muted">It keeps updating as new data arrives.</p>
        <Loaded data={targets} error={error} onRetry={mutate} loading={<Loading rows={2} />}>
          {(all) => (
            <fieldset className="flex flex-col gap-md">
              <legend className="sr-only">Dashboard</legend>
              {all.map(({ id, title, about }) => (
                <label
                  key={id ?? "new"}
                  className={`flex cursor-pointer items-center gap-[10px] rounded-md border px-lg py-[10px] ${id === target?.id ? "border-accent bg-accent-tint" : "border-line bg-surface-inset hover:bg-surface-card"}`}
                >
                  <input
                    type="radio"
                    name="dashboard"
                    checked={id === target?.id}
                    onChange={() => setPickedId(id)}
                    className="accent-accent"
                  />
                  <span className="min-w-0">
                    <span className="block break-words">{title}</span>
                    <span className="block text-caption text-on-surface-muted">{about}</span>
                  </span>
                </label>
              ))}
            </fieldset>
          )}
        </Loaded>
        <Problem error={problem} />
      </div>
    </Dialog>
  );
}

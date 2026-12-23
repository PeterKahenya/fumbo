"use client";

import Link from "next/link";
import { useState, type ReactNode } from "react";
import { Button } from "@/components/ui/Button";
import { Dialog } from "@/components/ui/Dialog";
import { Icon } from "@/components/ui/Icon";
import { Loading, Problem } from "@/components/ui/states";
import { cancelRollback, confirmRollback } from "@/lib/api/rollbacks";
import { useAction } from "@/lib/hooks/useAction";
import { isGoing, useRollback } from "@/lib/hooks/useRollback";
import type { Rollback, RollbackPlan } from "@/lib/types/rollbacks";
import type { Run } from "@/lib/types/runs";
import { countOf, formatDateTime } from "@/lib/utils/format";
import { keptWords, revertWords } from "@/lib/utils/rollback-words";

type RollbackDialogProps = {
  run: Run;
  /** The rollback whose plan it shows. */
  rollbackId: string;
  onClose: () => void;
  /** Called when it's confirmed, or dropped. */
  onSettled: () => void;
};

/** What rolling a run back would do, to confirm or to drop. */
export function RollbackDialog({ run, rollbackId, onClose, onSettled }: RollbackDialogProps) {
  const { data: rollback, error, mutate } = useRollback(rollbackId);
  const [agreedTo, setAgreedTo] = useState<string | null>(null);
  const confirm = useAction(async (digest: string) => {
    try {
      await mutate(await confirmRollback(rollbackId, digest), { revalidate: false });
    } catch (problem) {
      setAgreedTo(null); // they agreed to the old plan; the new one is another question
      await mutate();
      throw problem;
    }
    onSettled();
    onClose();
  });
  const drop = useAction(async () => cancelRollback(rollbackId));
  const digest = rollback?.plan_digest ?? null;
  const elsewhere = rollback && settledElsewhere(rollback);
  const plan = rollback?.status === "awaiting_confirmation" && !elsewhere ? rollback.plan : null;

  async function close(): Promise<void> {
    // Once dropping it was refused they've read why, and closing only closes.
    if (!elsewhere && rollback?.status !== "failed" && !drop.problem && !(await drop.run())) {
      await mutate();
      return;
    }
    onSettled();
    onClose();
  }

  return (
    <Dialog
      width="wide"
      title={`Roll back run #${run.number}?`}
      onClose={close}
      actions={
        <>
          <Button disabled={drop.isBusy} onClick={close}>
            {elsewhere || drop.problem ? "Done" : "Keep the data"}
          </Button>
          <Button
            variant="danger"
            icon="undo"
            disabled={!plan || !digest || agreedTo !== digest || confirm.isBusy}
            onClick={() => digest && confirm.run(digest)}
          >
            Roll back run
          </Button>
        </>
      }
    >
      <div className="flex flex-col gap-lg">
        <p className="text-on-surface-muted">
          {plan?.blocked.length
            ? `Rolling back undoes what run #${run.number} changed, except what later runs need.`
            : `Rolling back puts the data back the way it was before run #${run.number}.`}{" "}
          This is recorded in the run&apos;s log.
        </p>
        {elsewhere ? (
          <p>{elsewhere}</p>
        ) : plan ? (
          <>
            <Plan plan={plan} />
            {plan.reverts.length > 0 && (
              <label className="flex cursor-pointer items-start gap-[10px] text-body-sm text-on-surface-muted">
                <input
                  type="checkbox"
                  className="mt-[3px] accent-critical"
                  checked={agreedTo === digest}
                  onChange={(event) => setAgreedTo(event.target.checked ? digest : null)}
                />
                I understand this changes stored data that explorers may already be using.
              </label>
            )}
          </>
        ) : rollback?.status === "failed" ? (
          <Problem
            error={{ message: rollback.error ?? "What it would undo couldn't be worked out." }}
          />
        ) : error ? (
          <Problem error={error} />
        ) : (
          <Loading rows={3} label="Working out what it would undo" />
        )}
        <Problem error={confirm.problem ?? drop.problem} />
      </div>
    </Dialog>
  );
}

/** Say what someone else did with a rollback that was open here. */
function settledElsewhere({ status, confirmed_at }: Rollback): string | null {
  if (status === "cancelled")
    return "Someone closed this rollback, so nothing was undone. Close this and start again if you still want it.";
  if (status === "completed") return "This run has already been rolled back.";
  if (status === "running" || (status === "awaiting_confirmation" && confirmed_at))
    return "Someone confirmed this rollback, and it has already started.";
  return null;
}

function Plan({ plan }: { plan: RollbackPlan }) {
  return (
    <>
      {plan.reverts.length ? (
        <ul className="flex flex-col gap-md">
          {plan.reverts.map((change, index) => (
            <li key={index} className="flex gap-[10px]">
              <span aria-hidden="true" className="figure text-on-surface-subtle">
                ↺
              </span>
              {revertWords(change)}
            </li>
          ))}
        </ul>
      ) : (
        <p>There is nothing that can be undone.</p>
      )}
      <Blocked blocked={plan.blocked} />
      {plan.warnings.map((warning) => (
        <Note key={`${warning.run_id}${warning.table}`}>
          <Link href={`/runs/${warning.run_id}`} className="hover:underline">
            {warning.run}
          </Link>{" "}
          <span className="text-on-surface-muted">
            skipped {countOf(warning.already_stored, "row")} of {warning.table} because they were
            stored already. Re-run it afterwards if you want them.
          </span>
        </Note>
      ))}
    </>
  );
}

function Blocked({ blocked }: { blocked: RollbackPlan["blocked"] }) {
  if (!blocked.length) return null;
  const isOne = blocked.length === 1;
  return (
    <Note>
      <p className="font-medium">
        {countOf(blocked.length, "change")} {isOne ? "stays" : "stay"}, because a later run needs{" "}
        {isOne ? "it" : "them"}
      </p>
      <Kept blocked={blocked} />
    </Note>
  );
}

function Kept({ blocked }: { blocked: RollbackPlan["blocked"] }) {
  return (
    <ul className="mt-xxs flex flex-col gap-xs text-on-surface-muted">
      {blocked.map((change, index) => (
        <li key={index}>
          {keptWords(change)}:{" "}
          <Link
            href={`/runs/${change.run_id}`}
            className="text-on-surface underline underline-offset-2"
          >
            {change.run}
          </Link>
          . {change.reason}
        </li>
      ))}
    </ul>
  );
}

function Note({ children }: { children: ReactNode }) {
  return (
    <div className="flex gap-[10px] rounded-md border border-line bg-surface-card p-lg text-body-sm">
      <Icon name="warning" className="mt-xs text-warning" />
      <div className="min-w-0">{children}</div>
    </div>
  );
}

type RollbackBannerProps = {
  run: Run;
  /** Open the plan of a rollback that nobody has confirmed as it is now. */
  onLook: () => void;
};

/** How a run's latest rollback went, or how it's going. */
export function RollbackBanner({ run, onLook }: RollbackBannerProps) {
  const { data: rollback } = useRollback(run.rollback?.id ?? null);
  if (!rollback) return null;
  if (isGoing(rollback) && rollback.status !== "planning") {
    return (
      <Banner title="Rolling back">
        {rollback.status === "running"
          ? "The data is being put back. This page follows it."
          : "It starts as soon as no run of this task is going."}
      </Banner>
    );
  }
  if (rollback.status === "awaiting_confirmation") {
    return (
      <Banner title="The rollback isn't confirmed">
        Nothing was undone. What it would undo may have changed since it was planned, so it has to
        be looked at again.
        <Button className="mt-md" onClick={onLook}>
          Look again
        </Button>
      </Banner>
    );
  }
  if (rollback.status === "failed" && rollback.confirmed_at) {
    return (
      <Banner title="The rollback failed">
        {rollback.error} Nothing was undone. Try again when you&apos;re ready.
      </Banner>
    );
  }
  if (rollback.status !== "completed") return null;
  const blocked = rollback.plan?.blocked ?? [];
  const by = rollback.confirmed_by ? ` by ${rollback.confirmed_by}` : "";
  const at = rollback.finished_at ? `, ${formatDateTime(rollback.finished_at)}` : "";
  if (!blocked.length) return <Banner title={`Rolled back${by}${at}`} />;
  return (
    <Banner title={`Partly rolled back${by}${at}`}>
      These stay because later runs need them. Roll those runs back first to undo them too.
      <Kept blocked={blocked} />
    </Banner>
  );
}

function Banner({ title, children }: { title: string; children?: ReactNode }) {
  return (
    <section
      role="status"
      className="flex gap-lg rounded-md border border-line bg-surface-card px-[14px] py-lg text-body-sm"
    >
      <span aria-hidden="true" className="figure text-[18px] leading-none text-on-surface-muted">
        ↺
      </span>
      <div className="min-w-0">
        <p className="font-medium">{title}</p>
        {children && <div className="text-on-surface-subtle">{children}</div>}
      </div>
    </section>
  );
}

"use client";

import type { ReactNode } from "react";
import { useAction } from "@/lib/hooks/useAction";
import { Button } from "./Button";
import { Dialog } from "./Dialog";
import { Problem } from "./states";

type ConfirmDialogProps = {
  title: string;
  /** What will happen, on the button that makes it happen. */
  confirmLabel: string;
  dismissLabel?: string;
  /** Does it. The dialog closes when it's done, and says why if it's refused. */
  onConfirm: () => Promise<unknown>;
  onClose: () => void;
  children: ReactNode;
};

/** Ask before doing something that is hard to take back. */
export function ConfirmDialog({
  title,
  confirmLabel,
  dismissLabel = "Cancel",
  onConfirm,
  onClose,
  children,
}: ConfirmDialogProps) {
  const { run, isBusy, problem } = useAction(onConfirm);
  return (
    <Dialog
      title={title}
      onClose={onClose}
      actions={
        <>
          <Button onClick={onClose}>{dismissLabel}</Button>
          <Button
            variant="danger"
            disabled={isBusy}
            onClick={async () => {
              if (await run()) onClose();
            }}
          >
            {confirmLabel}
          </Button>
        </>
      }
    >
      <div className="flex flex-col gap-lg text-on-surface-muted">
        {children}
        <Problem error={problem} />
      </div>
    </Dialog>
  );
}

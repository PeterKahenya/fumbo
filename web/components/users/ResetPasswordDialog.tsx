"use client";

import { useState } from "react";
import { Button } from "@/components/ui/Button";
import { Dialog } from "@/components/ui/Dialog";
import { Problem } from "@/components/ui/states";
import { resetPassword } from "@/lib/api/users";
import { useAction } from "@/lib/hooks/useAction";
import type { User } from "@/lib/types/users";
import { TemporaryPasswordNote } from "./TemporaryPasswordNote";

type ResetPasswordDialogProps = { person: User; onClose: () => void; onReset: () => unknown };

export function ResetPasswordDialog({ person, onClose, onReset }: ResetPasswordDialogProps) {
  const [password, setPassword] = useState<string | null>(null);
  const { run, isBusy, problem } = useAction(async () => {
    setPassword((await resetPassword(person.id)).temporary_password);
    void onReset();
  });
  /** Close it, but not while the only showing of the new password is on its way. */
  const close = () => {
    if (!isBusy) onClose();
  };
  return (
    <Dialog
      title={`Reset password for ${person.name}?`}
      onClose={close}
      actions={
        password ? (
          <Button variant="primary" onClick={onClose}>
            Done
          </Button>
        ) : (
          <>
            <Button disabled={isBusy} onClick={close}>
              Cancel
            </Button>
            <Button variant="danger" disabled={isBusy} onClick={run}>
              Reset password
            </Button>
          </>
        )
      }
    >
      {password ? (
        <TemporaryPasswordNote password={password} />
      ) : (
        <div className="flex flex-col gap-lg text-on-surface-muted">
          <p>
            Their current password stops working and they&apos;re signed out everywhere. They get a
            temporary one from you and choose their own at their next sign-in.
          </p>
          <Problem error={problem} />
        </div>
      )}
    </Dialog>
  );
}

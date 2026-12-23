"use client";

import { useId } from "react";
import { Button } from "@/components/ui/Button";
import { Dialog } from "@/components/ui/Dialog";
import { TextField } from "@/components/ui/fields";
import { Problem } from "@/components/ui/states";
import { useForm } from "@/lib/hooks/useForm";
import type { User } from "@/lib/types/users";

type NameDialogProps = {
  person: User;
  onClose: () => void;
  onSave: (name: string) => Promise<unknown>;
};

export function NameDialog({ person, onClose, onSave }: NameDialogProps) {
  const formId = useId();
  const { onSubmit, isBusy, errors, problem } = useForm({
    fields: ["name"],
    check: ({ name }) => ({ name: !name.trim() && "Enter their name." }),
    send: async ({ name }) => {
      await onSave(name);
      onClose();
    },
  });
  return (
    <Dialog
      title="Change name"
      onClose={onClose}
      actions={
        <>
          <Button onClick={onClose}>Cancel</Button>
          <Button type="submit" form={formId} variant="primary" disabled={isBusy}>
            Save name
          </Button>
        </>
      }
    >
      <form id={formId} noValidate onSubmit={onSubmit} className="flex flex-col gap-xl">
        <TextField
          label="Full name"
          name="name"
          autoComplete="off"
          // Without a name yet, the service gives their email.
          defaultValue={person.name === person.email ? "" : person.name}
          error={errors.name}
        />
        <Problem error={problem} />
      </form>
    </Dialog>
  );
}

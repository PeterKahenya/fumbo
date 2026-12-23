"use client";

import { useId, useState } from "react";
import { Button } from "@/components/ui/Button";
import { Dialog } from "@/components/ui/Dialog";
import { Choices, TextField } from "@/components/ui/fields";
import { Problem } from "@/components/ui/states";
import { addUser } from "@/lib/api/users";
import { useForm } from "@/lib/hooks/useForm";
import type { GivenRole, TemporaryPassword } from "@/lib/types/users";
import { TemporaryPasswordNote } from "./TemporaryPasswordNote";

const ROLES = [
  { value: "explorer", label: "Explorer", hint: "Explores the tables you give them" },
  { value: "admin", label: "Admin", hint: "Sets up tasks, approves changes, sees all data" },
] as const;

type AddUserDialogProps = { onClose: () => void; onAdded: () => unknown };

export function AddUserDialog({ onClose, onAdded }: AddUserDialogProps) {
  const formId = useId();
  const [role, setRole] = useState<GivenRole>("explorer");
  const [added, setAdded] = useState<TemporaryPassword | null>(null);
  const { onSubmit, isBusy, errors, problem } = useForm({
    fields: ["name", "email"],
    check: ({ name, email }) => ({
      name: !name.trim() && "Enter their name.",
      email: !email && "Enter their email.",
    }),
    send: async (person) => {
      setAdded(await addUser({ ...person, role }));
      void onAdded();
    },
  });
  /** Close it, but not while the only showing of the password is on its way. */
  const close = () => {
    if (!isBusy) onClose();
  };
  return (
    <Dialog
      title="Add a user"
      onClose={close}
      actions={
        added ? (
          <Button variant="primary" onClick={onClose}>
            Done
          </Button>
        ) : (
          <>
            <Button disabled={isBusy} onClick={close}>
              Cancel
            </Button>
            <Button type="submit" form={formId} variant="primary" disabled={isBusy}>
              Add user
            </Button>
          </>
        )
      }
    >
      {added ? (
        <div className="flex flex-col gap-lg">
          <p className="font-medium">{added.user.name} is added</p>
          <TemporaryPasswordNote password={added.temporary_password} />
        </div>
      ) : (
        <form id={formId} noValidate onSubmit={onSubmit} className="flex flex-col gap-xl">
          <TextField
            label="Full name"
            name="name"
            placeholder="Wanjiku Mwangi"
            autoComplete="off"
            error={errors.name}
          />
          <TextField
            label="Email"
            name="email"
            type="email"
            placeholder="name@organisation.go.ke"
            autoComplete="off"
            error={errors.email}
          />
          <Choices label="Role" look="cards" options={ROLES} value={role} onChange={setRole} />
          <Problem error={problem} />
        </form>
      )}
    </Dialog>
  );
}

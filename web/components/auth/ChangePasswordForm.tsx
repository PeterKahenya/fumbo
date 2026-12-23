"use client";

import { useState } from "react";
import { Button } from "@/components/ui/Button";
import { Icon } from "@/components/ui/Icon";
import { TextField } from "@/components/ui/fields";
import { Problem } from "@/components/ui/states";
import { changePassword } from "@/lib/api/auth";
import { useForm } from "@/lib/hooks/useForm";
import { MIN_PASSWORD_CHARS } from "@/lib/utils/forms";
import { goTo } from "@/lib/utils/navigate";

/** Choose one's own password, in place of a temporary one or an earlier one. */
export function ChangePasswordForm({ isTemporary }: { isTemporary: boolean }) {
  const [chosen, setChosen] = useState("");
  const [again, setAgain] = useState("");
  const currentLabel = isTemporary ? "Temporary password" : "Current password";
  const isLongEnough = chosen.length >= MIN_PASSWORD_CHARS;
  const isTheSame = chosen !== "" && chosen === again;
  const { onSubmit, isBusy, errors, problem } = useForm({
    fields: ["current_password", "new_password", "again"],
    check: (values) => ({
      current_password: !values.current_password && `Enter your ${currentLabel.toLowerCase()}.`,
      new_password: !isLongEnough && `Use at least ${MIN_PASSWORD_CHARS} characters.`,
      again: !isTheSame && "This isn't the same as the new password.",
    }),
    send: async (values) => {
      await changePassword(values.current_password, values.new_password);
      goTo("/");
    },
  });
  return (
    <>
      <h1 className="text-headline-lg">Choose your own password</h1>
      <p className="mt-xs mb-2xl text-on-surface-subtle">
        {isTemporary
          ? "Your password is a temporary one from your superuser. Pick a new one to carry on."
          : "You'll be signed out everywhere else."}
      </p>
      <form method="post" noValidate onSubmit={onSubmit} className="flex flex-col gap-xl">
        <TextField
          label={currentLabel}
          name="current_password"
          type="password"
          autoComplete="current-password"
          placeholder={isTemporary ? "From your superuser" : undefined}
          error={errors.current_password}
        />
        <TextField
          label="New password"
          name="new_password"
          type="password"
          autoComplete="new-password"
          value={chosen}
          onChange={(event) => setChosen(event.target.value)}
          error={errors.new_password}
        />
        <TextField
          label="Type it again"
          name="again"
          type="password"
          autoComplete="new-password"
          value={again}
          onChange={(event) => setAgain(event.target.value)}
          error={errors.again}
        />
        <ul className="flex flex-col gap-sm text-body-sm">
          <Rule isMet={isLongEnough}>At least {MIN_PASSWORD_CHARS} characters</Rule>
          <Rule isMet={isTheSame}>Both the same</Rule>
        </ul>
        <Problem error={problem} />
        <Button type="submit" variant="primary" disabled={isBusy} className="mt-xs">
          Save and continue
        </Button>
      </form>
    </>
  );
}

function Rule({ isMet, children }: { isMet: boolean; children: React.ReactNode }) {
  return (
    <li
      className={`flex items-center gap-md ${isMet ? "text-on-surface" : "text-on-surface-subtle"}`}
    >
      <span
        className={`grid size-[16px] place-items-center rounded-full text-surface ${isMet ? "bg-good" : "bg-line"}`}
      >
        {isMet && <Icon name="check" size={10} />}
      </span>
      <span>{children}</span>
      <span className="sr-only">{isMet ? "Done" : "Not yet"}</span>
    </li>
  );
}

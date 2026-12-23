"use client";

import Link from "next/link";
import { Button } from "@/components/ui/Button";
import { TextField } from "@/components/ui/fields";
import { Problem } from "@/components/ui/states";
import { signUp } from "@/lib/api/auth";
import { useForm } from "@/lib/hooks/useForm";
import { MIN_PASSWORD_CHARS } from "@/lib/utils/forms";
import { goTo } from "@/lib/utils/navigate";

export function SignUpForm() {
  const { onSubmit, isBusy, errors, problem } = useForm({
    fields: ["name", "email", "password"],
    check: ({ name, email, password }) => ({
      name: !name.trim() && "Enter your name.",
      email: !email && "Enter your email.",
      password:
        password.length < MIN_PASSWORD_CHARS && `Use at least ${MIN_PASSWORD_CHARS} characters.`,
    }),
    send: async (account) => {
      await signUp(account);
      goTo("/");
    },
  });
  return (
    <>
      <h1 className="text-headline-lg">Create your account</h1>
      <p className="mt-xs mb-2xl text-on-surface-subtle">
        You&apos;ll start as an explorer. An admin decides which data tables you can see.
      </p>
      <form method="post" noValidate onSubmit={onSubmit} className="flex flex-col gap-xl">
        <TextField
          label="Full name"
          name="name"
          autoComplete="name"
          placeholder="Grace Njeri"
          error={errors.name}
        />
        <TextField
          label="Work email"
          name="email"
          type="email"
          autoComplete="email"
          placeholder="you@organisation.go.ke"
          error={errors.email}
        />
        <TextField
          label="Password"
          name="password"
          type="password"
          autoComplete="new-password"
          hint={`At least ${MIN_PASSWORD_CHARS} characters. A few words in a row are easy to remember.`}
          error={errors.password}
        />
        <Problem error={problem} />
        <Button type="submit" variant="primary" disabled={isBusy} className="mt-xs">
          Create account
        </Button>
      </form>
      <SignInInstead />
    </>
  );
}

/** What `/signup` says while the superuser keeps sign-up closed. */
export function SignUpClosed() {
  return (
    <>
      <h1 className="text-headline-lg">Sign-up is closed</h1>
      <p className="mt-xs text-on-surface-subtle">
        People can&apos;t make their own accounts at the moment. Ask your Fumbo superuser to add
        you.
      </p>
      <SignInInstead />
    </>
  );
}

function SignInInstead() {
  return (
    <p className="mt-2xl border-t border-line pt-xl text-body-sm text-on-surface-subtle">
      Already have an account?{" "}
      <Link href="/login" className="text-on-surface underline underline-offset-3">
        Sign in
      </Link>
    </p>
  );
}

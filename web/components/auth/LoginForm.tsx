"use client";

import Link from "next/link";
import { Button } from "@/components/ui/Button";
import { TextField } from "@/components/ui/fields";
import { Problem } from "@/components/ui/states";
import { login } from "@/lib/api/auth";
import { useForm } from "@/lib/hooks/useForm";
import { goTo } from "@/lib/utils/navigate";

export function LoginForm({ canSignUp }: { canSignUp: boolean }) {
  const { onSubmit, isBusy, errors, problem } = useForm({
    fields: ["email", "password"],
    check: ({ email, password }) => ({
      email: !email && "Enter your email.",
      password: !password && "Enter your password.",
    }),
    send: async ({ email, password }) => {
      const user = await login(email, password);
      goTo(user.must_change_password ? "/change-password" : "/");
    },
  });
  return (
    <>
      <h1 className="text-headline-lg">Sign in</h1>
      <p className="mt-xs mb-2xl text-on-surface-subtle">
        Use the email and password for your Fumbo account.
      </p>
      <form method="post" noValidate onSubmit={onSubmit} className="flex flex-col gap-xl">
        <TextField
          label="Email"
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
          autoComplete="current-password"
          placeholder="Your password"
          error={errors.password}
        />
        <Problem error={problem} />
        <Button type="submit" variant="primary" disabled={isBusy} className="mt-xs">
          Sign in
        </Button>
      </form>
      <div className="mt-2xl flex flex-col gap-[10px] border-t border-line pt-xl text-body-sm text-on-surface-subtle">
        {canSignUp ? (
          <p>
            New here?{" "}
            <Link href="/signup" className="text-on-surface underline underline-offset-3">
              Create an account
            </Link>
          </p>
        ) : (
          <p>Need an account? Ask your Fumbo superuser to add you.</p>
        )}
        <p>Forgot your password? Your superuser can set a temporary one for you.</p>
      </div>
    </>
  );
}

"use client";

import { useState, type FormEvent } from "react";
import type { ApiError } from "@/lib/api/client";
import { problemsIn, textOf } from "@/lib/utils/forms";
import { useAction } from "./useAction";

type FormOptions<Name extends string> = {
  fields: readonly Name[];
  /** What to fix in each field before it's sent; false for nothing. */
  check: (values: Record<Name, string>) => Partial<Record<Name, string | false>>;
  send: (values: Record<Name, string>) => Promise<unknown>;
};

type Form<Name extends string> = {
  onSubmit: (event: FormEvent<HTMLFormElement>) => Promise<void>;
  isBusy: boolean;
  /** What to fix in each field, found here or by the service. */
  errors: Partial<Record<Name, string>>;
  /** A refusal that isn't about any one field. */
  problem: ApiError | null;
};

/**
 * Check a form's text fields, send them, and put each problem at its field.
 *
 * A form with a password needs `method="post"`: sent before the page is ready, the browser would
 * otherwise put what was typed in the address.
 */
export function useForm<Name extends string>({
  fields,
  check,
  send,
}: FormOptions<Name>): Form<Name> {
  const [found, setFound] = useState<Partial<Record<string, string>> | null>(null);
  const { run, isBusy, problem, clear } = useAction(send);
  const refused = problem?.fields ?? {};
  const isAboutFields = fields.some((name) => refused[name]);
  return {
    onSubmit: async (event) => {
      event.preventDefault();
      const values = textOf(event.currentTarget, ...fields);
      const problems = problemsIn(check(values) as Record<string, string | false>);
      setFound(problems);
      clear();
      if (!problems) await run(values);
    },
    isBusy,
    errors: (found ?? refused) as Partial<Record<Name, string>>,
    problem: isAboutFields ? null : problem,
  };
}

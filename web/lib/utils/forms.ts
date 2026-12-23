export const MIN_PASSWORD_CHARS = 12; // the service refuses shorter ones

/** Read a form's text fields by name. */
export function textOf<Name extends string>(
  form: HTMLFormElement,
  ...names: Name[]
): Record<Name, string> {
  const data = new FormData(form);
  return Object.fromEntries(names.map((name) => [name, String(data.get(name) ?? "")])) as Record<
    Name,
    string
  >;
}

/** Keep only the fields that have something to fix. */
export function problemsIn(
  checks: Record<string, string | false>,
): Readonly<Record<string, string>> | null {
  const problems = Object.entries(checks).filter((check): check is [string, string] => !!check[1]);
  return problems.length ? Object.fromEntries(problems) : null;
}

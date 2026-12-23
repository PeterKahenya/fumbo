/** An event of a stream: its name, `message` for one without, and what it holds. */
export type ServerEvent = { name: string; data: string };

/**
 * Read server-sent events from text that arrives in pieces, split anywhere.
 *
 * The browser's own `EventSource` only reads what's asked for with GET.
 *
 * @param onEvent Called with each event once all of it has arrived.
 * @returns A function to give each piece to.
 */
export function sseParser(onEvent: (event: ServerEvent) => void): (chunk: string) => void {
  let rest = "";
  let name = "message";
  let data: string[] = [];

  function take(line: string): void {
    if (!line) {
      if (data.length) onEvent({ name, data: data.join("\n") });
      name = "message";
      data = [];
      return;
    }
    const [, field, value = ""] = /^([^:]*)(?:: ?(.*))?$/.exec(line) ?? [];
    if (field === "event") name = value;
    if (field === "data") data.push(value);
  }

  return (chunk) => {
    const lines = (rest + chunk).split("\n");
    rest = lines.pop() ?? "";
    for (const line of lines) take(line.replace(/\r$/, ""));
  };
}

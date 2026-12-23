/** Answer the liveness probe without asking the service anything. */
export function GET(): Response {
  return Response.json({ status: "ok" });
}

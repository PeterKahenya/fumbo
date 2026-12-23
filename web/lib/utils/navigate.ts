/**
 * Open a page afresh, dropping everything this one holds.
 *
 * For signing in and out: nothing of the last person stays in memory, or one step back.
 */
export function goTo(path: string): void {
  window.location.replace(path);
}

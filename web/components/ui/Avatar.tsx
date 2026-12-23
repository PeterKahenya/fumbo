import { initials } from "@/lib/utils/format";

/** A person's initials in a circle. Their name goes beside it. */
export function Avatar({ name }: { name: string }) {
  return (
    <span
      aria-hidden="true"
      className="grid size-[28px] shrink-0 place-items-center rounded-full bg-line text-label-sm text-on-surface"
    >
      {initials(name)}
    </span>
  );
}

import type { ReactNode } from "react";
import { Icon, type IconName } from "./Icon";

/** A few words in a small box, about the thing beside it. */
export function Chip({ icon, children }: { icon?: IconName; children: ReactNode }) {
  return (
    <span className="inline-flex shrink-0 items-center gap-xs rounded-sm border border-line bg-surface-inset px-sm py-xxs text-label-sm font-normal whitespace-nowrap text-on-surface-muted">
      {icon && <Icon name={icon} size={11} />}
      {children}
    </span>
  );
}

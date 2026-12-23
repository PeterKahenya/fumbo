"use client";

import { useId, type KeyboardEvent, type ReactNode } from "react";

type TabsProps<T extends string> = {
  label: string;
  tabs: readonly { value: T; label: string }[];
  value: T;
  onChange: (value: T) => void;
  /** What the chosen tab shows. */
  children: ReactNode;
};

/** Parts of a page, one in sight at a time. The arrow keys move between them. */
export function Tabs<T extends string>({ label, tabs, value, onChange, children }: TabsProps<T>) {
  const id = useId();

  function move(event: KeyboardEvent<HTMLDivElement>): void {
    const step = { ArrowRight: 1, ArrowLeft: -1 }[event.key];
    if (!step) return;
    const next = (tabs.findIndex((tab) => tab.value === value) + step + tabs.length) % tabs.length;
    onChange(tabs[next]!.value);
    event.currentTarget.querySelectorAll<HTMLElement>("[role=tab]")[next]!.focus();
  }

  return (
    <div className="flex min-w-0 flex-col gap-section-gap">
      <div
        role="tablist"
        aria-label={label}
        onKeyDown={move}
        className="flex gap-xl border-b border-line"
      >
        {tabs.map((tab) => {
          const isChosen = tab.value === value;
          return (
            <button
              key={tab.value}
              type="button"
              role="tab"
              id={`${id}-${tab.value}`}
              aria-selected={isChosen}
              aria-controls={`${id}-panel`}
              tabIndex={isChosen ? 0 : -1}
              onClick={() => onChange(tab.value)}
              className={`-mb-px border-b-2 px-xxs py-md text-body-md ${isChosen ? "border-primary font-medium" : "border-transparent text-on-surface-subtle hover:text-on-surface"}`}
            >
              {tab.label}
            </button>
          );
        })}
      </div>
      <div
        role="tabpanel"
        id={`${id}-panel`}
        aria-labelledby={`${id}-${value}`}
        className="flex min-w-0 flex-col gap-section-gap"
      >
        {children}
      </div>
    </div>
  );
}

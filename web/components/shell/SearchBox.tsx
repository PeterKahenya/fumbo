"use client";

import Link from "next/link";
import { useEffect, useId, useRef, useState, type KeyboardEvent } from "react";
import { Icon, type IconName } from "@/components/ui/Icon";
import { Problem } from "@/components/ui/states";
import { useDebounced } from "@/lib/hooks/useDebounced";
import { useSearch } from "@/lib/hooks/useHome";
import { useSession } from "@/lib/providers/AppProviders";
import { isAdmin } from "@/lib/types/auth";
import type { Found } from "@/lib/types/home";
import { countOf } from "@/lib/utils/format";
import { runTitle, STATUS_NAMES } from "@/lib/utils/run-words";

type Hit = { href: string; title: string; about: string };
type Group = {
  label: string;
  icon: IconName;
  hits: Hit[];
  /** The place of its first hit among all of them. */
  start: number;
};

function groupsOf({ tables, dashboards, tasks = [], runs = [] }: Found): Group[] {
  const groups: Omit<Group, "start">[] = [
    {
      label: "Data tables",
      icon: "tables",
      hits: tables.map(({ id, title, description }) => ({
        href: `/visualize/${id}`,
        title,
        about: description,
      })),
    },
    {
      label: "Dashboards",
      icon: "dashboards",
      hits: dashboards
        .filter(({ table_id }) => !table_id) // a table's own view is on the table's page
        .map(({ id, title, scope, author, widget_count }) => ({
          href: `/dashboards/${id}`,
          title,
          about: `${scope === "shared" ? `By ${author}` : "Only you"} · ${countOf(widget_count, "widget")}`,
        })),
    },
    {
      label: "Tasks",
      icon: "tasks",
      hits: tasks.map(({ id, name, description }) => ({
        href: `/tasks/${id}`,
        title: name,
        about: description,
      })),
    },
    {
      label: "Runs",
      icon: "runs",
      hits: runs.map((run) => ({
        href: `/runs/${run.id}`,
        title: runTitle(run),
        about: STATUS_NAMES[run.status],
      })),
    },
  ];
  return groups
    .filter(({ hits }) => hits.length)
    .map((group, at, all) => ({
      ...group,
      start: all.slice(0, at).reduce((sum, { hits }) => sum + hits.length, 0),
    }));
}

/** Finds tables and dashboards from anywhere, and for admins tasks and runs. */
export function SearchBox() {
  const canSeeRuns = isAdmin(useSession());
  const [text, setText] = useState("");
  const [isOpen, setIsOpen] = useState(false);
  const [active, setActive] = useState(0);
  const listId = useId();
  const area = useRef<HTMLDivElement>(null);
  const input = useRef<HTMLInputElement>(null);

  const typed = text.trim();
  const words = useDebounced(typed);
  const { data: found, error } = useSearch(typed && words);
  const groups = found ? groupsOf(found) : [];
  const count = groups.reduce((sum, { hits }) => sum + hits.length, 0);
  const isShown = isOpen && Boolean(typed) && Boolean(found || error);
  const optionId = (index: number) => `${listId}-${index}`;

  useEffect(() => {
    const focus = (event: globalThis.KeyboardEvent) => {
      if (event.key.toLowerCase() !== "k" || !(event.metaKey || event.ctrlKey)) return;
      event.preventDefault();
      input.current?.focus();
      input.current?.select();
    };
    document.addEventListener("keydown", focus);
    return () => document.removeEventListener("keydown", focus);
  }, []);

  function finish(): void {
    setIsOpen(false);
    setText("");
    setActive(0);
  }

  function onKeyDown(event: KeyboardEvent): void {
    if (event.key === "Escape") setIsOpen(false);
    if (!isShown || !count) return;
    if (event.key === "ArrowDown" || event.key === "ArrowUp") {
      event.preventDefault();
      const next = (active + (event.key === "ArrowDown" ? 1 : -1) + count) % count;
      setActive(next);
      document.getElementById(optionId(next))?.scrollIntoView?.({ block: "nearest" });
    }
    if (event.key === "Enter") {
      event.preventDefault();
      document.getElementById(optionId(active))?.click();
    }
  }

  return (
    <div
      ref={area}
      role="search"
      className="relative min-w-0"
      onBlur={(event) => {
        if (!area.current?.contains(event.relatedTarget)) setIsOpen(false);
      }}
    >
      <Icon
        name="search"
        size={13}
        className="pointer-events-none absolute top-1/2 left-[10px] -translate-y-1/2 text-on-surface-subtle"
      />
      <input
        ref={input}
        type="text"
        role="combobox"
        aria-label="Search"
        aria-expanded={isShown}
        aria-controls={listId}
        aria-autocomplete="list"
        aria-activedescendant={isShown && count ? optionId(active) : undefined}
        autoComplete="off"
        maxLength={200}
        placeholder={canSeeRuns ? "Search tables, dashboards, runs" : "Search tables, dashboards"}
        value={text}
        onFocus={() => setIsOpen(true)}
        onChange={(event) => {
          setText(event.target.value);
          setActive(0);
          setIsOpen(true);
        }}
        onKeyDown={onKeyDown}
        className="h-[30px] w-search-width max-w-full rounded-sm border border-control-border bg-surface-inset pr-[46px] pl-[30px] text-body-sm placeholder:text-on-surface-subtle"
      />
      <kbd
        aria-hidden="true"
        className="figure pointer-events-none absolute top-1/2 right-[8px] -translate-y-1/2 rounded-sm border border-line px-xs text-[10px] text-on-surface-subtle"
      >
        ⌘ K
      </kbd>
      {isShown && (
        <div className="absolute top-[36px] right-0 z-40 max-h-[min(480px,70dvh)] w-[min(400px,calc(100vw-32px))] animate-surface-enter overflow-y-auto rounded-md border border-line bg-surface-panel text-body-sm shadow-popover">
          {count > 0 ? (
            <div id={listId} role="listbox" aria-label="What was found" className="pb-sm">
              {groups.map(({ label, icon, hits, start }) => (
                <div key={label} role="group" aria-label={label}>
                  <p
                    aria-hidden="true"
                    className="figure px-lg pt-lg pb-xs text-eyebrow text-on-surface-subtle uppercase"
                  >
                    {label}
                  </p>
                  {hits.map(({ href, title, about }, at) => {
                    const place = start + at;
                    return (
                      <Link
                        key={href}
                        id={optionId(place)}
                        href={href}
                        role="option"
                        aria-selected={place === active}
                        tabIndex={-1}
                        onMouseEnter={() => setActive(place)}
                        onClick={finish}
                        className={`flex items-start gap-md px-lg py-sm ${place === active ? "bg-surface-control-hover" : ""}`}
                      >
                        <Icon name={icon} className="mt-xs shrink-0 text-on-surface-muted" />
                        <span className="min-w-0">
                          <span className="block truncate">{title}</span>
                          <span className="block truncate text-caption text-on-surface-subtle">
                            {about}
                          </span>
                        </span>
                      </Link>
                    );
                  })}
                </div>
              ))}
            </div>
          ) : (
            <div className="p-lg text-on-surface-subtle">
              {error ? (
                <Problem error={error} />
              ) : (
                <p role="status">{`Nothing matches “${words}”.`}</p>
              )}
            </div>
          )}
        </div>
      )}
    </div>
  );
}

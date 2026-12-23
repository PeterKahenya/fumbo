"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { Icon } from "@/components/ui/Icon";
import { Loaded } from "@/components/ui/states";
import { ApiError } from "@/lib/api/client";
import { markRead } from "@/lib/api/notifications";
import { useNotifications, useUnreadCount } from "@/lib/hooks/useNotifications";
import type { Notification } from "@/lib/types/notifications";
import { formatWhen } from "@/lib/utils/format";

/** What needs an admin's attention, behind a bell that says how many are new. */
export function Bell() {
  const [isOpen, setIsOpen] = useState(false);
  const { data: unread = 0, mutate: count } = useUnreadCount();
  const { data, error, mutate } = useNotifications(isOpen);
  const area = useRef<HTMLDivElement>(null);
  const button = useRef<HTMLButtonElement>(null);

  useEffect(() => {
    if (!isOpen) return;
    const closeOutside = (event: PointerEvent) => {
      if (!area.current?.contains(event.target as Node)) setIsOpen(false);
    };
    document.addEventListener("pointerdown", closeOutside);
    return () => document.removeEventListener("pointerdown", closeOutside);
  }, [isOpen]);

  async function open(notification: Notification): Promise<void> {
    setIsOpen(false);
    if (notification.read_at) return;
    try {
      await markRead(notification.id);
    } catch (problem) {
      if (!(problem instanceof ApiError)) throw problem; // it stays new, and that's all
    }
    await Promise.all([count(), mutate()]);
  }

  return (
    <div
      ref={area}
      className="relative"
      onKeyDown={(event) => {
        if (event.key !== "Escape" || !isOpen) return;
        setIsOpen(false);
        button.current?.focus();
      }}
    >
      <button
        ref={button}
        type="button"
        aria-expanded={isOpen}
        aria-label={unread ? `Notifications, ${unread} new` : "Notifications"}
        onClick={() => setIsOpen((now) => !now)}
        className="relative grid size-control-height place-items-center rounded-sm text-on-surface-muted hover:bg-surface-card hover:text-on-surface"
      >
        <Icon name="bell" size={15} />
        {unread > 0 && (
          <span
            aria-hidden="true"
            className="figure absolute -top-xxs -right-xxs min-w-[16px] rounded-sm bg-warning px-[3px] text-center text-[10px] leading-[14px] text-on-warning"
          >
            {unread > 99 ? "99+" : unread}
          </span>
        )}
      </button>
      {isOpen && (
        <div className="absolute top-[38px] right-0 z-40 w-[380px] animate-surface-enter overflow-hidden rounded-md border border-line bg-surface-panel text-body-sm shadow-popover">
          <p className="border-b border-line px-xl py-lg font-medium">Notifications</p>
          <div className="max-h-[420px] overflow-y-auto">
            <Loaded
              data={data?.notifications}
              error={error}
              onRetry={mutate}
              loading={<p className="p-xl text-on-surface-subtle">Loading</p>}
            >
              {(notifications) =>
                notifications.length ? (
                  <ul className="divide-y divide-line">
                    {notifications.map((notification) => (
                      <li key={notification.id}>
                        <Item notification={notification} onOpen={() => open(notification)} />
                      </li>
                    ))}
                  </ul>
                ) : (
                  <p className="p-xl text-on-surface-subtle">
                    Nothing yet. Approvals, failed runs and files without a task appear here.
                  </p>
                )
              }
            </Loaded>
          </div>
        </div>
      )}
    </div>
  );
}

function hrefOf({ kind, approval_id, run_id }: Notification): string {
  if (approval_id && kind === "approval_needed") return `/approvals/${approval_id}`;
  return run_id ? `/runs/${run_id}` : "/tasks";
}

function Item({ notification, onOpen }: { notification: Notification; onOpen: () => void }) {
  const { title, body, read_at, created_at } = notification;
  return (
    <Link
      href={hrefOf(notification)}
      onClick={onOpen}
      className="flex gap-lg px-xl py-lg hover:bg-surface-control-hover"
    >
      <span
        aria-hidden="true"
        className={`mt-sm size-[7px] shrink-0 rounded-full ${read_at ? "" : "bg-accent"}`}
      />
      <span className="min-w-0 flex-1">
        <span className={read_at ? "text-on-surface-muted" : "font-medium"}>{title}</span>
        {!read_at && <span className="sr-only"> (new)</span>}
        <span className="line-clamp-2 block text-caption break-words text-on-surface-subtle">
          {body}
        </span>
      </span>
      <span className="figure shrink-0 text-figure-sm text-on-surface-subtle">
        {formatWhen(created_at)}
      </span>
    </Link>
  );
}

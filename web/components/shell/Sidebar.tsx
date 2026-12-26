"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import type { ReactNode } from "react";
import { Avatar } from "@/components/ui/Avatar";
import { IconButton } from "@/components/ui/Button";
import { Icon, type IconName } from "@/components/ui/Icon";
import { Logo } from "@/components/ui/Logo";
import { ThemeToggle } from "@/components/ui/ThemeToggle";
import { logout } from "@/lib/api/auth";
import { useAction } from "@/lib/hooks/useAction";
import { useRunCounts } from "@/lib/hooks/useRuns";
import { useSession } from "@/lib/providers/AppProviders";
import { isAdmin } from "@/lib/types/auth";
import { showToast } from "@/lib/stores/ui-store";
import { goTo } from "@/lib/utils/navigate";
import { ROLE_NAMES } from "@/lib/utils/words";

type NavItemProps = { href: string; icon: IconName; label: string; badge?: ReactNode };

function NavItem({ href, icon, label, badge }: NavItemProps) {
  const pathname = usePathname();
  const isCurrent = href === "/" ? pathname === "/" : pathname.startsWith(href);
  return (
    <Link
      href={href}
      title={label}
      aria-current={isCurrent ? "page" : undefined}
      className={`relative flex h-control-height items-center gap-[9px] rounded-sm px-[9px] transition-colors duration-150 hover:bg-surface-card hover:text-on-surface max-lg:justify-center ${isCurrent ? "bg-surface-card text-on-surface" : "text-on-surface-muted"}`}
    >
      <Icon name={icon} size={15} />
      <span className="max-lg:sr-only">{label}</span>
      {badge}
    </Link>
  );
}

/** The pages about tasks and their runs, with what is live and what waits. */
function AdminWork() {
  const { data: counts = {} } = useRunCounts();
  const live = counts.running ?? 0;
  const waiting = counts.awaiting_approval ?? 0;
  return (
    <>
      <NavItem href="/tasks" icon="tasks" label="Tasks" />
      <NavItem
        href="/runs"
        icon="runs"
        label="Runs"
        badge={
          live > 0 && (
            <span className="figure ml-auto flex items-center gap-sm text-figure-sm text-on-surface-muted max-lg:absolute max-lg:top-xs max-lg:right-xs">
              <span
                aria-hidden="true"
                className="size-[7px] animate-live-pulse rounded-full bg-accent [animation-iteration-count:3]"
              />
              <span className="max-lg:sr-only">{live} live</span>
            </span>
          )
        }
      />
      <NavItem
        href="/approvals"
        icon="approvals"
        label="Approvals"
        badge={
          waiting > 0 && (
            <span className="figure ml-auto rounded-sm bg-warning px-xs text-figure-sm text-on-warning max-lg:absolute max-lg:top-xxs max-lg:right-xxs">
              {waiting} <span className="sr-only">waiting</span>
            </span>
          )
        }
      />
    </>
  );
}

/** Where someone can go, by their role, and who they are. */
export function Sidebar() {
  const user = useSession();
  const { run, isBusy } = useAction(logout);

  async function signOut(): Promise<void> {
    if (await run()) goTo("/login");
    // Leaving anyway would look signed out while the next person here still gets in.
    else showToast("You're still signed in: Fumbo can't be reached. Try again.");
  }
  return (
    <nav
      aria-label="Main"
      className="sticky top-0 flex h-dvh w-sidebar-width shrink-0 flex-col gap-xxs overflow-y-auto border-r border-line-faint px-[10px] py-[14px] text-body-sm max-lg:w-sidebar-collapsed-width"
    >
      <Link href="/" className="block px-[9px] pt-xs pb-xl max-lg:px-0">
        <Logo className="h-[18px] max-lg:hidden" />
        <Logo markOnly className="mx-auto hidden h-[20px] max-lg:block" />
      </Link>
      <NavItem href="/" icon="home" label="Home" />
      <NavItem href="/visualize" icon="tables" label="Data tables" />
      <NavItem href="/dashboards" icon="dashboards" label="Dashboards" />
      <NavItem href="/interact" icon="ask" label="Ask" />
      {isAdmin(user) && (
        <>
          <div className="figure px-[9px] pt-[14px] pb-xs text-eyebrow text-on-surface-subtle max-lg:sr-only">
            ADMIN
          </div>
          <AdminWork />
          <NavItem href="/access" icon="access" label="Access" />
          <NavItem href="/settings" icon="settings" label="Settings" />
          {user.role === "superuser" && <NavItem href="/users" icon="users" label="Users" />}
        </>
      )}
      <div className="mt-auto flex items-center gap-sm border-t border-line-faint pt-lg pl-[9px] max-lg:flex-col max-lg:px-0">
        <Avatar name={user.name} />
        <div className="min-w-0 flex-1 max-lg:sr-only">
          <div className="truncate">{user.name}</div>
          <div className="text-label-sm font-normal text-on-surface-subtle">
            {ROLE_NAMES[user.role]}
          </div>
        </div>
        <div className="flex shrink-0 max-lg:flex-col">
          <ThemeToggle />
          <IconButton icon="sign-out" label="Sign out" disabled={isBusy} onClick={signOut} />
        </div>
      </div>
    </nav>
  );
}

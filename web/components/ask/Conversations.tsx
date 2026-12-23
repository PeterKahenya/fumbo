"use client";

import Link from "next/link";
import { ButtonLink } from "@/components/ui/Button";
import { useConversations } from "@/lib/hooks/useConversations";
import { groupByAge } from "@/lib/utils/conversation-words";

/** The questions someone asked before, to go back to. */
export function Conversations({ current }: { current: string | null }) {
  const { data = [] } = useConversations();
  return (
    <nav
      aria-label="Conversations"
      className="shrink-0 border-line-faint max-md:border-b md:w-[230px] md:border-r"
    >
      <div className="sticky top-0 overflow-y-auto px-[10px] py-xl max-md:max-h-[200px] md:max-h-dvh">
        <ButtonLink href="/interact" icon="plus" className="w-full">
          New question
        </ButtonLink>
        {groupByAge(data).map(({ label, conversations }) => (
          <section key={label} aria-label={label}>
            <h2 className="figure px-[10px] pt-lg pb-xs text-eyebrow text-on-surface-subtle uppercase">
              {label}
            </h2>
            <ul>
              {conversations.map(({ id, title }) => (
                <li key={id}>
                  <Link
                    href={`/interact/${id}`}
                    title={title}
                    aria-current={id === current ? "page" : undefined}
                    className={`block truncate rounded-sm px-[10px] py-sm text-body-sm hover:bg-surface-card hover:text-on-surface ${id === current ? "bg-surface-card" : "text-on-surface-muted"}`}
                  >
                    {title}
                  </Link>
                </li>
              ))}
            </ul>
          </section>
        ))}
      </div>
    </nav>
  );
}

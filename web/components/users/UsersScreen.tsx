"use client";

import { useState, type ReactNode } from "react";
import Link from "next/link";
import { Page } from "@/components/shell/Page";
import { Avatar } from "@/components/ui/Avatar";
import { Button } from "@/components/ui/Button";
import { Card } from "@/components/ui/Card";
import { ConfirmDialog } from "@/components/ui/ConfirmDialog";
import { Icon } from "@/components/ui/Icon";
import { Loaded } from "@/components/ui/states";
import { changeUser } from "@/lib/api/users";
import { ApiError } from "@/lib/api/client";
import { useAccess } from "@/lib/hooks/useAccess";
import { useTables } from "@/lib/hooks/useCatalogue";
import { useSettings } from "@/lib/hooks/useSettings";
import { useUsers } from "@/lib/hooks/useUsers";
import { showToast } from "@/lib/stores/ui-store";
import type { GivenRole, User } from "@/lib/types/users";
import { countOf, formatWhen } from "@/lib/utils/format";
import { ROLE_NAMES } from "@/lib/utils/words";
import { AddUserDialog } from "./AddUserDialog";
import { NameDialog } from "./NameDialog";
import { ResetPasswordDialog } from "./ResetPasswordDialog";

type Open = { kind: "add" } | { kind: "name" | "reset" | "deactivate"; person: User };

/** The superuser's list of people, to add them, change their role and let them in or out. */
export function UsersScreen() {
  const { data: users, error, mutate } = useUsers();
  const { data: settings } = useSettings();
  const seenBy = useSeenBy();
  const [open, setOpen] = useState<Open | null>(null);
  const close = () => setOpen(null);

  async function change(
    person: User,
    changes: Parameters<typeof changeUser>[1],
    done: string,
  ): Promise<void> {
    await changeUser(person.id, changes);
    await mutate();
    showToast(done);
  }

  /** Do something straight away, from the table. */
  async function changeNow(...args: Parameters<typeof change>): Promise<void> {
    try {
      await change(...args);
    } catch (problem) {
      if (!(problem instanceof ApiError)) throw problem;
      showToast(problem.message);
      await mutate();
    }
  }

  return (
    <Page
      crumbs={[{ label: "Users" }]}
      title="Users"
      subtitle="Add people and choose what they can do. A role change takes effect on the person's next action."
      actions={
        <Button variant="primary" icon="plus" onClick={() => setOpen({ kind: "add" })}>
          Add user
        </Button>
      }
    >
      {settings && (
        <div className="flex flex-wrap items-center gap-[10px] rounded-md border border-line bg-surface-card px-[14px] py-[10px] text-body-sm text-on-surface-muted">
          <Icon name="users" size={15} />
          <span>
            {settings.self_signup_enabled
              ? "Self sign-up is on: people can create their own accounts, which start as explorers. They see only the tables open to everyone until access is granted."
              : "Self sign-up is off: only you can add people."}
          </span>
          <Link href="/settings" className="ml-auto text-on-surface hover:underline">
            Change in Settings
          </Link>
        </div>
      )}
      <Loaded data={users} error={error} onRetry={mutate}>
        {(people) => (
          <>
            <Card isFlush>
              <div className="overflow-x-auto">
                <table className="data-table min-w-[960px]">
                  <thead>
                    <tr>
                      <th scope="col">Person</th>
                      <th scope="col">Role</th>
                      <th scope="col">Status</th>
                      <th scope="col">Tables they see</th>
                      <th scope="col">Last sign-in</th>
                      <th scope="col">
                        <span className="sr-only">Actions</span>
                      </th>
                    </tr>
                  </thead>
                  <tbody>
                    {people.map((person) => (
                      <PersonRow
                        key={person.id}
                        person={person}
                        sees={seenBy(person)}
                        onOpen={(kind) => setOpen({ kind, person })}
                        onRole={(role) =>
                          changeNow(
                            person,
                            { role },
                            `${person.name} is now an ${ROLE_NAMES[role].toLowerCase()}.`,
                          )
                        }
                        onReactivate={() =>
                          changeNow(
                            person,
                            { is_active: true },
                            `${person.name} can sign in again.`,
                          )
                        }
                      />
                    ))}
                  </tbody>
                </table>
              </div>
            </Card>
            <Totals people={people} />
          </>
        )}
      </Loaded>
      {open?.kind === "add" && <AddUserDialog onClose={close} onAdded={mutate} />}
      {open?.kind === "name" && (
        <NameDialog
          person={open.person}
          onClose={close}
          onSave={(name) => change(open.person, { name }, "Name saved.")}
        />
      )}
      {open?.kind === "reset" && (
        <ResetPasswordDialog person={open.person} onClose={close} onReset={mutate} />
      )}
      {open?.kind === "deactivate" && (
        <ConfirmDialog
          title={`Deactivate ${open.person.name}?`}
          confirmLabel="Deactivate"
          onClose={close}
          onConfirm={() =>
            change(open.person, { is_active: false }, `${open.person.name} can't sign in any more.`)
          }
        >
          <p>
            They&apos;re signed out everywhere and can&apos;t sign in. Their dashboards and
            conversations are kept, and you can reactivate them later.
          </p>
        </ConfirmDialog>
      )}
    </Page>
  );
}

/** Return a way to say how many of the tables someone sees. */
function useSeenBy(): (person: User) => string {
  const { data: explorers } = useAccess();
  const { data: tables } = useTables();
  return ({ id, role }) => {
    if (role !== "explorer") return "All";
    const given = explorers?.find((explorer) => explorer.id === id)?.table_ids;
    if (!given || !tables) return "—"; // still being read, or they can't sign in
    const seen = tables.filter((table) => table.visibility === "all" || given.includes(table.id));
    return `${seen.length} of ${tables.length}`;
  };
}

type PersonRowProps = {
  person: User;
  /** How many tables they see, in words. */
  sees: string;
  onOpen: (kind: "name" | "reset" | "deactivate") => void;
  onRole: (role: GivenRole) => void;
  onReactivate: () => void;
};

function PersonRow({ person, sees, onOpen, onRole, onReactivate }: PersonRowProps) {
  const isSuperuser = person.role === "superuser";
  return (
    <tr>
      <th scope="row">
        <span className="flex items-center gap-[10px] py-xs">
          <Avatar name={person.name} />
          <span>
            <span className="block font-medium">{person.name}</span>
            <span className="block text-caption text-on-surface-subtle">{person.email}</span>
          </span>
        </span>
      </th>
      <td>
        {isSuperuser ? (
          <span className="inline-flex items-center gap-sm">
            <Icon name="access" className="text-on-surface-muted" />
            Superuser
          </span>
        ) : (
          <select
            aria-label={`Role for ${person.name}`}
            value={person.role}
            onChange={(event) => onRole(event.target.value as GivenRole)}
            className="rounded-sm border border-control-border bg-surface-inset px-md py-xs"
          >
            <option value="admin">Admin</option>
            <option value="explorer">Explorer</option>
          </select>
        )}
      </td>
      <td>
        <Status person={person} />
      </td>
      <td className="figure text-on-surface-muted">{sees}</td>
      <td className="figure text-on-surface-subtle">
        {person.last_login_at ? formatWhen(person.last_login_at) : "Never"}
      </td>
      <td>
        <span className="flex justify-end gap-xxs">
          <Button variant="ghost" size="small" onClick={() => onOpen("name")}>
            Change name
          </Button>
          {!isSuperuser && person.is_active && (
            <>
              <Button variant="ghost" size="small" onClick={() => onOpen("reset")}>
                Reset password
              </Button>
              <Button variant="ghost" size="small" onClick={() => onOpen("deactivate")}>
                Deactivate
              </Button>
            </>
          )}
          {!person.is_active && (
            <Button variant="ghost" size="small" onClick={onReactivate}>
              Reactivate
            </Button>
          )}
        </span>
      </td>
    </tr>
  );
}

function Status({ person }: { person: User }) {
  const [mark, words]: [string, string] = !person.is_active
    ? ["h-px bg-on-surface-subtle", "Deactivated"]
    : person.must_change_password
      ? ["h-[7px] rounded-sm border-[1.5px] border-warning", "Must choose a password"]
      : ["h-[7px] rounded-sm bg-good", "Active"];
  return (
    <span className="inline-flex items-center gap-[7px] text-on-surface-muted">
      <span aria-hidden="true" className={`w-[7px] ${mark}`} />
      {words}
    </span>
  );
}

function Totals({ people }: { people: User[] }): ReactNode {
  const count = (role: User["role"]) => people.filter((person) => person.role === role).length;
  return (
    <p className="flex flex-wrap gap-section-gap text-caption text-on-surface-subtle">
      <span>{countOf(count("superuser"), "superuser")}</span>
      <span>{countOf(count("admin"), "admin")}</span>
      <span>{countOf(count("explorer"), "explorer")}</span>
    </p>
  );
}

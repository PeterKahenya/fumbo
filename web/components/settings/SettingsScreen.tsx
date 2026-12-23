"use client";

import { useState, type ReactNode } from "react";
import { Page } from "@/components/shell/Page";
import { Button } from "@/components/ui/Button";
import { Switch } from "@/components/ui/fields";
import { Icon, type IconName } from "@/components/ui/Icon";
import { Loaded, Problem } from "@/components/ui/states";
import { changeSettings } from "@/lib/api/settings";
import { useAction } from "@/lib/hooks/useAction";
import { useSettings } from "@/lib/hooks/useSettings";
import { useSession } from "@/lib/providers/AppProviders";
import { showToast } from "@/lib/stores/ui-store";
import type { Settings, SettingsChange } from "@/lib/types/settings";
import { formatDate } from "@/lib/utils/format";
import {
  ApprovalTimeout,
  EmailSwitches,
  HomeDashboard,
  NewTableVisibility,
  WatchInterval,
} from "./SettingsControls";

export function SettingsScreen() {
  const { data, error, mutate } = useSettings();
  return (
    <Page
      crumbs={[{ label: "Settings" }]}
      title="Settings"
      subtitle={`These apply to everyone.${lastChange(data)}`}
    >
      <Loaded data={data} error={error} onRetry={mutate}>
        {(settings) => (
          <SettingsForm saved={settings} onSaved={(now) => mutate(now, { revalidate: false })} />
        )}
      </Loaded>
    </Page>
  );
}

function lastChange(settings: Settings | undefined): string {
  if (!settings?.updated_by) return "";
  return ` Last changed by ${settings.updated_by} on ${formatDate(settings.updated_at)}.`;
}

type SettingsFormProps = { saved: Settings; onSaved: (settings: Settings) => unknown };

function SettingsForm({ saved, onSaved }: SettingsFormProps) {
  const isSuperuser = useSession().role === "superuser";
  const [draft, setDraft] = useState<SettingsChange>({});
  const settings = { ...saved, ...draft };
  const changes = Object.fromEntries(
    Object.entries(draft).filter(([name, value]) => saved[name as keyof Settings] !== value),
  ) as SettingsChange;
  const { run, isBusy, problem, clear } = useAction(async () => {
    await onSaved(await changeSettings(changes));
    setDraft({});
    showToast("Settings saved.");
  });
  const controls = {
    settings,
    onChange: (change: SettingsChange) => setDraft((now) => ({ ...now, ...change })),
  };
  return (
    <div className="max-w-form-max-width">
      <Section
        icon="folder"
        title="Watched folder"
        hint="Files dropped here start the tasks that handle them. The folder itself is set when Fumbo is installed."
      >
        <p className="mb-md text-label-md text-on-surface-muted">Look for new files every</p>
        <WatchInterval {...controls} />
      </Section>
      <Section
        icon="clock"
        title="Approval timeout"
        hint="How long a run waits for a decision before treating the change as rejected."
      >
        <ApprovalTimeout {...controls} />
        <p className="mt-md text-caption text-on-surface-subtle">
          Approvals that are open now keep the timeout they started with.
        </p>
      </Section>
      <Section icon="mail" title="Emails to admins" hint="Admins always see these in the app.">
        <EmailSwitches {...controls} />
      </Section>
      <Section
        icon="table"
        title="New data tables"
        hint="Who can see a table when Fumbo creates one."
      >
        <NewTableVisibility {...controls} />
      </Section>
      <Section
        icon="home"
        title="Home"
        hint="The shared dashboard whose figures lead everyone's home page."
      >
        <HomeDashboard {...controls} />
      </Section>
      {isSuperuser && (
        <Section icon="users" title="Sign-up" hint="Only the superuser can change this.">
          <Switch
            label="Let people create their own accounts"
            hint="New accounts start as explorers, who see only the tables open to everyone until access is granted. When off, only you can add people in Users."
            isOn={settings.self_signup_enabled}
            onChange={(isOn) => controls.onChange({ self_signup_enabled: isOn })}
          />
        </Section>
      )}
      {Object.keys(changes).length > 0 && (
        <div className="sticky bottom-xl z-10 flex animate-surface-enter flex-wrap items-center gap-lg rounded-md border border-line-strong bg-surface-panel px-xl py-[10px] shadow-popover">
          <span className="font-medium">Unsaved changes</span>
          {problem ? (
            <Problem error={problem} />
          ) : (
            <span className="text-body-sm text-on-surface-subtle">
              They take effect from the next check, run or email.
            </span>
          )}
          <span className="ml-auto flex gap-md">
            <Button
              variant="ghost"
              onClick={() => {
                setDraft({});
                clear();
              }}
            >
              Discard
            </Button>
            <Button variant="primary" disabled={isBusy} onClick={run}>
              Save settings
            </Button>
          </span>
        </div>
      )}
    </div>
  );
}

type SectionProps = { icon: IconName; title: string; hint: string; children: ReactNode };

function Section({ icon, title, hint, children }: SectionProps) {
  return (
    <section className="grid grid-cols-1 gap-lg border-t border-line py-[20px] first:border-t-0 first:pt-0 md:grid-cols-[1fr_1.4fr] md:gap-2xl">
      <div className="flex gap-lg">
        <Icon name={icon} size={15} className="mt-xs text-on-surface-muted" />
        <div>
          <h2 className="text-title-sm">{title}</h2>
          <p className="mt-xxs text-body-sm text-on-surface-subtle">{hint}</p>
        </div>
      </div>
      <div className="min-w-0">{children}</div>
    </section>
  );
}

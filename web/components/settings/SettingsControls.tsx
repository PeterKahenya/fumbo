import { Choices, SelectField, Switch } from "@/components/ui/fields";
import { useDashboards } from "@/lib/hooks/useDashboards";
import type { Settings, SettingsChange } from "@/lib/types/settings";
import { formatSpan } from "@/lib/utils/format";

type ControlProps = { settings: Settings; onChange: (change: SettingsChange) => void };

const WATCH_SECONDS = [60, 300, 900, 3_600];
const TIMEOUT_MINUTES = [30, 60, 240, 1_440];

/** The usual choices, with the present value among them even when it's another. */
function withPresent(usual: number[], present: number): number[] {
  return usual.includes(present) ? usual : [...usual, present].sort((a, b) => a - b);
}

export function WatchInterval({ settings, onChange }: ControlProps) {
  return (
    <Choices
      label="Look for new files every"
      value={settings.watch_interval_seconds}
      options={withPresent(WATCH_SECONDS, settings.watch_interval_seconds).map((value) => ({
        value,
        label: formatSpan(value),
      }))}
      onChange={(value) => onChange({ watch_interval_seconds: value })}
    />
  );
}

export function ApprovalTimeout({ settings, onChange }: ControlProps) {
  return (
    <Choices
      label="Approval timeout"
      value={settings.approval_timeout_minutes}
      options={withPresent(TIMEOUT_MINUTES, settings.approval_timeout_minutes).map((value) => ({
        value,
        label: formatSpan(value * 60),
      }))}
      onChange={(value) => onChange({ approval_timeout_minutes: value })}
    />
  );
}

const EMAILS = [
  ["email_on_approval_needed", "A run needs approval", "Sent as soon as the run pauses"],
  ["email_on_run_failed", "A run fails", "With the reason and what changed before it stopped"],
  ["email_on_approval_timeout", "An approval times out", "The change was treated as rejected"],
  [
    "email_on_unhandled_file",
    "A new file matches no task",
    "So no file in the watched folder is ignored",
  ],
] as const;

export function EmailSwitches({ settings, onChange }: ControlProps) {
  return (
    <div className="divide-y divide-line">
      {EMAILS.map(([name, label, hint]) => (
        <Switch
          key={name}
          label={label}
          hint={hint}
          isOn={settings[name]}
          onChange={(isOn) => onChange({ [name]: isOn })}
        />
      ))}
    </div>
  );
}

const VISIBILITIES = [
  {
    value: "all",
    label: "Visible to all explorers",
    hint: "As soon as Fumbo creates them",
  },
  {
    value: "granted",
    label: "Hidden until access is granted",
    hint: "You choose who sees each one",
  },
] as const;

export function NewTableVisibility({ settings, onChange }: ControlProps) {
  return (
    <Choices
      label="New data tables"
      look="cards"
      options={VISIBILITIES}
      value={settings.new_table_visibility}
      onChange={(value) => onChange({ new_table_visibility: value })}
    />
  );
}

/** Which dashboard's figures everyone meets first. Only shared ones are there for everyone. */
export function HomeDashboard({ settings, onChange }: ControlProps) {
  const { data } = useDashboards();
  const shared = data?.filter(({ scope }) => scope === "shared") ?? [];
  return (
    <SelectField
      label="Dashboard on Home"
      value={settings.home_dashboard_id ?? ""}
      onChange={(event) => onChange({ home_dashboard_id: event.target.value || null })}
      hint={data && !shared.length ? "Share a dashboard first, then choose it here." : undefined}
    >
      <option value="">None</option>
      {shared.map(({ id, title }) => (
        <option key={id} value={id}>
          {title}
        </option>
      ))}
    </SelectField>
  );
}

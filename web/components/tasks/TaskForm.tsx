"use client";

import { useId, useState, type FormEvent, type ReactNode } from "react";
import { Button } from "@/components/ui/Button";
import { Choices, SelectField, TextArea, TextField } from "@/components/ui/fields";
import { Icon } from "@/components/ui/Icon";
import { Problem } from "@/components/ui/states";
import { useAction } from "@/lib/hooks/useAction";
import { useSettings } from "@/lib/hooks/useSettings";
import type { Settings } from "@/lib/types/settings";
import type { TaskSource } from "@/lib/types/tasks";
import { ordinal, WEEKDAYS } from "@/lib/utils/schedule";
import { problemsOf, type TaskValues } from "@/lib/utils/task-values";
import { describeTask } from "@/lib/utils/task-words";
import { FilePicker } from "./FilePicker";

type TaskFormProps = {
  initial: TaskValues;
  /** What the button that sends it says. */
  submitLabel: string;
  /** Sends it. What is refused is shown at its field, or above the buttons. */
  onSubmit: (values: TaskValues) => Promise<unknown>;
  onCancel: () => void;
  /** The settings to describe it with, where they aren't saved yet. */
  settings?: Settings;
};

const SOURCES = [
  { value: "web_page", label: "A web page", hint: "Read at a public web address" },
  { value: "file", label: "A file", hint: "Upload one document or spreadsheet" },
  { value: "watched", label: "Files that arrive", hint: "New files in the watched folder" },
] as const;

const ONCE = { value: "one_off", label: "Once, right away" } as const;
const SCHEDULED = { value: "recurring", label: "On a schedule" } as const;
const ON_ARRIVAL = { value: "file_arrival", label: "When a file arrives" } as const;

const REPEATS = [
  { value: "daily", label: "Daily" },
  { value: "weekly", label: "Weekly" },
  { value: "monthly", label: "Monthly" },
] as const;
const WEEK = [1, 2, 3, 4, 5, 6, 0]; // from Monday
const LAST_SAFE_DAY = 28; // every month has it

const SUGGESTIONS = [
  "Use the mean rate when buying and selling rates are both given",
  "Skip the commentary pages",
  "Store rates as percentages",
  "Only read tables, never charts",
];

/** Everything a task needs, in four parts, with what it comes to in plain words beside it. */
export function TaskForm({ initial, submitLabel, onSubmit, onCancel, settings }: TaskFormProps) {
  const [values, setValues] = useState(initial);
  const [missing, setMissing] = useState<Readonly<Record<string, string>>>({});
  const [isUploading, setIsUploading] = useState(false);
  const { run, isBusy, problem } = useAction(onSubmit);
  const { data: saved } = useSettings();
  const errors = { ...problem?.fields, ...missing };

  const set = (change: Partial<TaskValues>) => setValues((now) => ({ ...now, ...change }));

  function setSource(source: TaskSource): void {
    if (source === "watched") return set({ source, trigger: "file_arrival" });
    const trigger = source === "file" ? "one_off" : "recurring";
    set({ source, trigger });
  }

  async function submit(event: FormEvent): Promise<void> {
    event.preventDefault();
    const problems = problemsOf(values);
    setMissing(problems);
    if (!Object.keys(problems).length) await run(values);
  }

  return (
    <form
      noValidate
      onSubmit={submit}
      className="grid grid-cols-1 items-start gap-2xl xl:grid-cols-[minmax(0,720px)_minmax(280px,360px)]"
    >
      <div className="flex flex-col gap-lg">
        <Part number="01" title="Name it" hint="So people know what it reads.">
          <TextField
            label="Name"
            placeholder="CBK weekly bulletin"
            value={values.name}
            error={errors.name}
            onChange={(event) => set({ name: event.target.value })}
          />
          <TextField
            label="Description (optional)"
            value={values.description}
            error={errors.description}
            onChange={(event) => set({ description: event.target.value })}
          />
        </Part>
        <Part number="02" title="What should it read?" hint="One source per task.">
          <Choices
            label="What should it read?"
            look="cards"
            options={SOURCES}
            value={values.source}
            onChange={setSource}
          />
          {values.source === "web_page" && (
            <TextField
              label="Web address"
              type="url"
              placeholder="https://"
              hint="Fumbo opens the page on the first run. If it can't, the run fails and says why."
              value={values.url}
              error={errors.source_url}
              onChange={(event) => set({ url: event.target.value })}
            />
          )}
          {values.source === "file" && (
            <FilePicker
              name={values.upload?.name ?? values.keptFile}
              error={errors.upload_id ?? errors.source_path}
              onUploading={setIsUploading}
              onUploaded={(upload) => set({ upload })}
            />
          )}
          {values.source === "watched" && (
            <TextField
              label="Which files"
              placeholder="cbk/*.pdf"
              hint="A folder, a file name, or a pattern where * stands for anything. Only files that arrive from now on start runs."
              value={values.pattern}
              error={errors.watch_pattern}
              onChange={(event) => set({ pattern: event.target.value })}
            />
          )}
        </Part>
        <Part
          number="03"
          title="When should it run?"
          hint="Recurring runs never overlap: a new one waits for the last to finish."
        >
          <Choices
            label="When should it run?"
            options={values.source === "watched" ? [ON_ARRIVAL] : [ONCE, SCHEDULED]}
            value={values.trigger}
            onChange={(trigger) => set({ trigger })}
          />
          {values.trigger === "recurring" && (
            <ScheduleFields values={values} error={errors.cron} onChange={set} />
          )}
        </Part>
        <Part
          number="04"
          title="Anything Fumbo should know?"
          hint="Optional. Write it as you would to a colleague."
        >
          <TextArea
            label="Instructions for Fumbo"
            value={values.instructions}
            error={errors.special_instructions}
            onChange={(event) => set({ instructions: event.target.value })}
          />
          <div className="flex flex-wrap gap-sm">
            {SUGGESTIONS.map((suggestion) => (
              <Button
                key={suggestion}
                size="small"
                icon="plus"
                onClick={() =>
                  set({
                    instructions: `${values.instructions.trimEnd()} ${suggestion}.`.trimStart(),
                  })
                }
              >
                {suggestion}
              </Button>
            ))}
          </div>
        </Part>
      </div>
      <InPlainWords values={values} settings={settings ?? saved}>
        {problem && !Object.keys(problem.fields).length && <Problem error={problem} />}
        <div className="flex justify-end gap-md">
          <Button onClick={onCancel}>Cancel</Button>
          <Button type="submit" variant="primary" disabled={isBusy || isUploading}>
            {submitLabel}
          </Button>
        </div>
      </InPlainWords>
    </form>
  );
}

type PartProps = { number: string; title: string; hint: string; children: ReactNode };

function Part({ number, title, hint, children }: PartProps) {
  return (
    <section className="rounded-md border border-line bg-surface-card p-card-padding">
      <header className="mb-lg flex gap-lg">
        <span aria-hidden="true" className="figure pt-xxs text-figure-sm text-on-surface-subtle">
          {number}
        </span>
        <div>
          <h2 className="text-title-sm">{title}</h2>
          <p className="text-caption text-on-surface-subtle">{hint}</p>
        </div>
      </header>
      <div className="flex flex-col gap-lg">{children}</div>
    </section>
  );
}

type ScheduleFieldsProps = {
  values: TaskValues;
  error?: string;
  onChange: (change: Partial<TaskValues>) => void;
};

function ScheduleFields({ values, error, onChange }: ScheduleFieldsProps) {
  const errorId = useId();
  if (values.keptCron) {
    return (
      <div className="flex flex-wrap items-center gap-lg text-body-sm text-on-surface-muted">
        <span>This task has a schedule of its own, which can&apos;t be shown here.</span>
        <Button size="small" onClick={() => onChange({ keptCron: null })}>
          Choose another
        </Button>
      </div>
    );
  }
  const { days, repeat, time, dayOfMonth } = values;
  // One that was set to a later day elsewhere keeps it.
  const monthDays = Array.from(
    { length: Math.max(LAST_SAFE_DAY, dayOfMonth) },
    (_, day) => day + 1,
  );
  return (
    <>
      <Choices
        label="Repeat"
        options={REPEATS}
        value={repeat}
        onChange={(choice) => onChange({ repeat: choice })}
      />
      <div className="grid grid-cols-[140px_1fr] items-start gap-lg">
        <TextField
          label="At"
          type="time"
          required
          hint="Nairobi time (EAT)"
          value={time}
          onChange={(event) => event.target.value && onChange({ time: event.target.value })}
        />
        {repeat === "monthly" && (
          <SelectField
            label="Day of the month"
            value={dayOfMonth}
            onChange={(event) => onChange({ dayOfMonth: Number(event.target.value) })}
          >
            {monthDays.map((day) => (
              <option key={day} value={day}>
                {ordinal(day)}
              </option>
            ))}
          </SelectField>
        )}
        {repeat === "weekly" && (
          <fieldset
            aria-describedby={error ? errorId : undefined}
            className="flex min-w-0 flex-col gap-sm"
          >
            <legend className="mb-sm text-label-md text-on-surface-muted">On</legend>
            <div className="flex flex-wrap gap-xs">
              {WEEK.map((day) => (
                <Weekday
                  key={day}
                  day={day}
                  isOn={days.includes(day)}
                  onChange={(isOn) =>
                    onChange({
                      days: isOn ? [...days, day] : days.filter((other) => other !== day),
                    })
                  }
                />
              ))}
            </div>
          </fieldset>
        )}
      </div>
      {error && (
        <p id={errorId} className="text-caption text-critical-text">
          {error}
        </p>
      )}
    </>
  );
}

type WeekdayProps = { day: number; isOn: boolean; onChange: (isOn: boolean) => void };

function Weekday({ day, isOn, onChange }: WeekdayProps) {
  const name = WEEKDAYS[day]!;
  return (
    <label
      className={`grid h-input-height w-[46px] cursor-pointer place-items-center rounded-sm border text-body-sm transition-colors has-focus-visible:outline-2 has-focus-visible:outline-accent ${isOn ? "border-primary bg-primary text-on-primary" : "border-line text-on-surface-muted hover:text-on-surface"}`}
    >
      <input
        type="checkbox"
        aria-label={name}
        className="sr-only"
        checked={isOn}
        onChange={(event) => onChange(event.target.checked)}
      />
      <span aria-hidden="true">{name.slice(0, 3)}</span>
    </label>
  );
}

type InPlainWordsProps = {
  values: TaskValues;
  settings: Settings | undefined;
  children: ReactNode;
};

function InPlainWords({ values, settings, children }: InPlainWordsProps) {
  const [now] = useState(() => new Date());
  const words = settings && describeTask(values, settings, now);
  return (
    <aside
      aria-label="In plain words"
      className="flex flex-col gap-lg rounded-md border border-line bg-surface-card p-card-padding xl:sticky xl:top-xl"
    >
      <p aria-hidden="true" className="figure text-eyebrow text-on-surface-subtle uppercase">
        In plain words
      </p>
      <p className="text-body-md">{words?.lead}</p>
      <ul className="flex flex-col gap-md border-t border-line pt-lg text-body-sm text-on-surface-muted">
        {words?.notes.map((note) => (
          <li key={note} className="flex gap-md">
            <Icon name="info" className="mt-xxs text-on-surface-subtle" />
            {note}
          </li>
        ))}
      </ul>
      {children}
    </aside>
  );
}

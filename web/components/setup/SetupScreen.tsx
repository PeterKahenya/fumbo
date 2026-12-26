"use client";

import { useState, type ReactNode } from "react";
import {
  ApprovalTimeout,
  EmailSwitches,
  NewTableVisibility,
  WatchInterval,
} from "@/components/settings/SettingsControls";
import { TaskForm } from "@/components/tasks/TaskForm";
import { Button, IconButton } from "@/components/ui/Button";
import { Icon, type IconName } from "@/components/ui/Icon";
import { Logo } from "@/components/ui/Logo";
import { Problem } from "@/components/ui/states";
import { ThemeToggle } from "@/components/ui/ThemeToggle";
import { changeSettings, completeSetup } from "@/lib/api/settings";
import { createTask } from "@/lib/api/tasks";
import { useAction } from "@/lib/hooks/useAction";
import { useSession } from "@/lib/providers/AppProviders";
import type { Settings, SettingsChange } from "@/lib/types/settings";
import type { TaskSource } from "@/lib/types/tasks";
import { countOf, formatSpan } from "@/lib/utils/format";
import { goTo } from "@/lib/utils/navigate";
import { emptyTask, toNewTask, type TaskValues } from "@/lib/utils/task-values";

const STEPS = ["Watched files and approvals", "Emails and visibility", "First tasks", "Done"];
const STARTS: { source: TaskSource; icon: IconName; label: string; hint: string }[] = [
  {
    source: "web_page",
    icon: "web-page",
    label: "A web page",
    hint: "Read on a schedule, or once",
  },
  { source: "file", icon: "file", label: "A file", hint: "Upload one and read it now" },
  { source: "watched", icon: "folder", label: "Files that arrive", hint: "In the watched folder" },
];

/**
 * The first admin's way in. Nothing is saved before the last step.
 *
 * Tasks are created one by one at the end, and each leaves the list as it's created, so
 * that trying again after a refusal doesn't create any twice.
 */
export function SetupScreen({ settings: saved }: { settings: Settings }) {
  const user = useSession();
  const [step, setStep] = useState(0);
  const [settings, setSettings] = useState(saved);
  const [tasks, setTasks] = useState<TaskValues[]>([]);
  const [created, setCreated] = useState(0);
  const change = (values: SettingsChange) => setSettings((now) => ({ ...now, ...values }));
  const finish = useAction(async () => {
    await changeSettings(chosenIn(settings));
    for (const task of tasks) {
      await createTask(toNewTask(task));
      setTasks((left) => left.filter((other) => other !== task));
      setCreated((count) => count + 1);
    }
    await completeSetup();
    setStep(3);
  });

  return (
    <div className="mx-auto flex w-full max-w-[1120px] flex-col gap-2xl px-page-padding-x py-3xl">
      <header className="flex flex-wrap items-center justify-between gap-lg text-body-sm text-on-surface-subtle">
        <Logo className="h-[20px]" />
        <div className="flex items-center gap-md">
          <span>First-time setup · signed in as {user.name}</span>
          <ThemeToggle />
        </div>
      </header>
      <div>
        <h1 className="text-headline-display">Let&apos;s get Fumbo ready</h1>
        <p className="mt-xs text-on-surface-subtle">
          Four short steps. Nothing runs until you finish.
        </p>
      </div>
      <Steps current={step} />
      <main className="flex min-w-0 flex-col gap-xl">
        {step === 0 && (
          <Panel>
            <Question title="Look for new files every" hint="In the watched folder.">
              <WatchInterval settings={settings} onChange={change} />
            </Question>
            <Question
              title="Approval timeout"
              hint="How long a run waits for a decision before treating the change as rejected."
            >
              <ApprovalTimeout settings={settings} onChange={change} />
            </Question>
          </Panel>
        )}
        {step === 1 && (
          <Panel>
            <Question title="Emails to admins" hint="Admins always see these in the app.">
              <EmailSwitches settings={settings} onChange={change} />
            </Question>
            <Question title="New data tables" hint="Who can see a table when Fumbo creates one.">
              <NewTableVisibility settings={settings} onChange={change} />
            </Question>
          </Panel>
        )}
        {step === 2 && (
          <FirstTasks
            settings={settings}
            tasks={tasks}
            onAdd={(task) => setTasks((now) => [...now, task])}
            onRemove={(task) => setTasks((now) => now.filter((other) => other !== task))}
          >
            <Problem error={finish.problem} />
            <div className="flex justify-end gap-md">
              <Button onClick={() => setStep(1)}>Back</Button>
              <Button variant="primary" disabled={finish.isBusy} onClick={finish.run}>
                {tasks.length ? "Finish setup" : "Skip and finish"}
              </Button>
            </div>
          </FirstTasks>
        )}
        {step === 3 && <Done settings={settings} created={created} />}
        {step < 2 && (
          <div className="flex justify-end gap-md">
            {step > 0 && <Button onClick={() => setStep(step - 1)}>Back</Button>}
            <Button variant="primary" onClick={() => setStep(step + 1)}>
              Next
            </Button>
          </div>
        )}
      </main>
    </div>
  );
}

const chosenIn = (settings: Settings): SettingsChange => ({
  watch_interval_seconds: settings.watch_interval_seconds,
  approval_timeout_minutes: settings.approval_timeout_minutes,
  email_on_approval_needed: settings.email_on_approval_needed,
  email_on_run_failed: settings.email_on_run_failed,
  email_on_approval_timeout: settings.email_on_approval_timeout,
  email_on_unhandled_file: settings.email_on_unhandled_file,
  new_table_visibility: settings.new_table_visibility,
});

function Steps({ current }: { current: number }) {
  return (
    <ol aria-label="Steps" className="grid grid-cols-2 gap-md md:grid-cols-4">
      {STEPS.map((name, index) => (
        <li
          key={name}
          aria-current={index === current ? "step" : undefined}
          className={`border-t-2 pt-md text-body-sm ${index <= current ? "border-accent" : "border-line text-on-surface-subtle"}`}
        >
          <span className="figure mr-md text-figure-sm text-on-surface-subtle">{index + 1}</span>
          {name}
        </li>
      ))}
    </ol>
  );
}

function Panel({ children }: { children: ReactNode }) {
  return (
    <div className="flex max-w-form-max-width flex-col divide-y divide-line rounded-md border border-line bg-surface-card px-xl">
      {children}
    </div>
  );
}

function Question({ title, hint, children }: { title: string; hint: string; children: ReactNode }) {
  return (
    <section className="flex flex-col gap-lg py-xl">
      <div>
        <h2 className="text-title-sm">{title}</h2>
        <p className="text-body-sm text-on-surface-subtle">{hint}</p>
      </div>
      {children}
    </section>
  );
}

type FirstTasksProps = {
  settings: Settings;
  tasks: TaskValues[];
  onAdd: (task: TaskValues) => void;
  onRemove: (task: TaskValues) => void;
  children: ReactNode;
};

function FirstTasks({ settings, tasks, onAdd, onRemove, children }: FirstTasksProps) {
  const [source, setSource] = useState<TaskSource | null>(null);
  if (source) {
    const trigger = { web_page: "recurring", file: "one_off", watched: "file_arrival" } as const;
    return (
      <TaskForm
        initial={{ ...emptyTask, source, trigger: trigger[source] }}
        submitLabel="Add task"
        settings={settings}
        onCancel={() => setSource(null)}
        onSubmit={async (task) => {
          onAdd(task);
          setSource(null);
        }}
      />
    );
  }
  return (
    <>
      <div>
        <h2 className="text-headline-md">What should Fumbo read first?</h2>
        <p className="text-body-sm text-on-surface-subtle">
          Optional. You can add tasks at any time.
        </p>
      </div>
      <div className="grid grid-cols-1 gap-md md:grid-cols-3">
        {STARTS.map(({ source: start, icon, label, hint }) => (
          <button
            key={start}
            type="button"
            onClick={() => setSource(start)}
            className="flex flex-col items-start gap-xs rounded-md border border-line bg-surface-card p-xl text-left transition-colors hover:border-line-strong hover:bg-surface-card-hover"
          >
            <Icon name={icon} size={15} className="mb-md text-on-surface-muted" />
            <span className="font-medium">{label}</span>
            <span className="text-caption text-on-surface-subtle">{hint}</span>
          </button>
        ))}
      </div>
      {tasks.length > 0 && (
        <div className="rounded-md border border-line bg-surface-card">
          <h3 id="tasks-to-create" className="border-b border-line px-xl py-lg text-title-sm">
            Tasks to create
          </h3>
          <ul aria-labelledby="tasks-to-create" className="divide-y divide-line">
            {tasks.map((task, index) => (
              <li key={index} className="flex items-center gap-lg px-xl py-md text-body-sm">
                <span className="min-w-0 flex-1 truncate">{task.name}</span>
                <IconButton
                  icon="close"
                  label={`Remove ${task.name}`}
                  onClick={() => onRemove(task)}
                />
              </li>
            ))}
          </ul>
        </div>
      )}
      {children}
    </>
  );
}

function Done({ settings, created }: { settings: Settings; created: number }) {
  const facts = [
    `It looks for new files every ${formatSpan(settings.watch_interval_seconds)}.`,
    `Changes wait ${formatSpan(settings.approval_timeout_minutes * 60)} for an admin, then count as rejected.`,
    settings.new_table_visibility === "all"
      ? "Explorers see new tables straight away."
      : "New tables stay hidden from explorers until access is granted.",
    created ? `${countOf(created, "task")} created.` : "No tasks yet. Add the first one in Tasks.",
  ];
  return (
    <div className="flex max-w-form-max-width animate-surface-enter flex-col items-start gap-lg rounded-md border border-line bg-surface-card p-2xl">
      <span className="grid size-[34px] place-items-center rounded-full bg-accent-tint text-accent">
        <Icon name="check" size={15} />
      </span>
      <h2 className="text-headline-md">Fumbo is set up</h2>
      <ul className="flex flex-col gap-sm text-body-sm text-on-surface-muted">
        {facts.map((fact) => (
          <li key={fact}>{fact}</li>
        ))}
      </ul>
      <Button variant="primary" onClick={() => goTo("/")}>
        Go to Fumbo
      </Button>
    </div>
  );
}

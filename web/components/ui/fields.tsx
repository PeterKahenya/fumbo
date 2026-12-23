"use client";

import {
  useId,
  type InputHTMLAttributes,
  type ReactNode,
  type SelectHTMLAttributes,
  type TextareaHTMLAttributes,
} from "react";

type FieldProps = {
  label: string;
  hint?: ReactNode;
  /** What to fix. */
  error?: string;
};

type Described = { id: string; "aria-describedby"?: string; "aria-invalid"?: true };

const CONTROL =
  "w-full rounded-sm border bg-surface-inset px-[10px] text-body-sm text-on-surface placeholder:text-on-surface-subtle disabled:opacity-40";
const borderOf = (error?: string) => (error ? "border-critical" : "border-control-border");

/** A label above a control, with a hint and what to fix below it. */
function Field({
  label,
  hint,
  error,
  children,
}: FieldProps & { children: (props: Described) => ReactNode }) {
  const id = useId();
  const notes = [error && `${id}-error`, hint && `${id}-hint`].filter(Boolean).join(" ");
  return (
    <div className="flex min-w-0 flex-col gap-sm">
      <label htmlFor={id} className="text-label-md text-on-surface-muted">
        {label}
      </label>
      {children({
        id,
        ...(notes ? { "aria-describedby": notes } : {}),
        ...(error ? { "aria-invalid": true } : {}),
      })}
      {error && (
        <p id={`${id}-error`} className="text-caption text-critical-text">
          {error}
        </p>
      )}
      {hint && (
        <div id={`${id}-hint`} className="text-caption text-on-surface-subtle">
          {hint}
        </div>
      )}
    </div>
  );
}

type TextFieldProps = FieldProps & InputHTMLAttributes<HTMLInputElement>;

export function TextField({ label, hint, error, className = "", ...rest }: TextFieldProps) {
  return (
    <Field label={label} hint={hint} error={error}>
      {(described) => (
        <input
          className={`h-input-height ${CONTROL} ${borderOf(error)} ${className}`}
          {...described}
          {...rest}
        />
      )}
    </Field>
  );
}

type TextAreaProps = FieldProps & TextareaHTMLAttributes<HTMLTextAreaElement>;

export function TextArea({ label, hint, error, ...rest }: TextAreaProps) {
  return (
    <Field label={label} hint={hint} error={error}>
      {(described) => (
        <textarea
          rows={4}
          className={`py-md ${CONTROL} ${borderOf(error)}`}
          {...described}
          {...rest}
        />
      )}
    </Field>
  );
}

type SelectFieldProps = FieldProps & SelectHTMLAttributes<HTMLSelectElement>;

export function SelectField({ label, hint, error, children, ...rest }: SelectFieldProps) {
  return (
    <Field label={label} hint={hint} error={error}>
      {(described) => (
        <select className={`h-input-height ${CONTROL} ${borderOf(error)}`} {...described} {...rest}>
          {children}
        </select>
      )}
    </Field>
  );
}

type SwitchProps = {
  label: string;
  hint?: string;
  isOn: boolean;
  onChange: (isOn: boolean) => void;
};

/** The switch by itself, for where its name is already in sight. */
export function Toggle({ label, isOn, onChange }: Omit<SwitchProps, "hint">) {
  return (
    <button
      type="button"
      role="switch"
      aria-checked={isOn}
      aria-label={label}
      onClick={() => onChange(!isOn)}
      className={`flex h-[20px] w-[34px] shrink-0 rounded-full p-xxs transition-colors duration-150 ${isOn ? "bg-accent" : "bg-control-off"}`}
    >
      <span
        className={`size-[16px] rounded-full bg-surface transition-transform duration-150 ${isOn ? "translate-x-[14px]" : ""}`}
      />
    </button>
  );
}

/** A setting that is on or off, with its name to the left. */
export function Switch({ label, hint, isOn, onChange }: SwitchProps) {
  return (
    <div className="flex items-start justify-between gap-xl py-[10px]">
      <div className="min-w-0">
        <div className="text-body-sm">{label}</div>
        {hint && <div className="text-caption text-on-surface-subtle">{hint}</div>}
      </div>
      <Toggle label={label} isOn={isOn} onChange={onChange} />
    </div>
  );
}

type Option<T extends string | number> = { value: T; label: string; hint?: string };

type ChoicesProps<T extends string | number> = {
  /** What is being chosen, for screen readers. */
  label: string;
  options: readonly Option<T>[];
  value: T | null;
  onChange: (value: T) => void;
  /** Small buttons in a row, or cards with a hint each. */
  look?: "buttons" | "cards";
};

const CHOICE = "cursor-pointer has-focus-visible:outline-2 has-focus-visible:outline-accent";

/** One of a few options, all in sight. */
export function Choices<T extends string | number>({
  label,
  options,
  value,
  onChange,
  look = "buttons",
}: ChoicesProps<T>) {
  const name = useId();
  return (
    <div
      role="radiogroup"
      aria-label={label}
      className={
        look === "cards"
          ? "grid grid-cols-[repeat(auto-fit,minmax(200px,1fr))] gap-md"
          : "flex flex-wrap gap-sm"
      }
    >
      {options.map((option) => {
        const isChosen = option.value === value;
        const colours =
          look === "cards"
            ? `p-lg rounded-md ${isChosen ? "border-accent bg-accent-tint" : "border-line bg-surface-card hover:bg-surface-card-hover"}`
            : `inline-flex h-control-height items-center px-lg text-body-sm rounded-sm ${isChosen ? "border-primary bg-primary text-on-primary" : "border-line bg-surface-card text-on-surface-muted hover:text-on-surface"}`;
        return (
          <label key={option.value} className={`border transition-colors ${CHOICE} ${colours}`}>
            <input
              type="radio"
              name={name}
              className="sr-only"
              checked={isChosen}
              onChange={() => onChange(option.value)}
            />
            <span className={look === "cards" ? "block font-medium" : ""}>{option.label}</span>
            {option.hint && (
              <span
                className={`block text-caption ${isChosen ? "text-on-surface-muted" : "text-on-surface-subtle"}`}
              >
                {option.hint}
              </span>
            )}
          </label>
        );
      })}
    </div>
  );
}

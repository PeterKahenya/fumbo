import Link from "next/link";
import type { ButtonHTMLAttributes, ComponentProps, ReactNode } from "react";
import { Icon, type IconName } from "./Icon";

type Look = {
  variant?: "primary" | "secondary" | "ghost" | "accent" | "danger";
  size?: "normal" | "small";
  icon?: IconName;
};

const VARIANTS = {
  primary: "bg-primary text-on-primary font-medium hover:bg-primary-hover",
  secondary: "bg-surface-card text-on-surface border border-line hover:bg-surface-control-hover",
  // On a light page the card colour is white, which would show nothing on a white card.
  ghost:
    "text-on-surface-muted hover:bg-surface-card hover:text-on-surface light:hover:bg-surface-control-hover",
  accent: "bg-accent text-on-accent font-medium",
  danger: "bg-critical-strong text-on-critical font-medium",
};
const SIZES = {
  normal: "h-control-height px-lg text-body-sm gap-[7px]",
  small: "h-[26px] px-[9px] text-caption gap-sm",
};

function classesOf({ variant = "secondary", size = "normal" }: Look, extra = ""): string {
  return `inline-flex shrink-0 items-center justify-center rounded-sm whitespace-nowrap transition-colors duration-150 disabled:pointer-events-none disabled:opacity-40 ${SIZES[size]} ${VARIANTS[variant]} ${extra}`;
}

function Content({ icon, children }: { icon?: IconName; children: ReactNode }) {
  return (
    <>
      {icon && <Icon name={icon} />}
      {children}
    </>
  );
}

type ButtonProps = Look & ButtonHTMLAttributes<HTMLButtonElement>;

export function Button({ variant, size, icon, className, children, ...rest }: ButtonProps) {
  return (
    <button type="button" className={classesOf({ variant, size }, className)} {...rest}>
      <Content icon={icon}>{children}</Content>
    </button>
  );
}

type ButtonLinkProps = Look & ComponentProps<typeof Link>;

/** A link that looks like a button. */
export function ButtonLink({ variant, size, icon, className, children, ...rest }: ButtonLinkProps) {
  return (
    <Link className={classesOf({ variant, size }, className)} {...rest}>
      <Content icon={icon}>{children}</Content>
    </Link>
  );
}

type IconButtonProps = Omit<ButtonHTMLAttributes<HTMLButtonElement>, "children"> & {
  icon: IconName;
  /** What it does, for screen readers and as a tooltip. */
  label: string;
};

/** A button with only an icon to see. */
export function IconButton({ icon, label, className = "", ...rest }: IconButtonProps) {
  return (
    <button
      type="button"
      aria-label={label}
      title={label}
      className={`grid size-[28px] shrink-0 place-items-center rounded-sm text-on-surface-subtle transition-colors duration-150 hover:bg-surface-card hover:text-on-surface light:hover:bg-surface-control-hover disabled:opacity-40 ${className}`}
      {...rest}
    >
      <Icon name={icon} />
    </button>
  );
}

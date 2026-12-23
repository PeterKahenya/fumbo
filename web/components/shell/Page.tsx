import Link from "next/link";
import { Fragment, type ReactNode } from "react";

type Crumb = { label: string; href?: string };

type PageProps = {
  /** The way here, ending with this page. */
  crumbs: Crumb[];
  title: ReactNode;
  subtitle?: ReactNode;
  /** The page's buttons, at the right of the title. */
  actions?: ReactNode;
  children: ReactNode;
};

/** A page inside the app: the header row, the title and the content. */
export function Page({ crumbs, title, subtitle, actions, children }: PageProps) {
  return (
    <div className="flex min-w-0 flex-1 flex-col">
      <header className="flex min-h-[52px] flex-wrap items-center gap-lg border-b border-line-faint px-header-padding-x py-[9px] text-body-sm">
        <nav aria-label="Breadcrumbs" className="flex min-w-0 flex-wrap items-center gap-md">
          {crumbs.map(({ label, href }, index) => (
            <Fragment key={label}>
              {index > 0 && (
                <span aria-hidden="true" className="text-on-surface-subtle">
                  /
                </span>
              )}
              {href ? (
                <Link href={href} className="text-on-surface-subtle hover:text-on-surface">
                  {label}
                </Link>
              ) : (
                <span aria-current="page">{label}</span>
              )}
            </Fragment>
          ))}
        </nav>
      </header>
      <main className="flex min-w-0 flex-col gap-section-gap px-page-padding-x pt-page-padding-top pb-page-padding-bottom">
        <div className="flex flex-wrap items-end justify-between gap-xl">
          <div className="min-w-0">
            <h1 className="text-headline-lg">{title}</h1>
            {subtitle && (
              <div className="mt-xxs text-body-sm text-on-surface-subtle">{subtitle}</div>
            )}
          </div>
          {actions && <div className="flex flex-wrap items-center gap-md">{actions}</div>}
        </div>
        {children}
      </main>
    </div>
  );
}

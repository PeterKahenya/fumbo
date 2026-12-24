import type { ReactNode } from "react";
import { Logo } from "@/components/ui/Logo";
import { ThemeToggle } from "@/components/ui/ThemeToggle";

/** The two halves of the pages before the app: what Fumbo is, and a form. */
export function AuthLayout({ children }: { children: ReactNode }) {
  return (
    <div className="relative flex min-h-dvh flex-wrap">
      <ThemeToggle className="absolute top-lg right-lg" />
      <div className="dot-grid flex min-h-[360px] flex-[1_1_520px] flex-col justify-between border-r border-line-faint px-[48px] py-[40px]">
        <Logo className="h-[22px] self-start" />
        <div className="max-w-[460px] py-3xl">
          <Logo markOnly className="mb-[28px] h-[72px]" />
          <p className="text-headline-display">Data from any source, in tables you can trust.</p>
          <p className="mt-lg text-on-surface-muted">
            Fumbo reads bulletins, spreadsheets and web pages, keeps the figures in order, and asks
            before it changes anything important.
          </p>
        </div>
        <div className="figure text-eyebrow text-on-surface-subtle">FUMBO</div>
      </div>
      <main className="flex flex-[1_1_480px] items-center justify-center px-2xl py-[48px]">
        <div className="w-full max-w-[380px] animate-content-enter">{children}</div>
      </main>
    </div>
  );
}

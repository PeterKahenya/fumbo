"use client";

import { useEffect, useId, useRef, type ReactNode } from "react";
import { IconButton } from "./Button";

type DialogProps = {
  title: string;
  onClose: () => void;
  /** The buttons at the bottom right. */
  actions: ReactNode;
  children: ReactNode;
  width?: "normal" | "wide";
};

/**
 * A window over the page. It's open for as long as it's rendered.
 *
 * The browser's own dialog keeps the keyboard inside it, closes it on Escape, and gives the
 * focus back afterwards.
 */
export function Dialog({ title, onClose, actions, children, width = "normal" }: DialogProps) {
  const ref = useRef<HTMLDialogElement>(null);
  const titleId = useId();
  useEffect(() => {
    const dialog = ref.current;
    dialog?.showModal();
    return () => dialog?.close();
  }, []);
  return (
    <dialog
      ref={ref}
      aria-labelledby={titleId}
      onCancel={(event) => {
        event.preventDefault(); // whoever opened it decides, by not rendering it any more
        onClose();
      }}
      className={`m-auto max-h-[calc(100dvh-48px)] w-[calc(100vw-32px)] animate-surface-enter overflow-hidden rounded-md border border-line-strong bg-surface-panel p-0 text-body-md text-on-surface shadow-dialog backdrop:animate-scrim-enter backdrop:bg-scrim ${width === "wide" ? "max-w-[720px]" : "max-w-[480px]"}`}
    >
      <div className="flex max-h-[calc(100dvh-50px)] flex-col">
        <header className="flex items-center justify-between gap-lg border-b border-line px-xl py-lg">
          <h2 id={titleId} className="text-headline-md">
            {title}
          </h2>
          <IconButton icon="close" label="Close" onClick={onClose} />
        </header>
        <div className="min-h-0 overflow-y-auto p-xl">{children}</div>
        <footer className="flex justify-end gap-md border-t border-line px-xl py-lg">
          {actions}
        </footer>
      </div>
    </dialog>
  );
}

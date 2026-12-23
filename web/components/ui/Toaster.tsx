"use client";

import { useEffect, useState } from "react";
import { useUiStore } from "@/lib/stores/ui-store";
import { Icon } from "./Icon";

const TOAST_MS = 4_000;

/** The place for short messages about what was just done. */
export function Toaster() {
  const { toast, dismissToast } = useUiStore();
  const [isHeld, setIsHeld] = useState(false);
  useEffect(() => {
    if (!toast || isHeld) return;
    const timer = setTimeout(dismissToast, TOAST_MS);
    return () => clearTimeout(timer);
  }, [toast, isHeld, dismissToast]);
  if (!toast) return null;
  return (
    <div
      key={toast.id}
      role="status"
      onMouseEnter={() => setIsHeld(true)}
      onMouseLeave={() => setIsHeld(false)}
      onFocus={() => setIsHeld(true)}
      onBlur={() => setIsHeld(false)}
      className="fixed top-[64px] right-2xl z-50 flex max-w-[420px] animate-surface-enter items-center gap-[10px] rounded-md bg-primary p-lg text-body-sm text-on-primary shadow-popover"
    >
      <Icon name="check" />
      <span>{toast.text}</span>
      <button type="button" aria-label="Dismiss" onClick={dismissToast}>
        <Icon name="close" />
      </button>
    </div>
  );
}

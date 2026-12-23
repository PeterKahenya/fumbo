"use client";

import { useState } from "react";
import { Button } from "@/components/ui/Button";

/** A temporary password, for as long as its dialog is open. */
export function TemporaryPasswordNote({ password }: { password: string }) {
  const [isCopied, setIsCopied] = useState(false);
  return (
    <div className="flex flex-col gap-lg">
      <p className="text-body-sm text-on-surface-muted">
        Give them this temporary password. It&apos;s shown only once; they&apos;ll choose their own
        when they first sign in.
      </p>
      <div className="flex gap-md">
        <span className="figure flex-1 rounded-sm border border-line bg-surface-inset px-lg py-md text-body-md select-all">
          {password}
        </span>
        <Button
          className="h-auto"
          onClick={async () => {
            await navigator.clipboard.writeText(password);
            setIsCopied(true);
          }}
        >
          {isCopied ? "Copied" : "Copy"}
        </Button>
      </div>
    </div>
  );
}

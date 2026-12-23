"use client";

import { useId, useState } from "react";
import { Icon } from "@/components/ui/Icon";
import { Problem } from "@/components/ui/states";
import { uploadFile } from "@/lib/api/files";
import { useAction } from "@/lib/hooks/useAction";

type FilePickerProps = {
  /** The file it has, if any. */
  name: string | null;
  error?: string;
  onUploading: (isUploading: boolean) => void;
  onUploaded: (upload: { id: string; name: string }) => void;
};

/** A place to drop or choose a file, which is uploaded straight away. */
export function FilePicker({ name, error, onUploading, onUploaded }: FilePickerProps) {
  const errorId = useId();
  const [isOver, setIsOver] = useState(false);
  const [sending, setSending] = useState<{ name: string; sent: number } | null>(null);
  const { run, problem } = useAction(async (file: File) => {
    onUploading(true);
    try {
      onUploaded(await uploadFile(file, (sent) => setSending({ name: file.name, sent })));
    } finally {
      setSending(null);
      onUploading(false);
    }
  });

  function choose(files: FileList | null): void {
    const file = files?.[0];
    if (file && !sending) void run(file);
  }

  return (
    <div className="flex flex-col gap-sm">
      <label
        onDragOver={(event) => {
          event.preventDefault();
          setIsOver(true);
        }}
        onDragLeave={() => setIsOver(false)}
        onDrop={(event) => {
          event.preventDefault();
          setIsOver(false);
          choose(event.dataTransfer.files);
        }}
        className={`flex cursor-pointer flex-col items-center gap-xs rounded-md border border-dashed px-xl py-2xl text-center text-body-sm transition-colors has-focus-visible:outline-2 has-focus-visible:outline-accent ${isOver ? "border-accent bg-accent-tint" : error ? "border-critical" : "border-control-border bg-surface-inset"}`}
      >
        <Icon name="upload" size={15} className="text-on-surface-subtle" />
        <span>
          {name
            ? "Drop a file here to replace it, or choose one"
            : "Drop a file here, or choose one"}
        </span>
        <span className="text-caption text-on-surface-subtle">
          PDF, Word, Excel, CSV or a saved web page, up to 200 MB
        </span>
        <input
          type="file"
          className="sr-only"
          aria-describedby={error ? errorId : undefined}
          disabled={!!sending}
          onChange={(event) => {
            choose(event.target.files);
            event.target.value = ""; // so the same file can be chosen again
          }}
        />
      </label>
      {sending ? (
        <Progress label={`Uploading ${sending.name}`} done={sending.sent} />
      ) : (
        name && (
          <p className="flex items-center gap-md text-body-sm">
            <Icon name="document" className="text-on-surface-muted" />
            <span className="min-w-0 break-words">{name}</span>
          </p>
        )
      )}
      {error && (
        <p id={errorId} className="text-caption text-critical-text">
          {error}
        </p>
      )}
      <Problem error={problem} />
    </div>
  );
}

function Progress({ label, done }: { label: string; done: number }) {
  const percent = Math.round(done * 100);
  return (
    <div className="flex flex-col gap-xs text-caption text-on-surface-muted">
      <span className="flex justify-between gap-lg">
        <span className="truncate">{label}</span>
        <span className="figure">{percent}%</span>
      </span>
      <span
        role="progressbar"
        aria-label={label}
        aria-valuemin={0}
        aria-valuemax={100}
        aria-valuenow={percent}
        className="h-xs overflow-hidden rounded-sm bg-line"
      >
        <span className="block h-full bg-accent" style={{ width: `${percent}%` }} />
      </span>
    </div>
  );
}

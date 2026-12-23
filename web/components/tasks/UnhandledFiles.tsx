"use client";

import { Button, ButtonLink } from "@/components/ui/Button";
import { Icon } from "@/components/ui/Icon";
import { ApiError } from "@/lib/api/client";
import { ignoreFile } from "@/lib/api/files";
import { useUnhandledFiles } from "@/lib/hooks/useTasks";
import { showToast } from "@/lib/stores/ui-store";
import { formatBytes, formatWhen } from "@/lib/utils/format";

/** The files in the watched folder that no task handles, each to give a task or to ignore. */
export function UnhandledFiles() {
  const { data: files, mutate } = useUnhandledFiles();

  async function ignore(id: string): Promise<void> {
    try {
      await ignoreFile(id);
      showToast("File ignored.");
    } catch (problem) {
      if (!(problem instanceof ApiError)) throw problem;
      showToast(problem.message);
    }
    await mutate();
  }

  return files?.map((file) => {
    const path = file.watched_path ?? file.name;
    return (
      <section
        key={file.id}
        aria-label="A new file in the watched folder matches no task"
        className="flex flex-wrap items-center gap-lg rounded-md border border-line bg-surface-card px-xl py-lg"
      >
        <Icon name="file" size={15} className="text-warning" />
        <div className="min-w-0 flex-1">
          <p className="font-medium">A new file in the watched folder matches no task</p>
          <p className="text-body-sm text-on-surface-subtle">
            <span className="break-words text-on-surface-muted">{path}</span> ·{" "}
            {formatBytes(file.size_bytes)} · found {formatWhen(file.discovered_at)}
          </p>
        </div>
        <Button variant="ghost" onClick={() => ignore(file.id)}>
          Ignore
        </Button>
        <ButtonLink href={`/tasks/new?pattern=${encodeURIComponent(path)}`}>
          Create a task for it
        </ButtonLink>
      </section>
    );
  });
}

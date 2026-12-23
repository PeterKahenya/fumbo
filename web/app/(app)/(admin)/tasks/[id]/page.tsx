import type { Metadata } from "next";
import { TaskScreen } from "@/components/tasks/TaskScreen";

export const metadata: Metadata = { title: "Task" };

export default async function TaskPage({ params }: PageProps<"/tasks/[id]">) {
  return <TaskScreen id={(await params).id} />;
}

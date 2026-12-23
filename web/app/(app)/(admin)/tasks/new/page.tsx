import type { Metadata } from "next";
import { NewTaskScreen } from "@/components/tasks/NewTaskScreen";

export const metadata: Metadata = { title: "New task" };

export default async function NewTaskPage({ searchParams }: PageProps<"/tasks/new">) {
  const { pattern } = await searchParams;
  return <NewTaskScreen pattern={typeof pattern === "string" ? pattern : undefined} />;
}

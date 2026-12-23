import type { Metadata } from "next";
import { TableScreen } from "@/components/catalogue/TableScreen";

export const metadata: Metadata = { title: "Data table" };

export default async function DataTablePage({ params }: PageProps<"/visualize/[tableId]">) {
  const { tableId } = await params;
  return <TableScreen key={tableId} id={tableId} />;
}

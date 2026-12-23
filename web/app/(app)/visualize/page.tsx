import type { Metadata } from "next";
import { CatalogueScreen } from "@/components/catalogue/CatalogueScreen";

export const metadata: Metadata = { title: "Data tables" };

export default function DataTablesPage() {
  return <CatalogueScreen />;
}

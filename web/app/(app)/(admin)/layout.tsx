import { notFound } from "next/navigation";
import type { ReactNode } from "react";
import { load } from "@/lib/api/server";
import { isAdmin, signedInUser } from "@/lib/types/auth";

/** Pages that only admins may open. For anyone else they don't exist. */
export default async function AdminLayout({ children }: { children: ReactNode }) {
  const user = await load(signedInUser, "/auth/me");
  if (!user || !isAdmin(user)) notFound();
  return children;
}

import { notFound } from "next/navigation";
import type { ReactNode } from "react";
import { load } from "@/lib/api/server";
import { signedInUser } from "@/lib/types/auth";

/** The page about accounts, which only the superuser may open. */
export default async function UsersLayout({ children }: { children: ReactNode }) {
  const user = await load(signedInUser, "/auth/me");
  if (user?.role !== "superuser") notFound();
  return children;
}

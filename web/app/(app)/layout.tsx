import { redirect } from "next/navigation";
import type { ReactNode } from "react";
import { Sidebar } from "@/components/shell/Sidebar";
import { Toaster } from "@/components/ui/Toaster";
import { load } from "@/lib/api/server";
import { AppProviders } from "@/lib/providers/AppProviders";
import { signedInUser } from "@/lib/types/auth";

export default async function AppLayout({ children }: { children: ReactNode }) {
  const user = await load(signedInUser, "/auth/me");
  if (!user) redirect("/login");
  if (user.must_change_password) redirect("/change-password");
  return (
    <AppProviders user={user}>
      <div className="flex min-h-dvh">
        <Sidebar />
        {children}
      </div>
      <Toaster />
    </AppProviders>
  );
}

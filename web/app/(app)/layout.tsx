import { redirect } from "next/navigation";
import type { ReactNode } from "react";
import { Sidebar } from "@/components/shell/Sidebar";
import { Toaster } from "@/components/ui/Toaster";
import { load } from "@/lib/api/server";
import { AppProviders } from "@/lib/providers/AppProviders";
import { isAdmin, signedInUser } from "@/lib/types/auth";
import { settings } from "@/lib/types/settings";

export default async function AppLayout({ children }: { children: ReactNode }) {
  const user = await load(signedInUser, "/auth/me");
  if (!user) redirect("/login");
  if (user.must_change_password) redirect("/change-password");
  if (isAdmin(user)) {
    const saved = await load(settings, "/settings");
    if (saved && !saved.is_setup_complete) redirect("/setup");
  }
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

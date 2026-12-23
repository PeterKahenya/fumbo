import type { Metadata } from "next";
import { redirect } from "next/navigation";
import { SetupScreen } from "@/components/setup/SetupScreen";
import { Toaster } from "@/components/ui/Toaster";
import { load } from "@/lib/api/server";
import { AppProviders } from "@/lib/providers/AppProviders";
import { isAdmin, signedInUser } from "@/lib/types/auth";
import { settings } from "@/lib/types/settings";

export const metadata: Metadata = { title: "First-time setup" };

export default async function SetupPage() {
  const user = await load(signedInUser, "/auth/me");
  if (!user) redirect("/login");
  if (user.must_change_password) redirect("/change-password");
  const saved = isAdmin(user) ? await load(settings, "/settings") : null;
  if (!saved || saved.is_setup_complete) redirect("/");
  return (
    <AppProviders user={user}>
      <SetupScreen settings={saved} />
      <Toaster />
    </AppProviders>
  );
}

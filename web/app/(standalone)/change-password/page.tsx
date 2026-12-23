import type { Metadata } from "next";
import { redirect } from "next/navigation";
import { AuthLayout } from "@/components/auth/AuthLayout";
import { ChangePasswordForm } from "@/components/auth/ChangePasswordForm";
import { load } from "@/lib/api/server";
import { signedInUser } from "@/lib/types/auth";

export const metadata: Metadata = { title: "Choose a password" };

export default async function ChangePasswordPage() {
  const user = await load(signedInUser, "/auth/me");
  if (!user) redirect("/login");
  return (
    <AuthLayout>
      <ChangePasswordForm isTemporary={user.must_change_password} />
    </AuthLayout>
  );
}

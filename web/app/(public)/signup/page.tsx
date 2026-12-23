import type { Metadata } from "next";
import { SignUpClosed, SignUpForm } from "@/components/auth/SignUpForm";
import { load } from "@/lib/api/server";
import { authConfig } from "@/lib/types/auth";

export const metadata: Metadata = { title: "Create account" };

export default async function SignUpPage() {
  const config = await load(authConfig, "/auth/config");
  return config?.self_signup_enabled ? <SignUpForm /> : <SignUpClosed />;
}

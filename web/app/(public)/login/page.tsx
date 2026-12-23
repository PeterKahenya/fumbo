import type { Metadata } from "next";
import { LoginForm } from "@/components/auth/LoginForm";
import { load } from "@/lib/api/server";
import { authConfig } from "@/lib/types/auth";

export const metadata: Metadata = { title: "Sign in" };

export default async function LoginPage() {
  const config = await load(authConfig, "/auth/config");
  return <LoginForm canSignUp={config?.self_signup_enabled ?? false} />;
}

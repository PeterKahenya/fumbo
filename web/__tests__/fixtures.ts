/** Answers of the service, checked against the types the web expects of them. */
import { signedInUser, type Role, type SignedInUser } from "@/lib/types/auth";
import { settings, type Settings } from "@/lib/types/settings";
import { user, type User } from "@/lib/types/users";

export const uuid = (n: number): string => `0198c5a0-0000-7000-8000-${String(n).padStart(12, "0")}`;

export function makeSignedInUser(role: Role, extra: Partial<SignedInUser> = {}): SignedInUser {
  return signedInUser.parse({
    id: uuid(1),
    name: "Amina Wanjiru",
    email: "amina.wanjiru@example.com",
    role,
    must_change_password: false,
    ...extra,
  });
}

export function makeUser(extra: Partial<User> = {}): User {
  return user.parse({
    id: uuid(2),
    name: "Brian Otieno",
    email: "brian.otieno@example.com",
    role: "admin",
    is_active: true,
    must_change_password: false,
    last_login_at: "2026-12-18T08:02:00Z",
    created_at: "2026-01-02T08:00:00Z",
    ...extra,
  });
}

export function makeSettings(extra: Partial<Settings> = {}): Settings {
  return settings.parse({
    is_setup_complete: true,
    setup_completed_at: "2026-01-02T08:00:00Z",
    self_signup_enabled: true,
    watch_interval_seconds: 300,
    approval_timeout_minutes: 60,
    email_on_approval_needed: true,
    email_on_run_failed: true,
    email_on_approval_timeout: false,
    email_on_unhandled_file: true,
    new_table_visibility: "granted",
    home_dashboard_id: null,
    updated_by: "Amina Wanjiru",
    updated_at: "2026-01-02T08:00:00Z",
    ...extra,
  });
}

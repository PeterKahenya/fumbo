import { signedInUser, type SignedInUser } from "@/lib/types/auth";
import { request, send } from "./client";

export const login = (email: string, password: string): Promise<SignedInUser> =>
  request(signedInUser, { method: "post", url: "/auth/login", data: { email, password } });

export const signUp = (account: {
  name: string;
  email: string;
  password: string;
}): Promise<SignedInUser> =>
  request(signedInUser, { method: "post", url: "/auth/signup", data: account });

export const changePassword = (current: string, chosen: string): Promise<SignedInUser> =>
  request(signedInUser, {
    method: "post",
    url: "/auth/password",
    data: { current_password: current, new_password: chosen },
  });

export const logout = (): Promise<void> => send({ method: "post", url: "/auth/logout" });

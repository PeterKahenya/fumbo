import {
  temporaryPassword,
  user,
  userList,
  type GivenRole,
  type TemporaryPassword,
  type User,
} from "@/lib/types/users";
import { request } from "./client";

export const getUsers = async (): Promise<User[]> =>
  (await request(userList, { url: "/users" })).users;

export const addUser = (person: {
  name: string;
  email: string;
  role: GivenRole;
}): Promise<TemporaryPassword> =>
  request(temporaryPassword, { method: "post", url: "/users", data: person });

export const changeUser = (
  id: string,
  change: { name?: string; role?: GivenRole; is_active?: boolean },
): Promise<User> => request(user, { method: "patch", url: `/users/${id}`, data: change });

export const resetPassword = (id: string): Promise<TemporaryPassword> =>
  request(temporaryPassword, { method: "post", url: `/users/${id}/password-reset` });

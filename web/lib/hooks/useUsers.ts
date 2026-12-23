"use client";

import useSWR from "swr";
import { getUsers } from "@/lib/api/users";

export const useUsers = () => useSWR("/users", getUsers);

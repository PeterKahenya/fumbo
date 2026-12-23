import { accessList, explorerAccess, type ExplorerAccess } from "@/lib/types/access";
import { request } from "./client";

export const getAccess = async (): Promise<ExplorerAccess[]> =>
  (await request(accessList, { url: "/access" })).explorers;

/** Give an explorer these tables, in place of those they had. */
export const setAccess = (userId: string, tableIds: readonly string[]): Promise<ExplorerAccess> =>
  request(explorerAccess, {
    method: "put",
    url: `/access/${userId}`,
    data: { table_ids: tableIds },
  });

import {
  approval,
  approvalList,
  type Approval,
  type ApprovalList,
  type Decision,
} from "@/lib/types/approvals";
import { request } from "./client";

/** @param before The last approval of the page before. */
export const getApprovals = (before?: string): Promise<ApprovalList> =>
  request(approvalList, { url: "/approvals", params: { before } });

export const getApproval = (id: string): Promise<Approval> =>
  request(approval, { url: `/approvals/${id}` });

/** Decide one change of an approval. The run goes on when all of them are decided. */
export const decide = (id: string, operationId: string, decision: Decision): Promise<Approval> =>
  request(approval, {
    method: "post",
    url: `/approvals/${id}/decisions`,
    data: { operation_id: operationId, ...decision },
  });

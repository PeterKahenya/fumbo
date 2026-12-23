import { provenance, rowPage, type Provenance, type RowPage } from "@/lib/types/data";
import { queryResult, type Query, type QueryResult } from "@/lib/types/widgets";
import { request } from "./client";

export const PAGE_ROWS = 50;

/** Return part of a table, the last stored rows first. */
export const getRows = (
  tableId: string,
  before?: number,
  limit: number = PAGE_ROWS,
): Promise<RowPage> =>
  request(rowPage, { url: `/data/${tableId}/rows`, params: { before, limit } });

/** Say where a value came from. */
export const getProvenance = (
  tableId: string,
  rowId: number,
  columnId: string,
): Promise<Provenance> =>
  request(provenance, {
    url: `/data/${tableId}/rows/${rowId}/provenance`,
    params: { column_id: columnId },
  });

export const queryData = (query: Query): Promise<QueryResult> =>
  request(queryResult, { method: "post", url: "/data/query", data: query });

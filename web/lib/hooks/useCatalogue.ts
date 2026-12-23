"use client";

import useSWR from "swr";
import { getTable, getTableHistory, getTables, getTableView } from "@/lib/api/catalogue";
import { getProvenance, getRows, PAGE_ROWS, queryData } from "@/lib/api/data";
import type { Query } from "@/lib/types/widgets";

export const useTables = (q = "") =>
  useSWR(["/catalogue", { q }], () => getTables({ q }), { keepPreviousData: true });

export const useTaskTables = (taskId: string) =>
  useSWR(["/catalogue", { taskId }], () => getTables({ taskId }));

/** A table with its columns, or nothing for as long as there is no `id`. */
export const useTable = (id: string | null) =>
  useSWR(id && ["/catalogue", id], () => getTable(id!));

/** The user's own view of a table, read only when it's wanted: making the first one takes time. */
export const useTableView = (id: string | null) =>
  useSWR(id && ["/catalogue/view", id], () => getTableView(id!), { revalidateOnFocus: false });

export const useTableHistory = (id: string, isAllowed: boolean) =>
  useSWR(isAllowed && ["/catalogue/history", id], () => getTableHistory(id));

/** A page of a table's rows: the first, or the one after the row `before`. */
export const useRows = (tableId: string, before?: number) =>
  useSWR(["/data/rows", tableId, before], () => getRows(tableId, before, PAGE_ROWS), {
    keepPreviousData: true,
  });

/** Which stored value is meant. */
export type ValueRef = { tableId: string; rowId: number; columnId: string };

export const useProvenance = (of: ValueRef | null) =>
  useSWR(of && ["/data/provenance", of], () => getProvenance(of!.tableId, of!.rowId, of!.columnId));

export const useQueryResult = (query: Query | null) =>
  useSWR(query && ["/data/query", query], () => queryData(query!), { revalidateOnFocus: false });

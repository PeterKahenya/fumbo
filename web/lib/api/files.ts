import { file, fileList, type StoredFile } from "@/lib/types/files";
import { request } from "./client";

/**
 * Upload a file for a task to read. The request's body is the file itself.
 *
 * @param onProgress Told how much has been sent, from 0 to 1.
 */
export const uploadFile = (
  document: File,
  onProgress: (sent: number) => void,
): Promise<StoredFile> =>
  request(file, {
    method: "post",
    url: "/files",
    params: { name: document.name },
    data: document,
    headers: { "Content-Type": "application/octet-stream" },
    onUploadProgress: ({ progress }) => onProgress(progress ?? 0),
  });

/** Return the files in the watched folder that no task handles. */
export const getUnhandledFiles = async (): Promise<StoredFile[]> =>
  (await request(fileList, { url: "/files", params: { status: "unhandled" } })).files;

export const ignoreFile = (id: string): Promise<StoredFile> =>
  request(file, { method: "patch", url: `/files/${id}`, data: { status: "ignored" } });

"use client";

import useSWRInfinite from "swr/infinite";

type Page = { next: string | number | null };

/**
 * Read a list a page at a time, and keep all the pages read so far.
 *
 * @param key What the list is, with its filters. Null reads nothing.
 * @param getPage Reads the page after the one whose `next` it's given.
 */
export function usePages<P extends Page>(
  key: readonly unknown[] | null,
  getPage: (next: NonNullable<P["next"]> | undefined) => Promise<P>,
  options: { refreshInterval?: number } = {},
) {
  const { data, error, mutate, setSize, isValidating } = useSWRInfinite<P, Error>(
    (_: number, previous: P | null) => {
      if (!key || (previous && previous.next === null)) return null;
      return [...key, previous?.next ?? undefined];
    },
    (parts: unknown[]) => getPage(parts.at(-1) as NonNullable<P["next"]> | undefined),
    { revalidateFirstPage: true, ...options },
  );
  return {
    pages: data,
    error,
    mutate: () => mutate(),
    hasMore: !!data && data.at(-1)?.next !== null,
    showMore: () => setSize((size) => size + 1),
    isReading: isValidating,
  };
}

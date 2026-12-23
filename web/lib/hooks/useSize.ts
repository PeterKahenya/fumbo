"use client";

import { useEffect, useRef, useState, type RefObject } from "react";

export type Size = { width: number; height: number };

/** Follow the size of an element, starting from `initial` until it has been measured. */
export function useSize<T extends Element>(initial: Size): [RefObject<T | null>, Size] {
  const ref = useRef<T>(null);
  const [size, setSize] = useState(initial);
  useEffect(() => {
    const observer = new ResizeObserver(([entry]) => {
      const { width, height } = entry!.contentRect;
      if (width && height) setSize({ width, height }); // hidden things have no size
    });
    observer.observe(ref.current!);
    return () => observer.disconnect();
  }, []);
  return [ref, size];
}

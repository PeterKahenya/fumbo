import { create } from "zustand";

type UiState = {
  /** The message on screen, if there is one. */
  toast: { id: number; text: string } | null;
  showToast: (text: string) => void;
  dismissToast: () => void;
};

export const useUiStore = create<UiState>((set) => ({
  toast: null,
  showToast: (text) => set(({ toast }) => ({ toast: { id: (toast?.id ?? 0) + 1, text } })),
  dismissToast: () => set({ toast: null }),
}));

/** Tell someone that what they asked for is done. */
export const showToast = (text: string): void => useUiStore.getState().showToast(text);

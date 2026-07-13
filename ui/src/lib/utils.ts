import { clsx, type ClassValue } from "clsx"
import { twMerge } from "tailwind-merge"

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs))
}

/** Platform-aware modifier label for keyboard-shortcut hints. */
export const MOD =
  typeof navigator !== "undefined" && /Mac|iPhone|iPad/i.test(navigator.userAgent)
    ? "⌘"
    : "Ctrl";

/** Compact shortcut label, e.g. "⌘K" on macOS, "Ctrl K" elsewhere. */
export function shortcut(key: string): string {
  return MOD === "⌘" ? `${MOD}${key}` : `${MOD} ${key}`;
}

// Single-view app, code-defined route. Selection lives in typed search
// params — every review position is a deep-linkable, refresh-proof URL:
//   /?b=04212026&e=SLF&g=04212026%2FSLF%2F47%20-%202250408&f=date
// A PDF opened from a folder notice (unmatched, or one of several matching a
// record) is its own position: ?p=<zip member>.
import {
  createRootRoute,
  createRouter,
} from "@tanstack/react-router";
import { App } from "./App";
import { Field, FIELDS } from "./api";

export interface AppSearch {
  b?: string; // batch date
  e?: string; // entity
  g?: string; // group id
  f?: Field; // active field
  p?: string; // PDF opened from a folder notice (zip member)
}

const str = (v: unknown): string | undefined =>
  typeof v === "string" && v.length > 0 ? v : undefined;

export const rootRoute = createRootRoute({
  component: App,
  validateSearch: (search: Record<string, unknown>): AppSearch => ({
    b: str(search.b),
    e: str(search.e),
    g: str(search.g),
    f: FIELDS.includes(search.f as Field) ? (search.f as Field) : undefined,
    p: str(search.p),
  }),
});

export const router = createRouter({
  routeTree: rootRoute,
  defaultPreload: false,
});

declare module "@tanstack/react-router" {
  interface Register {
    router: typeof router;
  }
}

const LAST_SEARCH_KEY = "invoice-recon:last-search";

export function saveLastSearch(search: AppSearch): void {
  try {
    localStorage.setItem(LAST_SEARCH_KEY, JSON.stringify(search));
  } catch {
    /* storage may be unavailable — persistence is best-effort */
  }
}

export function loadLastSearch(): AppSearch | null {
  try {
    const raw = localStorage.getItem(LAST_SEARCH_KEY);
    if (!raw) return null;
    const parsed = JSON.parse(raw) as AppSearch;
    return parsed && typeof parsed === "object" ? parsed : null;
  } catch {
    return null;
  }
}

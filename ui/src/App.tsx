// Three resizable panels: file list · spreadsheet (+ explanation) · PDF
// viewer, with a shortcuts footer. Selection state lives in the URL (typed
// search params → deep-linkable review positions); the last position is
// restored from localStorage on a cold open. Visualization only.

import { useQuery } from "@tanstack/react-query";
import { useNavigate, useSearch } from "@tanstack/react-router";
import { PanelLeft } from "lucide-react";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import type { PanelImperativeHandle } from "react-resizable-panels";
import { Button } from "@/components/ui/button";
import {
  ResizableHandle,
  ResizablePanel,
  ResizablePanelGroup,
} from "@/components/ui/resizable";
import { api, Bbox, Field, FIELDS, GroupRow } from "./api";
import { ExplainPanel } from "./ExplainPanel";
import { FileList } from "./FileList";
import { Highlight, JumpTarget, PdfPanel } from "./PdfPanel";
import { loadLastSearch, saveLastSearch } from "./router";
import { Sheet } from "./Sheet";

type PanelLayout = React.ComponentProps<typeof ResizablePanelGroup>["defaultLayout"];

function loadPanelLayout(key: "outer" | "inner"): PanelLayout {
  try {
    const raw = localStorage.getItem(`invoice-recon:panel-layout:${key}`);
    return raw ? (JSON.parse(raw) as PanelLayout) : undefined;
  } catch {
    return undefined;
  }
}

function savePanelLayout(key: "outer" | "inner", layout: unknown): void {
  try {
    localStorage.setItem(`invoice-recon:panel-layout:${key}`, JSON.stringify(layout));
  } catch {
    /* best-effort */
  }
}

const SIDEBAR_KEY = "invoice-recon:sidebar-open";

function loadSidebarOpen(): boolean {
  try {
    return localStorage.getItem(SIDEBAR_KEY) !== "false";
  } catch {
    return true;
  }
}

/** Fraction of the smaller of two boxes covered by their intersection (0–1). */
function boxOverlap(a: Bbox, b: Bbox): number {
  const iw = Math.max(0, Math.min(a[2], b[2]) - Math.max(a[0], b[0]));
  const ih = Math.max(0, Math.min(a[3], b[3]) - Math.max(a[1], b[1]));
  const inter = iw * ih;
  if (inter <= 0) return 0;
  const minArea = Math.min(
    (a[2] - a[0]) * (a[3] - a[1]),
    (b[2] - b[0]) * (b[3] - b[1]),
  );
  return minArea > 0 ? inter / minArea : 0;
}

function Kbd({ children }: { children: React.ReactNode }) {
  return (
    <kbd className="rounded border border-b-2 bg-muted px-1.5 font-sans text-[11px] text-muted-foreground">
      {children}
    </kbd>
  );
}

export function App() {
  const search = useSearch({ strict: false });
  const navigate = useNavigate();
  const [visibleIds, setVisibleIds] = useState<string[]>([]);
  const [jump, setJump] = useState<JumpTarget | null>(null);
  const [sidebarOpen, setSidebarOpen] = useState(loadSidebarOpen);
  const sidebarRef = useRef<PanelImperativeHandle | null>(null);
  const searchRef = useRef<HTMLInputElement>(null);
  const sheetSearchRef = useRef<HTMLInputElement>(null);
  const jumpSeq = useRef(0);
  const restored = useRef(false);

  const setSidebar = useCallback((open: boolean) => {
    setSidebarOpen(open);
    if (open) sidebarRef.current?.expand();
    else sidebarRef.current?.collapse();
    try {
      localStorage.setItem(SIDEBAR_KEY, String(open));
    } catch {
      /* best-effort */
    }
  }, []);

  // Apply the persisted collapsed state once the panel is mounted.
  useEffect(() => {
    if (!sidebarOpen) sidebarRef.current?.collapse();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // Cold-open restore: a bare URL returns to the last review position.
  useEffect(() => {
    if (restored.current) return;
    restored.current = true;
    if (!search.b && !search.e) {
      const last = loadLastSearch();
      if (last?.b && last.e) void navigate({ to: "/", search: last, replace: true });
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);
  useEffect(() => {
    if (search.b && search.e) saveLastSearch(search);
  }, [search]);

  const sourcesQuery = useQuery({
    queryKey: ["sources"],
    queryFn: api.sources,
    refetchInterval: (query) =>
      (query.state.data ?? []).some((s) =>
        ["queued", "processing"].includes(s.status.state),
      )
        ? 2500
        : 20000,
  });
  const sources = sourcesQuery.data ?? [];

  const selected = search.b && search.e ? { batch: search.b, entity: search.e } : null;
  const selectedSource = sources.find((s) => s.batch === selected?.batch);
  const processing =
    !!selectedSource && ["queued", "processing"].includes(selectedSource.status.state);

  const folderQuery = useQuery({
    queryKey: [
      "folder",
      selected?.batch,
      selected?.entity,
      // refetch as background verification progresses, then settle
      selectedSource?.status.state,
      selectedSource?.status.done,
    ],
    queryFn: () => api.folder(selected!.batch, selected!.entity),
    enabled: selected != null,
    placeholderData: (previous) => previous,
  });
  const folder = folderQuery.data ?? null;

  const selectedGroup: GroupRow | null = useMemo(
    () => folder?.groups.find((g) => g.group_id === search.g) ?? null,
    [folder, search.g],
  );
  const activeField: Field | null = search.f ?? null;

  const jumpTo = useCallback((page: number, bbox: Bbox) => {
    jumpSeq.current += 1;
    setJump({ page, bbox, seq: jumpSeq.current });
  }, []);

  const selectGroup = useCallback(
    (group: GroupRow, field: Field | null) => {
      void navigate({
        to: "/",
        search: (prev) => ({ ...prev, g: group.group_id, f: field ?? undefined }),
        replace: false,
      });
      if (field) {
        const verdict = group.result?.verdicts[field];
        if (verdict?.bbox && verdict.page) jumpTo(verdict.page, verdict.bbox);
      }
    },
    [navigate, jumpTo],
  );

  const selectFolder = useCallback(
    (batch: string, entity: string) => {
      void navigate({ to: "/", search: { b: batch, e: entity } });
    },
    [navigate],
  );

  // Keyboard: / search · j/k rows · 1–4 fields · Esc clear · +/− zoom.
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      // Ctrl/⌘+K focuses the file-list search (opening the sidebar first).
      // Handled before the input guard so it works from anywhere.
      if ((e.ctrlKey || e.metaKey) && (e.key === "k" || e.key === "K")) {
        e.preventDefault();
        setSidebar(true);
        requestAnimationFrame(() => searchRef.current?.focus());
        return;
      }
      const target = e.target as HTMLElement;
      if (target instanceof HTMLInputElement || target instanceof HTMLTextAreaElement) {
        if (e.key === "Escape") target.blur();
        return;
      }
      if (e.key === "/") {
        e.preventDefault();
        // Primary content search: the spreadsheet when it's open, otherwise
        // the file list (so a bare app still has somewhere to type).
        (sheetSearchRef.current ?? searchRef.current)?.focus();
        return;
      }
      if (e.key === "Escape") {
        void navigate({
          to: "/",
          search: (prev) => ({
            ...prev,
            ...(activeField ? { f: undefined } : { g: undefined, f: undefined }),
          }),
          replace: true,
        });
        return;
      }
      if ((e.key === "j" || e.key === "k") && folder) {
        const index = visibleIds.indexOf(search.g ?? "");
        const next =
          e.key === "k"
            ? Math.min(visibleIds.length - 1, index + 1)
            : Math.max(0, index === -1 ? 0 : index - 1);
        const id = visibleIds[next];
        const group = folder.groups.find((g) => g.group_id === id);
        if (group) selectGroup(group, activeField);
        document
          .querySelector(`[data-group="${CSS.escape(id ?? "")}"]`)
          ?.scrollIntoView({ block: "nearest" });
        return;
      }
      const fieldIndex = ["1", "2", "3", "4"].indexOf(e.key);
      if (fieldIndex >= 0 && selectedGroup) {
        selectGroup(selectedGroup, FIELDS[fieldIndex]);
        return;
      }
      if (e.key === "b") {
        setSidebar(!sidebarOpen);
        return;
      }
      if (e.key === "+" || e.key === "=" || e.key === "-") {
        window.dispatchEvent(
          new CustomEvent("recon:zoom", { detail: e.key === "-" ? -1 : 1 }),
        );
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [
    folder,
    visibleIds,
    search.g,
    selectedGroup,
    activeField,
    selectGroup,
    navigate,
    sidebarOpen,
    setSidebar,
  ]);

  const highlights: Highlight[] = useMemo(() => {
    if (!selectedGroup?.result) return [];
    const out: Highlight[] = [];
    for (const field of FIELDS) {
      const verdict = selectedGroup.result.verdicts[field];
      if (verdict?.bbox && verdict.page) {
        out.push({
          page: verdict.page,
          bbox: verdict.bbox,
          kind: "field",
          field,
          active: field === activeField,
        });
      }
    }
    if (activeField) {
      const active = selectedGroup.result.verdicts[activeField];
      for (const hit of active?.excel_hits ?? []) {
        // Suppress the dashed-yellow Excel box when it sits essentially on top
        // of the field box (e.g. Excel 1032269 vs printed superset 10322699):
        // the overlap makes it invisible and only clutters the field box.
        if (active?.bbox && active.page === hit.page && boxOverlap(hit.bbox, active.bbox) >= 0.5)
          continue;
        out.push({ page: hit.page, bbox: hit.bbox, kind: "excel", field: null, active: false });
      }
    }
    return out;
  }, [selectedGroup, activeField]);

  return (
    <div className="flex h-dvh bg-background text-[13.5px]">
      {!sidebarOpen && (
        <div className="flex w-9 shrink-0 flex-col items-center border-r bg-card pt-1.5">
          <Button
            variant="ghost"
            size="icon"
            className="size-8 text-muted-foreground"
            onClick={() => setSidebar(true)}
            title="Show sidebar"
          >
            <PanelLeft className="size-4" />
          </Button>
        </div>
      )}
      <ResizablePanelGroup
        orientation="horizontal"
        className="min-h-0 flex-1"
        defaultLayout={loadPanelLayout("outer")}
        onLayoutChanged={(layout) => savePanelLayout("outer", layout)}
      >
        <ResizablePanel
          collapsible
          collapsedSize="0px"
          defaultSize="17%"
          minSize="220px"
          maxSize="34%"
          panelRef={sidebarRef}
          onResize={(size) => {
            const open = size.asPercentage > 1;
            setSidebarOpen((prev) => {
              if (prev !== open) {
                try {
                  localStorage.setItem(SIDEBAR_KEY, String(open));
                } catch {
                  /* best-effort */
                }
              }
              return open;
            });
          }}
          className="min-w-0"
        >
          <FileList
            sources={sources}
            loadError={sourcesQuery.error ? String(sourcesQuery.error) : null}
            selected={selected}
            onSelect={selectFolder}
            onChanged={() => void sourcesQuery.refetch()}
            onDeleted={(batch) => {
              if (selected?.batch === batch) {
                saveLastSearch({});
                void navigate({ to: "/", search: {} });
              }
            }}
            onHide={() => setSidebar(false)}
            searchRef={searchRef}
          />
        </ResizablePanel>
        <ResizableHandle />
        <ResizablePanel defaultSize="83%" minSize="50%">
          <div className="flex h-full min-h-0 flex-col">
            <ResizablePanelGroup
              orientation="horizontal"
              className="min-h-0 flex-1"
              defaultLayout={loadPanelLayout("inner")}
              onLayoutChanged={(layout) => savePanelLayout("inner", layout)}
            >
              <ResizablePanel defaultSize="54%" minSize="35%">
                <main className="flex h-full min-w-0 flex-col overflow-hidden">
                  {folderQuery.error && (
                    <div className="m-2 rounded-md border border-destructive/40 bg-destructive/10 px-3 py-2 text-destructive">
                      {String(folderQuery.error)}
                    </div>
                  )}
                  {folder ? (
                    <>
                      <Sheet
                        payload={folder}
                        sourceName={selectedSource?.name ?? folder.batch}
                        processing={processing}
                        selectedGroup={search.g ?? null}
                        activeField={activeField}
                        onSelect={selectGroup}
                        onVisibleChange={setVisibleIds}
                        searchRef={sheetSearchRef}
                      />
                      {selectedGroup && activeField && (
                        <ExplainPanel
                          batch={folder.batch}
                          group={selectedGroup}
                          field={activeField}
                          onJump={jumpTo}
                          onClose={() =>
                            void navigate({
                              to: "/",
                              search: (prev) => ({ ...prev, f: undefined }),
                              replace: true,
                            })
                          }
                        />
                      )}
                    </>
                  ) : (
                    <div className="grid h-full place-items-center p-6 text-center text-muted-foreground">
                      {sources.length === 0
                        ? "Upload a batch zip (left panel) to begin."
                        : "Pick a folder on the left to see its ledger."}
                    </div>
                  )}
                </main>
              </ResizablePanel>
              <ResizableHandle />
              <ResizablePanel defaultSize="46%" minSize="28%">
                <div className="flex h-full min-h-0 flex-col">
                  <div className="min-h-0 flex-1">
                    {selectedGroup && selectedGroup.pdf && folder ? (
                      <PdfPanel
                        batch={folder.batch}
                        member={selectedGroup.pdf}
                        pdfName={selectedGroup.pdf_name ?? "document.pdf"}
                        highlights={highlights}
                        jump={jump}
                      />
                    ) : (
                      <div className="grid h-full place-items-center bg-muted/40 p-6 text-center text-muted-foreground">
                        {selectedGroup
                          ? "This invoice group has no paired PDF."
                          : "Click a spreadsheet row to open its invoice PDF."}
                      </div>
                    )}
                  </div>
                  <footer className="flex flex-wrap items-center gap-x-4 gap-y-1 border-t bg-card px-3.5 py-1.5 text-xs text-muted-foreground">
                    <span className="space-x-1">
                      <Kbd>j</Kbd>
                      <Kbd>k</Kbd> <span>prev / next row</span>
                    </span>
                    <span className="space-x-1">
                      <Kbd>1</Kbd>–<Kbd>4</Kbd>{" "}
                      <span>number · date · amount · vendor</span>
                    </span>
                    <span className="space-x-1">
                      <Kbd>Esc</Kbd> <span>clear</span>
                    </span>
                    <span className="space-x-1">
                      <Kbd>b</Kbd> <span>sidebar</span>
                    </span>
                    <span className="space-x-1">
                      <Kbd>+</Kbd>/<Kbd>−</Kbd> <span>or</span> <Kbd>Ctrl</Kbd>
                      <span>+scroll zoom</span>
                    </span>
                  </footer>
                </div>
              </ResizablePanel>
            </ResizablePanelGroup>
          </div>
        </ResizablePanel>
      </ResizablePanelGroup>
    </div>
  );
}

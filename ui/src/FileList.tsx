// Left panel: a tree of sources (zip name without suffix) → entity folders,
// substring search on top, upload at the bottom. Drag-and-drop accepts .zip
// files and extracted-zip folders (traversed client-side, uploaded with
// relative paths). Uploads persist server-side; reopening the app lists
// them again.

import {
  AlertTriangle,
  ChevronDown,
  ChevronRight,
  FileQuestion,
  Folder,
  FolderOpen,
  FolderUp,
  Loader2,
  PanelLeft,
  Search,
  Trash2,
  UploadCloud,
} from "lucide-react";
import { useCallback, useRef, useState } from "react";
import { toast } from "sonner";
import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from "@/components/ui/alert-dialog";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { ScrollArea } from "@/components/ui/scroll-area";
import { Hint } from "@/components/ui/hint";
import { cn, shortcut } from "@/lib/utils";
import { api, Source, SourceFolder, StateCounts } from "./api";

function CountBadges({
  counts,
  unmatched = 0,
}: {
  counts: StateCounts | null;
  unmatched?: number; // PDFs with no ledger record (ADR 0020)
}) {
  return (
    <span className="flex shrink-0 items-center gap-2 text-[11px] font-normal tabular-nums">
      {counts && (
        <Hint
          tip={`${counts.match} invoice group${counts.match === 1 ? "" : "s"} fully matched — every field agrees with the PDF at high confidence.`}
        >
          <span className="text-emerald-700">✓{counts.match}</span>
        </Hint>
      )}
      {counts && counts.review > 0 && (
        <Hint
          tip={`${counts.review} invoice group${counts.review === 1 ? "" : "s"} need review — a value disagrees with the PDF, wasn't found, matched with low confidence, or has no matching PDF.`}
        >
          <span className="font-medium text-red-700">✗{counts.review}</span>
        </Hint>
      )}
      {unmatched > 0 && (
        <Hint
          tip={`${unmatched} PDF${unmatched === 1 ? "" : "s"} with no matching record in the ledger — open the folder to check ${unmatched === 1 ? "it" : "them"}.`}
        >
          <span className="flex items-center gap-0.5 font-medium text-amber-700">
            <FileQuestion className="size-3" />
            {unmatched}
          </span>
        </Hint>
      )}
    </span>
  );
}

interface Props {
  sources: Source[];
  loadError: string | null;
  loading: boolean;
  selected: { batch: string; entity: string } | null;
  onSelect: (batch: string, entity: string) => void;
  onChanged: () => void;
  onDeleted: (batch: string) => void;
  onHide: () => void;
  searchRef: React.RefObject<HTMLInputElement | null>;
}

interface Item {
  source: Source;
  folder: SourceFolder;
}

/** Double-click selects the whole name for a quick copy (buttons don't get
 * native double-click selection). */
function selectText(el: Element | null): void {
  if (!el) return;
  const range = document.createRange();
  range.selectNodeContents(el);
  const selection = window.getSelection();
  selection?.removeAllRanges();
  selection?.addRange(range);
}

const COLLAPSED_KEY = "invoice-recon:collapsed-sources";

function loadCollapsed(): Set<string> {
  try {
    return new Set(JSON.parse(localStorage.getItem(COLLAPSED_KEY) ?? "[]") as string[]);
  } catch {
    return new Set();
  }
}

/** Aggregate two-state counts across a source's folders (null until any
 * folder has results). */
function sourceCounts(source: Source): { match: number; review: number } | null {
  let seen = false;
  let match = 0;
  let review = 0;
  for (const folder of source.folders) {
    if (folder.counts) {
      seen = true;
      match += folder.counts.match;
      review += folder.counts.review;
    }
  }
  return seen ? { match, review } : null;
}

async function collectDropped(
  items: DataTransferItemList,
): Promise<{ file: File; path: string }[]> {
  const out: { file: File; path: string }[] = [];
  const walk = async (entry: FileSystemEntry, prefix: string): Promise<void> => {
    if (entry.isFile) {
      const file = await new Promise<File>((resolve, reject) =>
        (entry as FileSystemFileEntry).file(resolve, reject),
      );
      out.push({ file, path: prefix + entry.name });
    } else if (entry.isDirectory) {
      const reader = (entry as FileSystemDirectoryEntry).createReader();
      // readEntries returns batches of ≤100 — drain it.
      for (;;) {
        const batch = await new Promise<FileSystemEntry[]>((resolve, reject) =>
          reader.readEntries(resolve, reject),
        );
        if (batch.length === 0) break;
        for (const child of batch) await walk(child, `${prefix}${entry.name}/`);
      }
    }
  };
  const entries = Array.from(items)
    .map((item) => item.webkitGetAsEntry?.())
    .filter((e): e is FileSystemEntry => e != null);
  for (const entry of entries) await walk(entry, "");
  return out;
}

// Two states only (matching the spreadsheet): green ✓ match, red ✗ review.
// Plain colored text, no backgrounds.
function FolderStatus({ folder }: { folder: SourceFolder }) {
  const counts = folder.counts;
  if (!counts && folder.unmatched_pdfs === 0)
    return (
      <Hint tip="This folder has not been verified yet — results appear as the background verification progresses.">
        <span className="text-[11px] text-muted-foreground/60">pending</span>
      </Hint>
    );
  return <CountBadges counts={counts} unmatched={folder.unmatched_pdfs} />;
}

function SourceStatus({ source }: { source: Source }) {
  const status = source.status;
  if (status.state === "processing")
    return (
      <span className="ml-auto flex items-center gap-1 text-[11px] text-muted-foreground">
        <Loader2 className="size-3 animate-spin text-primary" />
        {status.done}/{status.total}
      </span>
    );
  if (status.state === "queued")
    return <span className="ml-auto text-[11px] text-muted-foreground">queued</span>;
  if (status.state === "error")
    return (
      <Hint
        tip={
          <span className="block max-w-64">
            Verification of this batch failed and stopped.
            {status.error ? (
              <span className="mt-1 block text-background/80">{status.error}</span>
            ) : null}{" "}
            Remove and re-upload the batch to try again.
          </span>
        }
      >
        <span className="ml-auto flex items-center gap-0.5 text-[11px] font-semibold text-destructive">
          <AlertTriangle className="size-3" />
          failed
        </span>
      </Hint>
    );
  return null;
}

export function FileList({
  sources,
  loadError,
  loading,
  selected,
  onSelect,
  onChanged,
  onDeleted,
  onHide,
  searchRef,
}: Props) {
  const [query, setQuery] = useState("");
  const [dragging, setDragging] = useState(false);
  const [busy, setBusy] = useState(false);
  const [toDelete, setToDelete] = useState<Source | null>(null);
  const [collapsed, setCollapsed] = useState<Set<string>>(loadCollapsed);
  const fileInput = useRef<HTMLInputElement>(null);

  const toggleCollapsed = useCallback((name: string) => {
    setCollapsed((prev) => {
      const next = new Set(prev);
      if (next.has(name)) next.delete(name);
      else next.add(name);
      try {
        localStorage.setItem(COLLAPSED_KEY, JSON.stringify([...next]));
      } catch {
        /* best-effort */
      }
      return next;
    });
  }, []);

  const confirmDelete = useCallback(async () => {
    if (!toDelete) return;
    try {
      await api.deleteSource(toDelete.name);
      toast.success(`Removed ${toDelete.name}`);
      onDeleted(toDelete.batch);
      onChanged();
    } catch (error) {
      toast.error(String(error));
    } finally {
      setToDelete(null);
    }
  }, [toDelete, onDeleted, onChanged]);

  const doUpload = useCallback(
    async (entries: { file: File; path: string }[]) => {
      if (entries.length === 0) return;
      setBusy(true);
      try {
        const result = await api.upload(entries);
        for (const added of result.added) toast.success(`Added ${added.name}`);
        for (const error of result.errors) toast.error(error);
        if (result.added.length === 0 && result.errors.length === 0)
          toast.info("Nothing to upload");
        onChanged();
      } catch (error) {
        toast.error(String(error));
      } finally {
        setBusy(false);
      }
    },
    [onChanged],
  );

  const items: Item[] = sources.flatMap((source) =>
    source.folders.map((folder) => ({ source, folder })),
  );
  // Plain substring search — predictable results, original order preserved.
  const needle = query.trim().toLowerCase();
  const visible = needle
    ? items.filter(({ source, folder }) =>
        `${source.name} ${folder.folder}`.toLowerCase().includes(needle),
      )
    : items;
  const bySource = new Map<string, Item[]>();
  for (const item of visible) {
    const list = bySource.get(item.source.name) ?? [];
    list.push(item);
    bySource.set(item.source.name, list);
  }

  return (
    <aside
      className="relative flex h-full flex-col border-r bg-card"
      onDragOver={(e) => {
        e.preventDefault();
        setDragging(true);
      }}
      onDragLeave={() => setDragging(false)}
      onDrop={(e) => {
        e.preventDefault();
        setDragging(false);
        void collectDropped(e.dataTransfer.items).then(doUpload);
      }}
    >
      <div className="flex h-11 items-center gap-1.5 border-b px-2.5">
        <div className="relative min-w-0 flex-1">
          <Search className="pointer-events-none absolute left-2.5 top-1/2 size-3.5 -translate-y-1/2 text-muted-foreground" />
          <Input
            ref={searchRef}
            type="search"
            placeholder="Search"
            className="h-8 pl-8 text-[13px]"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            aria-label="Search folders"
            title="Search uploaded batches and folders by name"
          />
          {query === "" && (
            <kbd className="pointer-events-none absolute right-1.5 top-1/2 -translate-y-1/2 select-none rounded border bg-muted px-1 text-[10px] font-medium text-muted-foreground/80">
              {shortcut("K")}
            </kbd>
          )}
        </div>
        <Button
          variant="ghost"
          size="icon"
          className="size-8 shrink-0 text-muted-foreground"
          onClick={onHide}
          title="Hide sidebar"
        >
          <PanelLeft className="size-4" />
        </Button>
      </div>
      {loadError && (
        <div
          className="m-2 rounded-md border border-destructive/40 bg-destructive/10 px-2 py-1.5 text-xs text-destructive"
          title={loadError}
        >
          Couldn't reach the verification service. Check that it's running, then
          retry.
        </div>
      )}
      <ScrollArea className="min-h-0 flex-1 overscroll-contain">
        <div className="pb-2" role="tree" aria-label="Sources">
          {[...bySource.entries()].map(([name, group]) => {
            const source = group[0].source;
            // Searching shows every hit — collapse state applies when idle.
            const isOpen = query.trim() !== "" || !collapsed.has(name);
            const totals = sourceCounts(source);
            const unmatchedTotal = source.folders.reduce(
              (sum, f) => sum + f.unmatched_pdfs,
              0,
            );
            return (
              <section key={name} role="treeitem" aria-expanded={isOpen}>
                <div
                  className="group flex h-8 cursor-pointer items-center gap-1.5 border-y bg-zinc-100 pl-1 pr-2.5 text-xs font-medium text-muted-foreground"
                  onClick={() => toggleCollapsed(name)}
                >
                  {isOpen ? (
                    <ChevronDown className="size-3.5 shrink-0" />
                  ) : (
                    <ChevronRight className="size-3.5 shrink-0" />
                  )}
                  {isOpen ? (
                    <FolderOpen className="size-3.5 shrink-0 text-muted-foreground/80" />
                  ) : (
                    <Folder className="size-3.5 shrink-0 text-muted-foreground/80" />
                  )}
                  <span
                    className="select-text truncate"
                    onDoubleClick={(e) => {
                      e.stopPropagation();
                      selectText(e.currentTarget);
                    }}
                  >
                    {name}
                  </span>
                  <span className="min-w-0 flex-1" />
                  {source.warnings.length > 0 && (
                    <Hint
                      tip={
                        <span className="block max-w-64">
                          {source.warnings.length} structural warning
                          {source.warnings.length > 1 ? "s" : ""} — naming or
                          layout oddities noticed while reading this zip. They
                          never block verification.
                          {source.warnings.map((w, i) => (
                            <span key={i} className="mt-1 block text-background/80">
                              • {w}
                            </span>
                          ))}
                        </span>
                      }
                    >
                      <span className="flex shrink-0 items-center gap-0.5 text-amber-700">
                        <AlertTriangle className="size-3" />
                        {source.warnings.length}
                      </span>
                    </Hint>
                  )}
                  <SourceStatus source={source} />
                  {/* Aggregate counts only when the children are hidden —
                      expanded, each folder row carries its own. */}
                  {!isOpen && (totals || unmatchedTotal > 0) && (
                    <CountBadges counts={totals} unmatched={unmatchedTotal} />
                  )}
                  {source.deletable && (
                    <button
                      className="rounded p-0.5 opacity-0 transition-opacity hover:bg-destructive/10 hover:text-destructive focus-visible:opacity-100 group-hover:opacity-100"
                      title={`Remove ${name}…`}
                      onClick={(e) => {
                        e.stopPropagation();
                        setToDelete(source);
                      }}
                    >
                      <Trash2 className="size-3.5" />
                    </button>
                  )}
                </div>
                {isOpen && (
                  <ul role="group">
                    {group.map(({ folder }) => {
                      const active =
                        selected?.batch === source.batch &&
                        selected?.entity === folder.entity;
                      return (
                        <li key={folder.folder} role="treeitem" aria-selected={active}>
                          <button
                            data-folder={folder.folder}
                            className={cn(
                              // pl aligns the child name under the parent's
                              // folder icon (2px active border + 22px = 24px,
                              // the parent's pl-1 + chevron + gap).
                              "flex h-8 w-full items-center gap-2 border-l-2 border-transparent py-0 pl-[22px] pr-2.5 text-left transition-colors hover:bg-accent",
                              active && "border-blue-600 bg-blue-100/70 hover:bg-blue-100",
                            )}
                            title={`${folder.folder} — ${folder.pdfs} PDF${folder.pdfs === 1 ? "" : "s"}${folder.workbooks > 1 ? `, ${folder.workbooks} workbooks` : ""}`}
                            onClick={() => onSelect(source.batch, folder.entity)}
                            onDoubleClick={(e) =>
                              selectText(e.currentTarget.querySelector("[data-name]"))
                            }
                          >
                            <span
                              data-name
                              className="min-w-0 flex-1 select-text truncate text-[12px]"
                            >
                              {folder.folder}
                            </span>
                            <FolderStatus folder={folder} />
                          </button>
                        </li>
                      );
                    })}
                  </ul>
                )}
              </section>
            );
          })}
          {visible.length === 0 && (
            <div className="flex items-center gap-2 p-4 text-[13px] text-muted-foreground">
              {loading ? (
                <>
                  <Loader2 className="size-3.5 animate-spin" /> Loading batches…
                </>
              ) : loadError ? (
                "Couldn't load your batches."
              ) : items.length === 0 ? (
                "No sources yet — upload batch zips below or drop them here."
              ) : (
                "No folder matches the search."
              )}
            </div>
          )}
        </div>
      </ScrollArea>
      <div className="border-t p-2.5">
        <input
          ref={fileInput}
          type="file"
          multiple
          accept=".zip"
          hidden
          onChange={(e) => {
            const files = Array.from(e.target.files ?? []);
            void doUpload(files.map((file) => ({ file, path: file.name })));
            e.target.value = "";
          }}
        />
        <Button
          className="w-full"
          size="sm"
          disabled={busy}
          onClick={() => fileInput.current?.click()}
        >
          {busy ? (
            <Loader2 className="size-4 animate-spin" />
          ) : (
            <UploadCloud className="size-4" />
          )}
          {busy ? "Uploading…" : "Upload zip files"}
        </Button>
        <div className="mt-1.5 text-center text-[11px] text-muted-foreground">
          or drag &amp; drop zips / folders
        </div>
      </div>
      {dragging && (
        <div className="pointer-events-none absolute inset-0 z-10 grid place-items-center border-2 border-dashed border-primary bg-primary/10 font-semibold text-primary">
          <span className="flex items-center gap-2">
            <FolderUp className="size-5" /> Drop zips or batch folders
          </span>
        </div>
      )}
      <AlertDialog open={toDelete != null} onOpenChange={(open) => !open && setToDelete(null)}>
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>Remove {toDelete?.name}?</AlertDialogTitle>
            <AlertDialogDescription>
              This deletes the uploaded zip and its verification results from
              this tool. Your original files are untouched, and re-uploading
              the batch re-verifies it quickly from cache.
            </AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel>Cancel</AlertDialogCancel>
            <AlertDialogAction
              className="bg-destructive text-white hover:bg-destructive/90"
              onClick={() => void confirmDelete()}
            >
              Remove
            </AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </aside>
  );
}

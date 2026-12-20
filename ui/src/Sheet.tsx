// Middle panel: the spreadsheet. One invoice group = two subrows — the
// Excel ledger values and the raw values extracted from the paired PDF.
// TanStack Table drives sorting + the single global search (per-column
// filters are heavy UI for four columns); TanStack Virtual keeps the sheet
// indifferent to batch size. Row click opens the PDF; cell click also
// activates that field's explanation + highlight.

import {
  ColumnDef,
  getCoreRowModel,
  getFilteredRowModel,
  getSortedRowModel,
  Row,
  SortingState,
  useReactTable,
} from "@tanstack/react-table";
import { useVirtualizer } from "@tanstack/react-virtual";
import {
  ArrowDown,
  ArrowUp,
  ArrowUpDown,
  ChevronDown,
  ChevronRight,
  CircleCheck,
  CircleX,
  Folder,
  List,
  Loader2,
  Search,
} from "lucide-react";
import { useEffect, useMemo, useRef, useState } from "react";
import { Badge } from "@/components/ui/badge";
import { Hint } from "@/components/ui/hint";
import { Input } from "@/components/ui/input";
import { cn } from "@/lib/utils";
import {
  Field,
  FIELD_META,
  FIELDS,
  FolderPayload,
  GroupRow,
  money,
  normalizedExtracted,
} from "./api";
import { FolderNotices, guessState, RecordNotice, severalPdfsOf } from "./Unmatched";

// The UI knows two states: a cell/row either matches or needs review
// (mismatched OR not found — both mean a human looks). The pipeline's
// three-way triage collapses accordingly.
type SheetState = "match" | "review" | "pending";
type StateFilter = "all" | "match" | "review";

interface Props {
  payload: FolderPayload;
  sourceName: string;
  processing: boolean;
  jobError: string | null;
  selectedGroup: string | null;
  activeField: Field | null;
  onSelect: (group: GroupRow, field: Field | null) => void;
  onVisibleChange: (ids: string[]) => void;
  searchRef: React.RefObject<HTMLInputElement | null>;
  selectedPdf: string | null; // unmatched PDF open in the viewer
  onSelectPdf: (member: string) => void;
}

// Column widths follow FIELDS order: Invoice #, Invoice Date, Amount, Vendor.
const GRID = "grid grid-cols-[minmax(110px,1.1fr)_minmax(95px,0.9fr)_minmax(110px,1fr)_minmax(140px,1.5fr)]";

function sortValue(group: GroupRow, key: Field): string | number {
  if (key === "amount") return Number(group.excel.amount);
  if (key === "date") return group.excel.date;
  if (key === "vendor") return group.excel.vendor.toLowerCase();
  return group.excel.invoice_no.toLowerCase();
}

function matchesQuery(group: GroupRow, query: string): boolean {
  const needle = query.toLowerCase().trim();
  if (!needle) return true;
  const extracted = group.result
    ? FIELDS.map((f) => group.result!.verdicts[f]?.text ?? "")
    : [];
  return [
    group.excel.date,
    group.excel.vendor,
    group.excel.invoice_no,
    group.excel.amount,
    group.pdf_name ?? "",
    group.payee_code,
    ...extracted,
  ]
    .join(" ")
    .toLowerCase()
    .includes(needle);
}

// A cell is a match only when the verdict matched WITH verified-band
// confidence — a below-band match (AP-decorated id, month-only date, weak
// vendor score) still needs human eyes, no assumptions.
function cellNeedsReview(verdict: { verdict: string; confidence: number } | undefined): boolean {
  if (!verdict) return false; // pending — not yet reviewable
  return verdict.verdict !== "match" || verdict.confidence < 0.9;
}

function stateOf(group: GroupRow): SheetState {
  // A record the pipeline can't verify (no PDF, or rows that disagree) needs
  // a human now — it will never get a result (ADR 0020).
  if (!group.verifiable) return "review";
  if (!group.result) return "pending";
  // Any red cell means the row needs a human — including vendor, which the
  // pipeline's triage deliberately treats as a soft flag.
  const clean =
    group.result.triage === "verified" &&
    !cellNeedsReview(group.result.verdicts.vendor) &&
    guessState(group) !== "unconfirmed";
  return clean ? "match" : "review";
}

/** Number cell of a record whose guessed PDF doesn't print its number reads
 * red even when a deep tier matched (e.g. INV stripped) — the file is
 * unproven. */
function fieldNeedsReview(group: GroupRow, field: Field): boolean {
  const verdict = group.result?.verdicts[field];
  if (field === "invoice_no" && guessState(group) === "unconfirmed") return true;
  return cellNeedsReview(verdict);
}

// Minimal ink: review rows get a thin red left edge; matched rows carry no
// extra color at all.
const ROW_EDGE: Record<SheetState, string> = {
  match: "border-l-transparent",
  review: "border-l-red-500",
  pending: "border-l-transparent",
};

// Per-cell: match reads muted like any extracted value; review reads red —
// whether the value disagreed, wasn't found, or matched below the verified
// band, a human checks it. Weight/size stay identical to the Excel value so
// the two lines compare glyph-for-glyph; only the color changes.
const REVIEW_CELL = "text-red-700";
const PENDING_CELL = "text-muted-foreground/60";

export function Sheet({
  payload,
  sourceName,
  processing,
  jobError,
  selectedGroup,
  activeField,
  onSelect,
  onVisibleChange,
  searchRef,
  selectedPdf,
  onSelectPdf,
}: Props) {
  const [query, setQuery] = useState("");
  const [stateFilter, setStateFilter] = useState<StateFilter>("all");
  const [sorting, setSorting] = useState<SortingState>([]);
  const [expanded, setExpanded] = useState<Set<string>>(new Set());
  const scrollRef = useRef<HTMLDivElement>(null);

  // Search text and expanded rows are folder-specific, so they clear on folder
  // change. The match/review filter is a viewing mode the reviewer sets once
  // and keeps while scanning folder to folder (e.g. jumping through only the
  // rows needing review) — so it deliberately persists.
  useEffect(() => {
    setQuery("");
    setExpanded(new Set());
  }, [payload.batch, payload.entity]);

  const data = useMemo(
    () =>
      payload.groups.filter(
        (g) => stateFilter === "all" || stateOf(g) === stateFilter,
      ),
    [payload.groups, stateFilter],
  );

  const columns = useMemo<ColumnDef<GroupRow>[]>(
    () =>
      FIELDS.map((field) => ({
        id: field,
        accessorFn: (group: GroupRow) => sortValue(group, field),
      })),
    [],
  );

  const table = useReactTable({
    data,
    columns,
    state: { sorting, globalFilter: query },
    onSortingChange: setSorting,
    onGlobalFilterChange: setQuery,
    globalFilterFn: (row: Row<GroupRow>, _id: string, value: unknown) =>
      matchesQuery(row.original, String(value ?? "")),
    getCoreRowModel: getCoreRowModel(),
    getSortedRowModel: getSortedRowModel(),
    getFilteredRowModel: getFilteredRowModel(),
  });
  const rows = table.getRowModel().rows;

  useEffect(() => {
    onVisibleChange(rows.map((r) => r.original.group_id));
  }, [rows, onVisibleChange]);

  const virtualizer = useVirtualizer({
    count: rows.length,
    getScrollElement: () => scrollRef.current,
    estimateSize: () => 60,
    overscan: 10,
  });

  const counts = useMemo(() => {
    const c: Record<SheetState | "all", number> = {
      all: payload.groups.length,
      match: 0,
      review: 0,
      pending: 0,
    };
    for (const g of payload.groups) c[stateOf(g)] += 1;
    return c;
  }, [payload.groups]);

  // Compact icon toggles (was labeled pills): each carries its live count and
  // a tooltip; color lives in the icon so the meaning reads even when idle.
  const chips: {
    value: StateFilter;
    icon: typeof List;
    count: number;
    title: string;
    activeClass: string;
    iconClass: string;
  }[] = [
    {
      value: "all",
      icon: List,
      count: counts.all,
      title: "Show every invoice in this folder. This choice stays on as you move between folders.",
      activeClass: "border-blue-400 bg-blue-50 text-blue-900",
      iconClass: "text-muted-foreground",
    },
    {
      value: "review",
      icon: CircleX,
      count: counts.review,
      title: "Show only invoices that need a human check — a value disagrees with the PDF, wasn't found, or couldn't be confirmed. Stays on across folders.",
      activeClass: "border-red-400 bg-red-50 text-red-900",
      iconClass: "text-red-700",
    },
    {
      value: "match",
      icon: CircleCheck,
      count: counts.match,
      title: "Show only invoices fully confirmed against their PDF. Stays on across folders.",
      activeClass: "border-emerald-400 bg-emerald-50 text-emerald-900",
      iconClass: "text-emerald-700",
    },
  ];

  return (
    <div className="flex h-full min-h-0 flex-col">
      <FolderNotices payload={payload} selectedPdf={selectedPdf} onSelectPdf={onSelectPdf} />
      {jobError && (
        <div
          className="border-b border-destructive/30 bg-destructive/10 px-3 py-1.5 text-[12px] text-destructive"
          role="alert"
          title={jobError}
        >
          ⛔ Verification of this batch didn't finish — some results below may be
          incomplete. Remove and re-upload the batch to try again.
        </div>
      )}
      {/* One toolbar, same height as the file-list toolbar: the breadcrumb
          locates the ledger on the left; search + state toggles sit on the
          right. */}
      <div className="flex h-11 items-center gap-2 border-b bg-card px-2.5">
        <nav
          aria-label="Breadcrumb"
          className="flex min-w-0 flex-1 items-center gap-1 text-[13px] text-muted-foreground"
        >
          <Folder className="size-3.5 shrink-0" />
          <span className="select-text truncate">{sourceName}</span>
          <ChevronRight className="size-3 shrink-0 text-muted-foreground/60" />
          <span className="select-text truncate text-foreground">
            {payload.folder}
          </span>
        </nav>
        {processing && (
          <span
            className="flex shrink-0 items-center gap-1 text-xs text-amber-700"
            title="Checking these invoices against their PDFs. Results fill in as it finishes."
          >
            <Loader2 className="size-3 animate-spin" /> verifying…
          </span>
        )}
        <div className="relative shrink-0">
          <Search className="pointer-events-none absolute left-2.5 top-1/2 size-3.5 -translate-y-1/2 text-muted-foreground" />
          <Input
            ref={searchRef}
            type="search"
            placeholder="Search"
            className="h-8 w-40 pl-8 text-[13px]"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            aria-label="Search all columns"
            title="Search by invoice number, date, amount, vendor, or file name"
          />
          {query === "" && (
            <kbd className="pointer-events-none absolute right-1.5 top-1/2 -translate-y-1/2 select-none rounded border bg-muted px-1 text-[10px] font-medium text-muted-foreground/80">
              /
            </kbd>
          )}
        </div>
        <div className="flex shrink-0 items-center gap-0.5">
          {chips.map(({ value, icon: Icon, count, title, activeClass, iconClass }) => (
            <Hint
              key={value}
              tip={title}
              render={
                <button
                  type="button"
                  aria-pressed={stateFilter === value}
                  className={cn(
                    "flex items-center gap-1 rounded-md border px-1.5 py-1 text-xs tabular-nums transition-colors hover:bg-accent",
                    stateFilter === value
                      ? cn("font-semibold", activeClass)
                      : "border-transparent text-muted-foreground",
                  )}
                  onClick={() => setStateFilter(value)}
                />
              }
            >
              <Icon className={cn("size-3.5", iconClass)} />
              {count}
            </Hint>
          ))}
        </div>
      </div>
      <div
        ref={scrollRef}
        className="min-h-0 flex-1 overflow-auto overscroll-contain bg-card"
      >
        <div
          className={cn(
            GRID,
            "sticky top-0 z-10 border-b border-l-4 border-l-transparent bg-muted/95 backdrop-blur",
          )}
        >
          {FIELDS.map((field) => {
            const column = table.getColumn(field)!;
            const dir = column.getIsSorted();
            return (
              <Hint
                key={field}
                tip={`Click to sort by ${FIELD_META[field].label}. The colored dot is this field's highlight color in the invoice.`}
                render={
                  <button
                    className="group flex items-center gap-1.5 px-2.5 py-1.5 text-left text-[12px] font-semibold"
                    onClick={column.getToggleSortingHandler()}
                  />
                }
              >
                <span
                  className="size-2 shrink-0 rounded-[3px]"
                  style={{ background: FIELD_META[field].color }}
                />
                {FIELD_META[field].label}
                {dir === "asc" ? (
                  <ArrowUp className="size-3" />
                ) : dir === "desc" ? (
                  <ArrowDown className="size-3" />
                ) : (
                  <ArrowUpDown className="size-3 text-muted-foreground/50 transition-colors group-hover:text-muted-foreground" />
                )}
              </Hint>
            );
          })}
        </div>
        <div className="relative" style={{ height: virtualizer.getTotalSize() }}>
          {virtualizer.getVirtualItems().map((virtualRow) => {
            const row = rows[virtualRow.index];
            const group = row.original;
            const isSelected = group.group_id === selectedGroup;
            const negative = group.excel.amount.startsWith("-");
            const t = stateOf(group);
            const isExpanded = expanded.has(group.group_id);
            return (
              <div
                key={row.id}
                data-index={virtualRow.index}
                data-group={group.group_id}
                ref={virtualizer.measureElement}
                className={cn(
                  "absolute left-0 top-0 w-full cursor-pointer border-b border-l-4 transition-colors",
                  ROW_EDGE[t],
                  isSelected ? "bg-blue-100/70" : "hover:bg-accent/50",
                )}
                style={{ transform: `translateY(${virtualRow.start}px)` }}
                onClick={() => onSelect(group, null)}
              >
                <div className={cn(GRID, "grid-rows-[auto_auto]")}>
                  {/* One wrapper per column spans both subrows via subgrid:
                      a single click target and a single selection box, while
                      the Excel/extracted lines stay row-aligned across
                      columns. Identical type in both lines — the whole point
                      is comparing them at a glance. */}
                  {FIELDS.map((field) => {
                    const verdict = group.result?.verdicts[field];
                    return (
                      <Hint
                        key={field}
                        tip={
                          !group.verifiable
                            ? "Not checked against a PDF — see the note under this invoice"
                            : group.result == null
                            ? "Still checking this invoice…"
                            : fieldNeedsReview(group, field)
                              ? "Needs your review — click to see why"
                              : "Confirmed against the invoice — click to see the evidence"
                        }
                        render={
                          <div
                            className={cn(
                              "row-span-2 grid grid-rows-subgrid",
                              activeField === field &&
                                isSelected &&
                                "rounded-sm outline outline-2 -outline-offset-2 outline-blue-600",
                            )}
                            onClick={(e) => {
                              e.stopPropagation();
                              onSelect(group, field);
                            }}
                          />
                        }
                      >
                        <div className="break-words px-2.5 pt-1.5 text-[13px]">
                          {field === "amount" ? (
                            <span className={cn(negative && "font-semibold text-violet-700")}>
                              {money(group.excel.amount)}
                              {negative && (
                                <Badge
                                  className="ml-1.5 h-4 bg-violet-100 px-1 text-[11px] font-bold text-violet-800"
                                  title="Credit memo — a negative amount (money owed back), not a charge"
                                >
                                  credit
                                </Badge>
                              )}
                              {group.rows.length > 1 && (
                                <button
                                  className="ml-2 inline-flex items-center text-[11px] text-blue-700 hover:underline"
                                  title="See the individual ledger rows that add up to this total"
                                  onClick={(e) => {
                                    e.stopPropagation();
                                    setExpanded((s) => {
                                      const next = new Set(s);
                                      if (next.has(group.group_id)) next.delete(group.group_id);
                                      else next.add(group.group_id);
                                      return next;
                                    });
                                  }}
                                >
                                  Σ of {group.rows.length} rows
                                  {isExpanded ? (
                                    <ChevronDown className="size-3" />
                                  ) : (
                                    <ChevronRight className="size-3" />
                                  )}
                                </button>
                              )}
                            </span>
                          ) : (
                            group.excel[field]
                          )}
                        </div>
                        {/* Extracted line — absent for a record that is never
                            checked against a PDF; its note says why. */}
                        {group.verifiable && (
                          <div
                            className={cn(
                              "break-words px-2.5 pb-1.5 pt-0.5 text-[13px] text-muted-foreground",
                              group.result == null
                                ? PENDING_CELL
                                : fieldNeedsReview(group, field) && REVIEW_CELL,
                            )}
                          >
                            {(() => {
                              if (group.result == null) return "…";
                              const normalized = verdict
                                ? normalizedExtracted(field, group.excel[field], verdict)
                                : null;
                              if (normalized == null)
                                return "NOT FOUND";
                              return field === "amount" && /^-?\d+(\.\d+)?$/.test(normalized)
                                ? money(normalized)
                                : normalized;
                            })()}
                          </div>
                        )}
                      </Hint>
                    );
                  })}
                  <RecordNotice group={group} severalPdfs={severalPdfsOf(group, payload) != null} />
                </div>
                {isExpanded && (
                  <div className="border-t bg-muted/40 py-1 pl-6 pr-3 text-xs text-muted-foreground">
                    <table>
                      <tbody>
                        {group.rows.map((r) => (
                          <tr key={`${r.workbook}:${r.row_idx}`}>
                            <td className="pr-4">
                              {r.workbook.replace(/\.xlsx$/i, "")} r{r.row_idx}
                            </td>
                            <td className="pr-4">{r.property}</td>
                            <td className="pr-4">{r.expense_account}</td>
                            <td className="text-right tabular-nums">{money(r.amount)}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </div>
            );
          })}
        </div>
        {rows.length === 0 && (
          <div className="p-5 text-muted-foreground">Nothing matches this filter.</div>
        )}
      </div>
    </div>
  );
}

// Pre-flight findings, surfaced where they occur (ADR 0020). Nothing here
// stops verification — every invoice that can be verified is; these pieces
// tell the reviewer what still needs a human:
//   · one amber folder notice: PDFs with no matching ledger record, records
//     matched by several PDFs — every PDF listed one per line and one click
//     away from the viewer — and any other folder-level problem;
//   · a line under a record: its guessed PDF — paired by content (green; red
//     only if verification stops confirming it) — or, in red, no matching
//     PDF, several PDFs, a PDF that prints another record's number (a swap
//     hint), or rows that disagree;
//   · the viewer pane for a record without a single PDF.

import { useEffect, useRef, useState } from "react";
import { FileQuestion, FileText, Link2, TriangleAlert } from "lucide-react";
import { Hint } from "@/components/ui/hint";
import { cn } from "@/lib/utils";
import { FolderPayload, GroupRow } from "./api";

export const fileName = (member: string): string => member.split("/").pop() ?? member;

/** Guessed-PDF state of a group, or null when its PDF wasn't guessed. */
export function guessState(group: GroupRow): "confirmed" | "unconfirmed" | "pending" | null {
  if (group.tier !== "guess") return null;
  if (!group.result) return "pending";
  return group.result.evidence.guess_confirmed ? "confirmed" : "unconfirmed";
}

// ---------------------------------------------------------------------------
// Folder notices

/** Every PDF a folder notice offers for a manual check (the ?p= deep link). */
export function checkablePdfs(payload: FolderPayload): string[] {
  return [
    ...payload.preflight.orphan_pdfs,
    ...payload.preflight.multi_pdf_groups.flatMap((m) => m.pdfs),
  ];
}

/** The PDFs matching a record, when more than one does; otherwise null. */
export function severalPdfsOf(group: GroupRow, payload: FolderPayload): string[] | null {
  if (group.pdf != null) return null;
  return (
    payload.preflight.multi_pdf_groups.find((m) => m.invoice_no === group.invoice_no)?.pdfs ??
    null
  );
}

function PdfLink({
  member,
  selected,
  onSelect,
  tone = "amber",
}: {
  member: string;
  selected: boolean;
  onSelect: (member: string) => void;
  tone?: "amber" | "plain";
}) {
  return (
    <li>
      <button
        type="button"
        className={cn(
          "inline-flex items-center gap-1.5 rounded px-1 py-0.5 text-left text-blue-700 hover:underline",
          tone === "amber" && "hover:bg-amber-100",
          tone === "plain" && "hover:bg-muted",
          selected && "bg-blue-100 font-medium text-blue-900 hover:bg-blue-100",
        )}
        aria-current={selected || undefined}
        onClick={() => onSelect(member)}
        title="Open this PDF in the viewer"
      >
        <FileText className="size-3.5 shrink-0" />
        {fileName(member)}
      </button>
    </li>
  );
}

function Section({ title, children }: { title: React.ReactNode; children?: React.ReactNode }) {
  return (
    <div>
      <div className="flex items-start gap-1.5 font-medium">
        <TriangleAlert className="mt-px size-3.5 shrink-0 text-amber-600" />
        <span className="min-w-0 break-words">{title}</span>
      </div>
      {children}
    </div>
  );
}

/** One amber notice for everything in a folder that needs a manual check:
 * PDFs with no ledger record, records matched by several PDFs, and any other
 * pre-flight problem (ledger total check, ambiguous pairing, …). */
export function FolderNotices({
  payload,
  selectedPdf,
  onSelectPdf,
}: {
  payload: FolderPayload;
  selectedPdf: string | null;
  onSelectPdf: (member: string) => void;
}) {
  const p = payload.preflight;
  const n = p.orphan_pdfs.length;
  // Fade the bottom edge only while more of the list is hidden below.
  const scroller = useRef<HTMLDivElement>(null);
  const [moreBelow, setMoreBelow] = useState(false);
  useEffect(() => {
    const el = scroller.current;
    if (!el) return;
    const update = () => setMoreBelow(el.scrollTop + el.clientHeight < el.scrollHeight - 2);
    update();
    const observer = new ResizeObserver(update);
    observer.observe(el);
    el.addEventListener("scroll", update, { passive: true });
    return () => {
      observer.disconnect();
      el.removeEventListener("scroll", update);
    };
  }, [payload]);
  if (n === 0 && p.multi_pdf_groups.length === 0 && p.hard_failures.length === 0) return null;
  const links = (members: string[]) => (
    <ul className="mt-0.5 ml-4 space-y-0.5">
      {members.map((member) => (
        <PdfLink
          key={member}
          member={member}
          selected={member === selectedPdf}
          onSelect={onSelectPdf}
        />
      ))}
    </ul>
  );
  return (
    // Padding sits outside the scroll box, so a long list never runs into the
    // notice's bottom edge.
    <div
      className="border-b border-amber-300/70 bg-amber-50 px-3 pt-2 pb-3 text-[12px] text-amber-950"
      role="status"
    >
      <div
        ref={scroller}
        className={cn(
          "max-h-52 space-y-1.5 overflow-y-auto",
          moreBelow && "[mask-image:linear-gradient(to_bottom,black_calc(100%-1.75rem),transparent)]",
        )}
      >
        {n > 0 && (
          <Section
            title={`${n} PDF${n === 1 ? "" : "s"} ${n === 1 ? "has" : "have"} no matching record in the ledger:`}
          >
            {links(p.orphan_pdfs)}
          </Section>
        )}
        {p.multi_pdf_groups.map((group) => (
          <Section
            key={group.invoice_no}
            title={
              <>
                Record <span className="tabular-nums">{group.invoice_no}</span> matches more than
                one PDF:
              </>
            }
          >
            {links(group.pdfs)}
          </Section>
        ))}
        {/* Rare: ledger total check, ambiguous pairing, rows that disagree.
            Failed checksums are among these already. */}
        {p.hard_failures.map((problem) => (
          <Section key={problem} title={problem} />
        ))}
      </div>
    </div>
  );
}

// ---------------------------------------------------------------------------
// Record lines (one under a record's ledger values)

function RecordLine({
  tone,
  icon: Icon,
  tip,
  children,
}: {
  tone: "green" | "red";
  icon: typeof Link2;
  tip: string;
  children: React.ReactNode;
}) {
  return (
    <Hint
      tip={tip}
      render={
        <div
          className={cn(
            "col-span-4 flex min-w-0 items-center gap-1.5 px-2.5 pb-1.5 pt-0.5 text-[12px]",
            tone === "green" ? "text-emerald-700" : "text-red-700",
          )}
        />
      }
    >
      <Icon
        className={cn("size-3.5 shrink-0", tone === "green" ? "text-emerald-600" : "text-red-500")}
      />
      <span className="min-w-0 break-words">{children}</span>
    </Hint>
  );
}

/** The line under a record, or null when the record needs none. */
export function RecordNotice({
  group,
  severalPdfs = false,
}: {
  group: GroupRow;
  severalPdfs?: boolean;
}) {
  if (severalPdfs)
    return (
      <RecordLine
        tone="red"
        icon={TriangleAlert}
        tip={`More than one file name in this folder ends with “${group.invoice_no}”. Open each to decide which is right.`}
      >
        Several PDFs match this record
      </RecordLine>
    );
  if (group.pdf == null)
    return (
      <RecordLine
        tone="red"
        icon={TriangleAlert}
        tip={`No file name in this folder ends with “${group.invoice_no}”. Select the row to see the unmatched PDFs.`}
      >
        No matching PDF
      </RecordLine>
    );
  if (!group.verifiable)
    return (
      <RecordLine
        tone="red"
        icon={TriangleAlert}
        tip="This invoice's ledger rows don't agree on vendor, payee code or invoice date, so it wasn't checked against the PDF."
      >
        Not verified: ledger rows disagree on vendor, payee or date
      </RecordLine>
    );
  if (group.may_belong_to)
    return (
      <RecordLine
        tone="red"
        icon={TriangleAlert}
        tip={`This PDF prints “${group.may_belong_to}”, another record's invoice number, instead of “${group.invoice_no}”. The two files may be swapped.`}
      >
        PDF probably belongs to record {group.may_belong_to}
      </RecordLine>
    );
  const guess = guessState(group);
  if (guess === "confirmed")
    return (
      <RecordLine
        tone="green"
        icon={Link2}
        tip={`No file name ends with “${group.invoice_no}”, but this PDF prints it and its amount or vendor agrees.`}
      >
        Guessed PDF: {group.pdf_name}
      </RecordLine>
    );
  if (guess === "unconfirmed")
    return (
      <RecordLine
        tone="red"
        icon={Link2}
        tip={`This PDF was paired by its content, but verifying it no longer finds “${group.invoice_no}”. Check it's the right file.`}
      >
        Guessed PDF: {group.pdf_name}
      </RecordLine>
    );
  return null;
}

// ---------------------------------------------------------------------------
// Viewer states

export function NoPdfPane({
  group,
  unmatchedPdfs,
  onSelectPdf,
  severalPdfs = null,
}: {
  group: GroupRow;
  unmatchedPdfs: string[];
  onSelectPdf: (member: string) => void;
  severalPdfs?: string[] | null;
}) {
  if (severalPdfs)
    return (
      <div className="grid h-full place-items-center overflow-auto bg-muted/40 p-6 text-center">
        <div className="max-w-sm">
          <FileQuestion className="mx-auto size-8 text-muted-foreground/60" />
          <p className="mt-2 font-medium text-foreground">Several PDFs match this record</p>
          <p className="mt-1 text-xs text-muted-foreground">
            More than one file name ends with “{group.invoice_no}”.
          </p>
          <div className="mt-4 rounded-md border bg-card p-3 text-left">
            <ul className="space-y-0.5 text-[12px]">
              {severalPdfs.map((member) => (
                <PdfLink
                  key={member}
                  member={member}
                  selected={false}
                  onSelect={onSelectPdf}
                  tone="plain"
                />
              ))}
            </ul>
          </div>
        </div>
      </div>
    );
  return (
    <div className="grid h-full place-items-center overflow-auto bg-muted/40 p-6 text-center">
      <div className="max-w-sm">
        <FileQuestion className="mx-auto size-8 text-muted-foreground/60" />
        <p className="mt-2 font-medium text-foreground">No matching PDF</p>
        <p className="mt-1 text-xs text-muted-foreground">
          No file name ends with “{group.invoice_no}”.
        </p>
        {unmatchedPdfs.length > 0 && (
          <div className="mt-4 rounded-md border bg-card p-3 text-left">
            <p className="text-xs font-semibold text-muted-foreground">
              Unmatched PDFs in this folder — could it be one of these?
            </p>
            <ul className="mt-1.5 space-y-0.5 text-[12px]">
              {unmatchedPdfs.map((member) => (
                <PdfLink
                  key={member}
                  member={member}
                  selected={false}
                  onSelect={onSelectPdf}
                  tone="plain"
                />
              ))}
            </ul>
          </div>
        )}
      </div>
    </div>
  );
}

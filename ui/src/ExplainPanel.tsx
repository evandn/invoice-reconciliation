// Bottom-of-middle-panel explanation: why the verdict, what each reader (the
// embedded text layer and the recognition models) sees at the grounded region,
// the arithmetic evidence, and every place the Excel value appears in the PDF.

import { useQuery } from "@tanstack/react-query";
import { X } from "lucide-react";
import { Hint } from "@/components/ui/hint";
import { Skeleton } from "@/components/ui/skeleton";
import { cn } from "@/lib/utils";
import { api, Bbox, Field, FIELD_META, GroupRow, normalizedExtracted } from "./api";
import {
  diffChars,
  DiffChar,
  explainConfidence,
  explainInvoiceTier,
  explainLadder,
  explainVerdict,
} from "./explain";

interface Props {
  batch: string;
  group: GroupRow;
  field: Field;
  onJump: (page: number, bbox: Bbox) => void;
  onClose: () => void;
}

// The explanation uses the same two states as the spreadsheet: Match or
// Review — the sentence after the label carries the precise reason
// (disagreed, not found, or matched below the verified confidence band).
function stateLabel(verdict: { verdict: string; confidence: number }): {
  label: string;
  className: string;
} {
  return verdict.verdict === "match" && verdict.confidence >= 0.9
    ? { label: "Match", className: "text-emerald-700" }
    : { label: "Review", className: "text-red-700" };
}

// One glyph of a diff row: a changed character is bold red on a tint; an
// unchanged one renders plain. The row carries only its own characters, so
// the Excel and PDF rows stack independently without gap padding.
function diffChar(c: DiffChar, i: number) {
  return (
    <span
      key={i}
      className={cn(c.kind === "changed" && "rounded-sm bg-red-100 font-bold text-red-700")}
    >
      {c.ch}
    </span>
  );
}

export function ExplainPanel({ batch, group, field, onJump, onClose }: Props) {
  const verdict = group.result?.verdicts[field];
  const readsQuery = useQuery({
    queryKey: ["region-read", group.group_id, field],
    queryFn: () =>
      api.regionRead(batch, group.pdf!, verdict!.page!, verdict!.bbox!),
    enabled: !!group.pdf && !!verdict?.bbox && !!verdict.page,
    staleTime: Infinity,
  });
  const reads = readsQuery.data;

  const header = (
    <div className="flex items-center gap-2">
      <span
        className="size-2 shrink-0 rounded-[3px]"
        style={{ background: FIELD_META[field].color }}
      />
      <h3 className="min-w-0 flex-1 truncate text-[13px] font-semibold">
        {FIELD_META[field].label}
      </h3>
      <button
        className="rounded p-1 text-muted-foreground hover:bg-accent"
        onClick={onClose}
        title="Close this panel"
      >
        <X className="size-3.5" />
      </button>
    </div>
  );

  // Fills its resizable panel (drag the divider above to resize); tall content
  // scrolls here rather than reflowing the spreadsheet.
  const PANEL = "h-full overflow-y-auto overscroll-contain bg-card px-3.5 py-2.5";

  if (!group.result || !verdict) {
    return (
      <div className={PANEL}>
        {header}
        <p className="mt-1 text-muted-foreground">
          Not verified yet — this group is still being processed.
        </p>
      </div>
    );
  }

  const excelValue = group.excel[field];
  // Any review cell with a located, differing value gets a char-level diff —
  // the same Excel vs normalized-extracted comparison shown in the sheet — so
  // the exact difference is visible for every field, not just invoice numbers.
  const needsReview = verdict.verdict !== "match" || verdict.confidence < 0.9;
  const extracted = normalizedExtracted(field, excelValue, verdict);
  const diff =
    needsReview && extracted != null && extracted !== excelValue
      ? diffChars(excelValue, extracted)
      : null;
  const candidates = field === "vendor" ? (group.result.evidence.vendor_candidates ?? []) : [];

  return (
    <div className={PANEL}>
      {header}
      <p className="mt-1">
        <strong className={stateLabel(verdict).className}>
          {stateLabel(verdict).label}
        </strong>{" "}
        ({explainConfidence(verdict)}, {verdict.confidence.toFixed(2)}) —{" "}
        {explainVerdict(field, verdict)}
      </p>

      {diff && (
        // Excel on top, PDF below on its own line, so the reviewer reads the
        // two values one under the other; each row highlights only the
        // characters that differ from the other side.
        <div className="mt-1 font-mono text-[13px] leading-snug">
          <div className="flex gap-2">
            <span className="w-10 shrink-0 text-muted-foreground">Excel</span>
            <span>{diff.a.map(diffChar)}</span>
          </div>
          <div className="flex gap-2">
            <span className="w-10 shrink-0 text-muted-foreground">PDF</span>
            <span>{diff.b.map(diffChar)}</span>
          </div>
        </div>
      )}

      <table className="mt-1.5 w-full text-[12px]">
        <tbody className="[&_th]:w-[130px] [&_th]:whitespace-nowrap [&_th]:py-0.5 [&_th]:pr-3 [&_th]:text-left [&_th]:align-top [&_th]:font-semibold [&_th]:text-muted-foreground [&_td]:break-words [&_td]:py-0.5">
          <tr>
            <Hint tip="The value from your Excel ledger" render={<th />}>
              Excel value
            </Hint>
            <td>{excelValue}</td>
            <td className="w-[90px]" />
          </tr>
          <tr>
            <Hint tip="Text stored inside the PDF file itself" render={<th />}>
              Text layer
            </Hint>
            <td>
              {verdict.bbox ? (
                readsQuery.isPending ? (
                  <Skeleton className="h-4 w-32" />
                ) : reads ? (
                  reads.native.text || (
                    <em className="text-muted-foreground/70">no text at this spot</em>
                  )
                ) : (
                  <em
                    className="text-muted-foreground/70"
                    title={String(readsQuery.error ?? "")}
                  >
                    couldn't read this spot
                  </em>
                )
              ) : (
                (verdict.text ?? <em className="text-muted-foreground/70">nothing grounded</em>)
              )}
            </td>
            <td />
          </tr>
          {reads?.engines.map((engine, i) => (
            <tr key={i}>
              <Hint
                tip="An independent automated read of this exact spot. We compare two so a single misread doesn't slip through; the percentage is how sure that read is."
                render={<th />}
              >
                Model {i + 1}
              </Hint>
              <td>
                {engine.text || <em className="text-muted-foreground/70">nothing read</em>}
              </td>
              <td className="whitespace-nowrap pl-2 text-muted-foreground">
                {engine.conf != null ? `conf ${(engine.conf * 100).toFixed(1)}%` : ""}
              </td>
            </tr>
          ))}
          {field === "amount" && (
            <tr>
              <Hint
                tip="How the group's total was checked against the amounts printed in the invoice"
                render={<th />}
              >
                Arithmetic
              </Hint>
              <td colSpan={2}>
                {explainLadder(group.result.ladder_step)}{" "}
                {verdict.detail && `(${verdict.detail})`}
              </td>
            </tr>
          )}
          {field === "invoice_no" && verdict.verdict === "match" && (
            <tr>
              <Hint
                tip="How the printed invoice number lines up with the ledger's — matched exactly, or matched after ignoring a formatting difference"
                render={<th />}
              >
                Match tier
              </Hint>
              <td colSpan={2}>{explainInvoiceTier(verdict.detail)}</td>
            </tr>
          )}
        </tbody>
      </table>

      {candidates.length > 0 && (
        <div className="mt-2">
          <h4
            className="text-xs font-semibold text-muted-foreground"
            title="The names printed on the invoice that came closest to the ledger's vendor. A higher number means a closer match. Click one to jump to it."
          >
            Closest vendor lines seen
          </h4>
          <ul className="ml-4 list-disc text-[12px]">
            {candidates.map((candidate, index) => (
              <li key={index}>
                <button
                  className="text-blue-700 underline-offset-2 hover:underline disabled:text-muted-foreground disabled:no-underline"
                  disabled={!candidate.bbox || !candidate.page}
                  title="Jump to this line in the invoice"
                  onClick={() =>
                    candidate.bbox &&
                    candidate.page &&
                    onJump(candidate.page, candidate.bbox)
                  }
                >
                  “{candidate.text}”
                </button>{" "}
                closeness {candidate.score.toFixed(0)}
              </li>
            ))}
          </ul>
        </div>
      )}

      {verdict.excel_hits.length > 0 && (
        <div className="mt-2">
          <h4 className="text-xs font-semibold text-muted-foreground">
            Where the Excel value appears in the PDF
          </h4>
          <ul className="ml-4 list-disc text-[12px]">
            {verdict.excel_hits.map((hit, index) => (
              <li key={index}>
                <button
                  className="text-blue-700 underline-offset-2 hover:underline"
                  title="Jump to this spot in the invoice"
                  onClick={() => onJump(hit.page, hit.bbox)}
                >
                  page {hit.page}
                </button>{" "}
                {hit.note || "exact value printed here"}
              </li>
            ))}
          </ul>
          <p className="mt-1 text-[11px] text-amber-700">
            Dashed yellow boxes in the viewer — use them to judge where the
            ledger entry came from and which side is right.
          </p>
        </div>
      )}
    </div>
  );
}

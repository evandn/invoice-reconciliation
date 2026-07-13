// Bottom-of-middle-panel explanation: why the verdict, what every reader
// (native text layer, RapidOCR, Tesseract) sees at the grounded region, the
// arithmetic evidence, and every place the Excel value appears in the PDF.

import { useQuery } from "@tanstack/react-query";
import { X } from "lucide-react";
import { Skeleton } from "@/components/ui/skeleton";
import { cn } from "@/lib/utils";
import { api, Bbox, Field, FIELD_META, GroupRow, normalizedExtracted } from "./api";
import {
  diffChars,
  explainConfidence,
  explainInvoiceTier,
  explainLadder,
  explainRoute,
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
        {FIELD_META[field].label} — {group.excel.vendor}
      </h3>
      <button
        className="rounded p-1 text-muted-foreground hover:bg-accent"
        onClick={onClose}
        title="Close"
      >
        <X className="size-3.5" />
      </button>
    </div>
  );

  // Fixed fraction: a quarter of the middle column, so switching fields or
  // longer explanations never reflow the spreadsheet; overflow scrolls here.
  const PANEL = "h-1/4 shrink-0 overflow-y-auto overscroll-contain border-t-2 bg-card px-3.5 py-2.5";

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
        <p className="mt-1 font-mono text-[13px]">
          Excel:{" "}
          {diff.a.map((c, i) => (
            <span
              key={i}
              className={cn(c.kind === "changed" && "rounded-sm bg-red-100 font-bold text-red-700")}
            >
              {c.ch}
            </span>
          ))}
          {"  →  PDF: "}
          {diff.b.map((c, i) => (
            <span
              key={i}
              className={cn(c.kind === "changed" && "rounded-sm bg-red-100 font-bold text-red-700")}
            >
              {c.ch}
            </span>
          ))}
        </p>
      )}

      <table className="mt-1.5 w-full text-[12.5px]">
        <tbody className="[&_th]:w-[130px] [&_th]:whitespace-nowrap [&_th]:py-0.5 [&_th]:pr-3 [&_th]:text-left [&_th]:align-top [&_th]:font-semibold [&_th]:text-muted-foreground [&_td]:break-words [&_td]:py-0.5">
          <tr>
            <th>Excel value</th>
            <td>{excelValue}</td>
            <td className="w-[90px]" />
          </tr>
          <tr>
            <th>Native text layer</th>
            <td>
              {verdict.bbox ? (
                readsQuery.isPending ? (
                  <Skeleton className="h-4 w-32" />
                ) : reads ? (
                  reads.native.text || (
                    <em className="text-muted-foreground/70">no native text at this spot</em>
                  )
                ) : (
                  String(readsQuery.error ?? "unavailable")
                )
              ) : (
                (verdict.text ?? <em className="text-muted-foreground/70">nothing grounded</em>)
              )}
            </td>
            <td />
          </tr>
          {reads?.engines.map((engine) => (
            <tr key={engine.engine}>
              <th>{engine.engine === "rapidocr" ? "OCR 1 (RapidOCR)" : "OCR 2 (Tesseract)"}</th>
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
              <th>Arithmetic</th>
              <td colSpan={2}>
                {explainLadder(group.result.ladder_step)}{" "}
                {verdict.detail && `(${verdict.detail})`}
              </td>
            </tr>
          )}
          {field === "invoice_no" && verdict.verdict === "match" && (
            <tr>
              <th>Match tier</th>
              <td colSpan={2}>{explainInvoiceTier(verdict.detail)}</td>
            </tr>
          )}
          <tr>
            <th>How it was read</th>
            <td colSpan={2}>
              {explainRoute(group.result.route)}
              {group.result.evidence.junk_markers &&
                " Mail-merge junk text detected; its labels are ignored."}
            </td>
          </tr>
          <tr>
            <th>Pairing</th>
            <td colSpan={2}>
              <code className="rounded bg-muted px-1 py-0.5 text-[11.5px]">
                {group.pdf_name ?? "no PDF"}
              </code>
              {group.tier === "punct" && " — paired after stripping trailing punctuation"}
            </td>
          </tr>
        </tbody>
      </table>

      {candidates.length > 0 && (
        <div className="mt-2">
          <h4 className="text-xs font-semibold text-muted-foreground">
            Closest vendor lines seen
          </h4>
          <ul className="ml-4 list-disc text-[12.5px]">
            {candidates.map((candidate, index) => (
              <li key={index}>
                <button
                  className="text-primary underline-offset-2 hover:underline disabled:text-muted-foreground disabled:no-underline"
                  disabled={!candidate.bbox || !candidate.page}
                  onClick={() =>
                    candidate.bbox &&
                    candidate.page &&
                    onJump(candidate.page, candidate.bbox)
                  }
                >
                  “{candidate.text}”
                </button>{" "}
                score {candidate.score.toFixed(0)}
                {candidate.method === "phonetic" && " (phonetic)"}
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
          <ul className="ml-4 list-disc text-[12.5px]">
            {verdict.excel_hits.map((hit, index) => (
              <li key={index}>
                <button
                  className="text-primary underline-offset-2 hover:underline"
                  onClick={() => onJump(hit.page, hit.bbox)}
                >
                  page {hit.page}
                </button>{" "}
                {hit.note || "exact value printed here"}
              </li>
            ))}
          </ul>
          <p className="mt-1 text-[11.5px] text-amber-700">
            Dashed yellow boxes in the viewer — use them to judge where the
            ledger entry came from and which side is right.
          </p>
        </div>
      )}
    </div>
  );
}

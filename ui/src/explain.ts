// Plain-language explanations for pipeline evidence — raw tier and ladder
// codes are unreadable to AP reviewers.

import { Field, FieldVerdict, GroupResult } from "./api";

const TIER_TEXT: Record<string, string> = {
  exact: "matches the printed number exactly",
  unicode: "matches after normalizing unusual dash characters in the print",
  case: "matches ignoring upper/lower case",
  separator: "matches ignoring spaces and dashes",
  punct: "the ledger id has trailing punctuation the PDF omits (AP decoration)",
  "paren-n": "the ledger's (N) dedupe suffix is not printed — base number matches",
  "dash-n": "the ledger's -N suffix is not printed — base number matches",
  prefix: "matches after removing a known prefix like INV-",
  "leading-zero": "matches ignoring leading zeros",
};

export function explainInvoiceTier(detail: string): string {
  return TIER_TEXT[detail] ?? detail;
}

export function explainLadder(step: number | null): string {
  if (step === 1)
    return "The group's total (sum of its ledger rows) is printed verbatim in the PDF.";
  if (step === 2)
    return "The total isn't printed, but every ledger row pays a distinct printed line item (subset billing).";
  if (step === 3)
    return "No printed amount equals the group total — the PDF's own total is shown for comparison.";
  return "The amount could not be checked.";
}

export function explainRoute(route: GroupResult["route"]): string {
  if (route === "digital") return "Digital PDF — text read directly from the file.";
  if (route === "scan") return "Scanned image — read independently by two OCR engines.";
  return "The PDF's text layer was gibberish — read by OCR instead.";
}

export function explainConfidence(v: FieldVerdict): string {
  if (v.confidence >= 0.9) return "high confidence";
  if (v.confidence >= 0.6) return "needs a light review";
  return "low confidence";
}

export function explainVerdict(field: Field, v: FieldVerdict): string {
  if (v.verdict === "match") {
    if (field === "invoice_no") return `Found in the PDF — ${explainInvoiceTier(v.detail)}.`;
    if (field === "vendor")
      return v.detail === "ocr-logo"
        ? "Vendor name read from the logo/wordmark by OCR."
        : v.detail === "ocr"
          ? "Vendor name read from the scan by OCR."
          : "Vendor name found in the PDF text.";
    if (field === "date")
      return v.detail === "month-only"
        ? "Only month and year are printed — matched at month level."
        : "The ledger date is printed in the PDF.";
    return "The expected value is printed in the PDF.";
  }
  if (v.verdict === "mismatch") return `The PDF disagrees with the ledger: ${v.detail}.`;
  return v.detail ? `Not confirmed — ${v.detail}.` : "Not confirmed in the PDF.";
}

export type DiffChar = { ch: string; kind: "same" | "changed" };

/** Character-level LCS diff so keyed-id discrepancies show *which* characters
 * differ (Smith Fire: 1011099 vs printed 10011099 — one inserted zero). Each
 * row carries only its own characters, with the changed ones flagged, so the
 * Excel and PDF rows stack cleanly on their own lines without gap padding. */
export function diffChars(a: string, b: string): { a: DiffChar[]; b: DiffChar[] } {
  const m = a.length;
  const n = b.length;
  const lcs: number[][] = Array.from({ length: m + 1 }, () => Array(n + 1).fill(0));
  for (let i = m - 1; i >= 0; i--)
    for (let j = n - 1; j >= 0; j--)
      lcs[i][j] = a[i] === b[j] ? lcs[i + 1][j + 1] + 1 : Math.max(lcs[i + 1][j], lcs[i][j + 1]);
  const outA: DiffChar[] = [];
  const outB: DiffChar[] = [];
  let i = 0;
  let j = 0;
  while (i < m && j < n) {
    if (a[i] === b[j]) {
      outA.push({ ch: a[i], kind: "same" });
      outB.push({ ch: b[j], kind: "same" });
      i++;
      j++;
    } else if (lcs[i + 1][j] >= lcs[i][j + 1]) {
      outA.push({ ch: a[i], kind: "changed" });
      i++;
    } else {
      outB.push({ ch: b[j], kind: "changed" });
      j++;
    }
  }
  while (i < m) outA.push({ ch: a[i++], kind: "changed" });
  while (j < n) outB.push({ ch: b[j++], kind: "changed" });
  return { a: outA, b: outB };
}

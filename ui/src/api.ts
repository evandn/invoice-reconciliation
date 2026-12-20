// Typed client for the visualization-only review API.

export type Bbox = [number, number, number, number]; // 0–1000 page-normalized
export type Field = "date" | "vendor" | "invoice_no" | "amount";
// Column order everywhere (sheet, keyboard 1–4, legend).
export const FIELDS: Field[] = ["invoice_no", "date", "amount", "vendor"];

export interface JobStatus {
  state: "queued" | "processing" | "done" | "error";
  done: number;
  total: number;
  unmatched_pdfs?: number; // PDFs with no ledger record (surfaced, never blocking)
  error?: string | null;
}

export interface StateCounts {
  match: number; // triage verified AND vendor matched
  review: number; // anything a human should look at
}

export interface SourceFolder {
  entity: string;
  folder: string;
  pdfs: number;
  workbooks: number;
  counts: StateCounts | null;
  unmatched_pdfs: number; // PDFs in this folder with no matching ledger record
}

export interface Source {
  name: string;
  batch: string;
  deletable: boolean; // uploaded through the app (CLI-preloaded zips are not)
  status: JobStatus;
  warnings: string[];
  folders: SourceFolder[];
}

export interface ExcelHit {
  page: number;
  bbox: Bbox;
  note: string;
}

export interface FieldVerdict {
  verdict: "match" | "mismatch" | "unverified";
  confidence: number;
  detail: string;
  page: number | null;
  bbox: Bbox | null;
  text: string | null;
  excel_hits: ExcelHit[];
}

export interface VendorCandidate {
  text: string;
  score: number;
  method: string;
  page: number | null;
  bbox: Bbox | null;
}

export interface GroupResult {
  route: "digital" | "scan" | "garbled";
  triage: "verified" | "verified-mismatch" | "couldnt-verify";
  ladder_step: number | null;
  verdicts: Record<Field, FieldVerdict>;
  evidence: {
    grounded?: Record<string, boolean>;
    junk_markers?: boolean;
    readers_agree?: Record<string, boolean>;
    vendor_candidates?: VendorCandidate[];
    portions?: [string, Bbox | null][];
    // Present when the PDF was found by the guess tier — by content (ADR
    // 0020): true while verification finds the full ledger invoice number.
    pairing_tier?: "guess";
    guess_confirmed?: boolean;
  };
}

export interface LedgerRowPayload {
  workbook: string;
  row_idx: number;
  invoice_no: string;
  amount: string;
  invoice_date: string;
  vendor: string;
  payee_code: string;
  property: string;
  expense_account: string | null;
}

export interface GroupRow {
  group_id: string;
  invoice_no: string;
  payee_code: string;
  pdf: string | null;
  pdf_name: string | null;
  // exact/punct: the Invoice # ends the file name; guess: the file name
  // doesn't match, but the PDF prints the full number and its amount or
  // vendor agrees (found by content) — ADR 0020.
  tier: "exact" | "punct" | "guess" | "none";
  // Verified on its own: has a PDF and its ledger rows agree (ADR 0020).
  verifiable: boolean;
  excel: { date: string; vendor: string; invoice_no: string; amount: string };
  rows: LedgerRowPayload[];
  result: GroupResult | null;
  // Another record whose full number this PDF prints instead of this one's —
  // the two files may be swapped (a hint only; ADR 0020).
  may_belong_to: string | null;
}

export interface FolderPayload {
  batch: string;
  entity: string;
  folder: string;
  preflight: {
    checksums: { workbook: string; ok: boolean; expected: string; cached: string }[];
    orphan_pdfs: string[];
    orphan_groups: string[];
    hard_failures: string[]; // several-PDF records excluded: see multi_pdf_groups
    multi_pdf_groups: { invoice_no: string; pdfs: string[] }[]; // records claimed by >1 PDF
    warnings: { code: string; message: string }[];
    needs_attention: boolean; // surfaced for a human; never stops verification
  };
  groups: GroupRow[];
}

export interface PdfToken {
  text: string;
  page: number;
  bbox: Bbox;
  source: string;
  conf: number | null;
}

export type PageKind = "text" | "image" | "garbled";

export interface TokensPayload {
  pages: { page: number; kind: PageKind }[];
  tokens: PdfToken[]; // one token per OCR LINE — words joined by single spaces
}

export interface RegionRead {
  native: { text: string };
  engines: { engine: string; text: string; conf: number | null }[];
}

export interface UploadResult {
  added: { name: string; batch: string }[];
  errors: string[];
}

async function get<T>(url: string): Promise<T> {
  const response = await fetch(url);
  if (!response.ok) throw new Error(`${response.status}: ${await response.text()}`);
  return (await response.json()) as T;
}

const q = encodeURIComponent;

export const api = {
  sources: () => get<{ sources: Source[] }>("/api/sources").then((r) => r.sources),
  folder: (batch: string, entity: string) =>
    get<FolderPayload>(`/api/folder/${q(batch)}/${q(entity)}`),
  tokens: (batch: string, member: string) =>
    get<TokensPayload>(`/api/tokens?batch=${q(batch)}&member=${q(member)}`),
  regionRead: (batch: string, member: string, page: number, bbox: Bbox) =>
    get<RegionRead>(
      `/api/region-read?batch=${q(batch)}&member=${q(member)}&page=${page}` +
        `&x0=${bbox[0]}&y0=${bbox[1]}&x1=${bbox[2]}&y1=${bbox[3]}`,
    ),
  pdfUrl: (batch: string, member: string) =>
    `/api/pdf?batch=${q(batch)}&member=${q(member)}`,
  deleteSource: async (name: string): Promise<void> => {
    const response = await fetch(`/api/sources/${q(name)}`, { method: "DELETE" });
    if (!response.ok) throw new Error(`${response.status}: ${await response.text()}`);
  },
  upload: async (entries: { file: File; path: string }[]): Promise<UploadResult> => {
    const form = new FormData();
    for (const { file } of entries) form.append("files", file);
    form.append("paths", JSON.stringify(entries.map((e) => e.path)));
    const response = await fetch("/api/upload", { method: "POST", body: form });
    if (!response.ok) throw new Error(`${response.status}: ${await response.text()}`);
    return (await response.json()) as UploadResult;
  },
};

export function money(value: string): string {
  const n = Number(value);
  const abs = Math.abs(n).toLocaleString("en-US", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  });
  return n < 0 ? `(${abs})` : abs; // credit memos render with parentheses
}

/** Field display names and their consistent highlight colors (viewer + sheet). */
export const FIELD_META: Record<Field, { label: string; color: string }> = {
  invoice_no: { label: "Number", color: "#2563eb" },
  date: { label: "Date", color: "#9333ea" },
  amount: { label: "Amount", color: "#059669" },
  vendor: { label: "Vendor", color: "#ea580c" },
};

/**
 * The extracted value as shown in the spreadsheet: normalized to the same
 * shape as the Excel value so the two subrows compare at a glance. A match
 * IS equality under the field's typed comparison, so the Excel rendering is
 * the normalized form; disagreements normalize the printed value where the
 * pipeline parsed one (dates in the detail, amounts from the raw span) and
 * fall back to the raw span otherwise. The raw span stays visible in the
 * explanation panel.
 */
export function normalizedExtracted(
  field: Field,
  excel: string,
  verdict: FieldVerdict,
): string | null {
  if (verdict.text == null) return null;
  if (verdict.verdict === "match") {
    // Invoice numbers show what the PDF actually prints (minus the '#'
    // label glyph): deep-tier matches like ledger `41818-1` ↔ printed
    // `41818` are real, explainable differences the reviewer must SEE —
    // echoing the Excel value would fake an exact print. Dates/amounts are
    // typed-equal on a match, so the Excel rendering is the honest
    // normalized form.
    // Strip the '#' label glyph and any spacing around it ('# 41818' prints
    // the label and the number as separate tokens) so the number aligns
    // cleanly against the ledger value in the diff.
    if (field === "invoice_no") return verdict.text.replace(/^#\s*/, "").trim();
    // A month-only print ('May 2026') confirms the year and month but NOT the
    // day — show the year-month, never the ledger's fabricated day-of-month,
    // so the missing day is visible (and drives the diff) rather than hidden.
    if (field === "date" && verdict.detail === "month-only") return excel.slice(0, 7);
    return field === "vendor" ? verdict.text : excel;
  }
  if (field === "date") {
    const printed = verdict.detail.match(/printed (\d{4}-\d{2}-\d{2})/);
    if (printed) return printed[1];
  }
  if (field === "amount") {
    const raw = verdict.text.replace(/[\s$,]/g, "");
    const negative = /^\(.*\)$/.test(raw) || raw.startsWith("-");
    const digits = raw.replace(/[()−-]/g, "");
    if (/^\d+(\.\d+)?$/.test(digits)) return (negative ? "-" : "") + digits;
  }
  if (field === "invoice_no") return verdict.text.replace(/^#\s*/, "").trim();
  return verdict.text;
}

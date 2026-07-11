// Typed client for the review API (spec §2 contracts, JSON-shaped).

export interface BatchSummary {
  batch: string;
  entities: string[];
  groups: number;
  verified: number;
  verified_mismatch: number;
  couldnt_verify: number;
  warnings: string[];
}

export interface FieldVerdict {
  verdict: "match" | "mismatch" | "unverified";
  confidence: number;
  detail: string;
  page: number | null;
  bbox: [number, number, number, number] | null;
  excel_page?: number | null;
  excel_bbox?: [number, number, number, number] | null;
}

export interface PdfToken {
  text: string;
  page: number;
  bbox: [number, number, number, number];
}

export interface GroupResult {
  group_id: string;
  invoice_no_raw: string;
  payee_code: string;
  vendor: string;
  pdf: string;
  route: "digital" | "scan" | "garbled";
  expected_total: string;
  verdicts: Record<string, FieldVerdict>;
  amount_ladder_step: number | null;
  triage: "verified" | "verified-mismatch" | "couldnt-verify";
  evidence: Record<string, unknown>;
}

export interface LedgerRow {
  workbook: string;
  row_idx: number;
  invoice_no_raw: string;
  amount: string;
  invoice_date: string;
  vendor: string;
  payee_code: string;
  property: string;
  expense_account: string | null;
  city: string;
  st: string | null;
  location: string | null;
}

export interface GroupPairing {
  invoice_no_raw: string;
  payee_code: string;
  rows: { workbook: string; row_idx: number }[];
  pdf: string | null;
  tier: "exact" | "punct" | "none";
  prefix_ok: boolean;
  expected_total: string;
  homogeneity_ok: boolean;
}

export interface FolderPreflight {
  batch: string;
  entity: string;
  groups: GroupPairing[];
  orphan_pdfs: string[];
  orphan_groups: string[];
  checksum: { workbook: string; ok: boolean; expected: string; cached: string }[];
  warnings: { code: string; message: string }[];
  hard_failures: string[];
  blocking: boolean;
}

export interface Decision {
  group_id: string;
  field: string;
  action: string;
  new_value: string | null;
  who: string;
  ts: string;
}

async function get<T>(url: string): Promise<T> {
  const response = await fetch(url);
  if (!response.ok) throw new Error(`${url}: ${response.status} ${await response.text()}`);
  return (await response.json()) as T;
}

async function post<T>(url: string, body: unknown): Promise<T> {
  const response = await fetch(url, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  if (!response.ok) throw new Error(`${url}: ${response.status} ${await response.text()}`);
  return (await response.json()) as T;
}

export const api = {
  batches: () => get<BatchSummary[]>("/api/batches"),
  preflight: (batch: string) =>
    get<{ batch: string; folders: FolderPreflight[] }>(`/api/preflight/${batch}`),
  groups: (batch: string) => get<GroupResult[]>(`/api/groups/${batch}`),
  rows: (batch: string, entity: string) =>
    get<LedgerRow[]>(`/api/rows/${batch}/${entity}`),
  decisions: () => get<Decision[]>("/api/decisions"),
  decide: (body: {
    group_id: string;
    field: string;
    action: string;
    new_value?: string;
    who: string;
  }) => post<{ ok: boolean }>("/api/decision", body),
  bulkPreview: (batch: string, triage: string) =>
    get<{ count: number; total: string }>(
      `/api/bulk-approve/${batch}?triage=${encodeURIComponent(triage)}`,
    ),
  bulkApprove: (batch: string, triage: string, who: string) =>
    post<{ approved: number; total: string }>("/api/bulk-approve", { batch, triage, who }),
  exportCorrected: (who: string) =>
    post<{ workbooks: { workbook: string; path: string; corrections: number }[] }>(
      "/api/export",
      { who },
    ),
  pdfUrl: (batch: string, member: string) =>
    `/api/pdf?batch=${encodeURIComponent(batch)}&member=${encodeURIComponent(member)}`,
  tokens: (batch: string, member: string) =>
    get<PdfToken[]>(
      `/api/tokens?batch=${encodeURIComponent(batch)}&member=${encodeURIComponent(member)}`,
    ),
};

export function money(value: string): string {
  const n = Number(value);
  const abs = Math.abs(n).toLocaleString("en-US", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  });
  return n < 0 ? `(${abs})` : abs; // credit memos render with parentheses (§4 Stage 7)
}

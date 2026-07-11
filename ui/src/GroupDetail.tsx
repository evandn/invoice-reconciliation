// Split view (spec §4 Stage 7): Excel rows left, rendered PDF right; field
// click → page jump + highlight; evidence panel; inline keyboard decisions.

import { useCallback, useEffect, useMemo, useState } from "react";
import { api, GroupResult, LedgerRow, money } from "./api";
import { PdfViewer } from "./PdfViewer";

const FIELDS = ["amount", "invoice_no", "date", "vendor"] as const;
type Field = (typeof FIELDS)[number];

function printedValue(group: GroupResult, field: Field): string | null {
  // "printed 2026-03-09 vs ledger …" / "printed total 7140.00 != group sum …"
  const detail = group.verdicts[field]?.detail ?? "";
  const m = detail.match(/printed (?:total )?([0-9.,-]+)/);
  return m ? m[1].replace(/,/g, "") : null;
}

export function GroupDetail({
  group,
  who,
  onClose,
}: {
  group: GroupResult;
  who: string;
  onClose: () => void;
}) {
  const [batch, entity, invoiceNo] = useMemo(() => {
    const [b, e, ...rest] = group.group_id.split("/");
    return [b, e, rest.join("/")];
  }, [group.group_id]);
  const [rows, setRows] = useState<LedgerRow[]>([]);
  const [activeField, setActiveField] = useState<Field>("amount");
  const [status, setStatus] = useState<string | null>(null);

  useEffect(() => {
    api
      .rows(batch, entity)
      .then((all) => setRows(all.filter((r) => r.invoice_no_raw === invoiceNo)))
      .catch((e) => setStatus(String(e)));
  }, [batch, entity, invoiceNo]);

  const decide = useCallback(
    async (action: "keep_excel" | "use_pdf" | "edit") => {
      let newValue: string | undefined;
      if (action === "use_pdf") {
        newValue = printedValue(group, activeField) ?? undefined;
        if (newValue === undefined) {
          setStatus("No printed value to take — use Edit instead.");
          return;
        }
        if (activeField === "date") {
          const m = group.verdicts.date.detail.match(/printed (\d{4}-\d{2}-\d{2})/);
          newValue = m ? m[1] : newValue;
        }
      }
      if (action === "edit") {
        const entered = window.prompt(
          `New ${activeField} value` +
            (activeField === "date" ? " (YYYY-MM-DD)" : "") +
            ":",
        );
        if (!entered) return;
        newValue = entered;
      }
      try {
        await api.decide({
          group_id: group.group_id,
          field: activeField,
          action,
          new_value: newValue,
          who,
        });
        setStatus(`${activeField}: ${action}${newValue ? ` → ${newValue}` : ""} ✓`);
      } catch (e) {
        setStatus(String(e));
      }
    },
    [group, activeField, who],
  );

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
      if (e.key === "1") setActiveField("amount");
      if (e.key === "2") setActiveField("invoice_no");
      if (e.key === "3") setActiveField("date");
      if (e.key === "4") setActiveField("vendor");
      if (e.key === "x") void decide("keep_excel");
      if (e.key === "p") void decide("use_pdf");
      if (e.key === "e") void decide("edit");
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [decide, onClose]);

  const verdict = group.verdicts[activeField];
  const negative = group.expected_total.startsWith("-");
  const evidence = group.evidence as {
    tiers?: Record<string, string>;
    grounded?: Record<string, boolean>;
    readers_agree?: Record<string, boolean>;
    junk_markers?: boolean;
    portions?: [string, unknown][];
  };

  return (
    <div className="detail">
      <div className="detail-head">
        <button onClick={onClose}>← back (Esc)</button>
        <h2>
          {group.vendor} — #{group.invoice_no_raw}
          {negative && <span className="cm-badge"> ⤺ CREDIT MEMO</span>}
        </h2>
        <span className={`triage ${group.triage}`}>{group.triage}</span>
      </div>
      <div className="split">
        <div className="left">
          <h3>
            Ledger rows — Σ{" "}
            <span className={negative ? "credit-amount" : ""}>
              ${money(group.expected_total)}
            </span>
          </h3>
          <table>
            <thead>
              <tr>
                <th>Row</th>
                <th>Amount</th>
                <th>Expense account</th>
                <th>Property</th>
                <th>Date</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((r) => (
                <tr key={`${r.workbook}:${r.row_idx}`}>
                  <td>
                    {r.workbook.replace(/\.xlsx$/i, "")} r{r.row_idx}
                  </td>
                  <td className="num">${money(r.amount)}</td>
                  <td>{r.expense_account}</td>
                  <td>{r.property}</td>
                  <td>{r.invoice_date}</td>
                </tr>
              ))}
            </tbody>
          </table>

          <h3>Verdicts — click to inspect, then decide</h3>
          <div className="fields">
            {FIELDS.map((f, i) => (
              <button
                key={f}
                className={`field ${group.verdicts[f].verdict} ${
                  f === activeField ? "active" : ""
                }`}
                onClick={() => setActiveField(f)}
              >
                <span className="key">{i + 1}</span> {f}: {group.verdicts[f].verdict}
                {group.verdicts[f].verdict === "mismatch" && (
                  <div className="diff">
                    <s>excel</s> → pdf: {group.verdicts[f].detail}
                  </div>
                )}
              </button>
            ))}
          </div>

          <div className="decisions">
            <button onClick={() => void decide("keep_excel")}>Keep Excel (x)</button>
            <button onClick={() => void decide("use_pdf")}>Use PDF (p)</button>
            <button onClick={() => void decide("edit")}>Edit (e)</button>
          </div>
          {status && <div className="status">{status}</div>}

          <h3>Evidence</h3>
          <dl className="evidence">
            <dt>Field detail</dt>
            <dd>
              {verdict.detail || "—"} (conf {verdict.confidence.toFixed(2)})
            </dd>
            <dt>Invoice-# tier</dt>
            <dd>{evidence.tiers?.invoice_no ?? "—"}</dd>
            <dt>Amount ladder</dt>
            <dd>{group.amount_ladder_step ?? "—"}</dd>
            <dt>Route / readers</dt>
            <dd>
              {group.route}
              {evidence.readers_agree &&
                ` — agree: ${Object.entries(evidence.readers_agree)
                  .map(([k, v]) => `${k}:${v ? "✓" : "✗"}`)
                  .join(" ")}`}
            </dd>
            <dt>Grounded</dt>
            <dd>
              {Object.entries(evidence.grounded ?? {})
                .map(([k, v]) => `${k}:${v ? "✓" : "✗"}`)
                .join(" ")}
            </dd>
            <dt>PDF file</dt>
            <dd className="pdf-name">{group.pdf.split("/").pop()}</dd>
            {evidence.junk_markers && (
              <>
                <dt>Junk markers</dt>
                <dd>mail-merge junk present — labels from it are ignored</dd>
              </>
            )}
          </dl>
        </div>
        <div className="right">
          <PdfViewer
            batch={batch}
            member={group.pdf}
            highlight={
              verdict.bbox && verdict.page
                ? { page: verdict.page, bbox: verdict.bbox }
                : null
            }
          />
        </div>
      </div>
    </div>
  );
}

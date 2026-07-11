// Split view (spec §4 Stage 7): Excel rows left, rendered PDF right; field
// click → page jump + highlight; evidence panel; inline keyboard decisions.

import { useCallback, useEffect, useMemo, useState } from "react";
import { api, GroupResult, LedgerRow, money } from "./api";
import {
  diffChars,
  explainConfidence,
  explainLadder,
  explainRoute,
  explainVerdict,
} from "./explain";
import { PdfViewer } from "./PdfViewer";

const FIELDS = ["amount", "invoice_no", "date", "vendor"] as const;
type Field = (typeof FIELDS)[number];

function printedValue(group: GroupResult, field: Field): string | null {
  // "printed 2026-03-09 vs ledger …" / "printed total 7140.00 != group sum …"
  // / "PDF prints '10011099' under an invoice label"
  const detail = group.verdicts[field]?.detail ?? "";
  const suggested = detail.match(/PDF prints '([^']+)'/);
  if (suggested) return suggested[1];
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
        if (group.verdicts[activeField].verdict === "match") {
          setStatus("PDF already agrees with Excel here — use Keep Excel to approve.");
          return;
        }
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
            <button
              onClick={() => void decide("use_pdf")}
              disabled={verdict.verdict === "match"}
              title={
                verdict.verdict === "match"
                  ? "PDF already agrees with Excel for this field"
                  : "Take the value printed in the PDF"
              }
            >
              Use PDF (p)
            </button>
            <button onClick={() => void decide("edit")}>Edit (e)</button>
          </div>
          {status && <div className="status">{status}</div>}

          <h3>Why this verdict</h3>
          <dl className="evidence">
            <dt>
              {activeField} — {verdict.verdict} ({explainConfidence(verdict)},{" "}
              {verdict.confidence.toFixed(2)})
            </dt>
            <dd>{explainVerdict(activeField, verdict)}</dd>
            {activeField === "invoice_no" &&
              verdict.verdict !== "match" &&
              (() => {
                const printed = printedValue(group, "invoice_no");
                if (!printed) return null;
                const diff = diffChars(group.invoice_no_raw, printed);
                return (
                  <dd className="char-diff">
                    Excel:{" "}
                    {diff.a.map((c, i) => (
                      <span key={i} className={c.kind}>
                        {c.ch}
                      </span>
                    ))}
                    {"  →  PDF: "}
                    {diff.b.map((c, i) => (
                      <span key={i} className={c.kind}>
                        {c.ch}
                      </span>
                    ))}
                  </dd>
                );
              })()}
            {verdict.bbox ? (
              <dd className="hint">The orange box in the PDF marks exactly where.</dd>
            ) : (
              <dd className="hint">No location in the PDF to point at for this field.</dd>
            )}
            <dt>Amount check</dt>
            <dd>{explainLadder(group.amount_ladder_step)}</dd>
            <dt>How the PDF was read</dt>
            <dd>
              {explainRoute(group.route)}
              {evidence.readers_agree &&
                Object.values(evidence.readers_agree).some((v) => !v) &&
                " One engine could not confirm every value — flagged for review."}
            </dd>
            <dt>Source file</dt>
            <dd className="pdf-name">{group.pdf.split("/").pop()}</dd>
            {evidence.junk_markers && (
              <>
                <dt>Note</dt>
                <dd>
                  This PDF contains mail-merge junk text; labels from it are ignored.
                </dd>
              </>
            )}
          </dl>
        </div>
        <div className="right">
          <PdfViewer
            batch={batch}
            member={group.pdf}
            highlights={[
              ...(verdict.bbox && verdict.page
                ? [{ page: verdict.page, bbox: verdict.bbox, kind: "pdf" as const }]
                : []),
              ...(verdict.excel_bbox && verdict.excel_page
                ? [
                    {
                      page: verdict.excel_page,
                      bbox: verdict.excel_bbox,
                      kind: "excel" as const,
                    },
                  ]
                : []),
            ]}
          />
        </div>
      </div>
    </div>
  );
}

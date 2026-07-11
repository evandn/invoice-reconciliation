// The invoice group is the queue unit (spec §4 Stage 7): one card per group,
// keyboard-driven, scoped bulk approve with count-and-sum confirm.

import { useCallback, useEffect, useMemo, useState } from "react";
import { api, Decision, GroupResult, money } from "./api";
import { GroupDetail } from "./GroupDetail";

const WHO = "reviewer";
type Filter = "all" | "verified" | "verified-mismatch" | "couldnt-verify";

export function Queue({ batch }: { batch: string }) {
  const [groups, setGroups] = useState<GroupResult[] | null>(null);
  const [decisions, setDecisions] = useState<Decision[]>([]);
  const [filter, setFilter] = useState<Filter>("all");
  const [selected, setSelected] = useState(0);
  const [open, setOpen] = useState<GroupResult | null>(null);
  const [error, setError] = useState<string | null>(null);

  const reload = useCallback(() => {
    api.groups(batch).then(setGroups).catch((e) => setError(String(e)));
    api.decisions().then(setDecisions).catch(() => {});
  }, [batch]);
  useEffect(() => {
    setGroups(null);
    setOpen(null);
    setSelected(0);
    reload();
  }, [reload]);

  const visible = useMemo(
    () => (groups ?? []).filter((g) => filter === "all" || g.triage === filter),
    [groups, filter],
  );
  const decidedIds = useMemo(
    () => new Set(decisions.map((d) => d.group_id)),
    [decisions],
  );

  useEffect(() => {
    if (open) return; // detail view owns the keyboard
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "j") setSelected((s) => Math.min(s + 1, visible.length - 1));
      if (e.key === "k") setSelected((s) => Math.max(s - 1, 0));
      if (e.key === "Enter" && visible[selected]) setOpen(visible[selected]);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open, visible, selected]);

  async function bulkApprove() {
    const preview = await api.bulkPreview(batch, "verified");
    if (
      window.confirm(
        `Approve ${preview.count} verified groups totaling $${money(preview.total)}?`,
      )
    ) {
      await api.bulkApprove(batch, "verified", WHO);
      reload();
    }
  }

  if (error) return <div className="error">{error}</div>;
  if (!groups) return <div className="loading">Loading {batch}…</div>;
  if (open)
    return (
      <GroupDetail
        group={open}
        who={WHO}
        onClose={() => {
          setOpen(null);
          reload();
        }}
      />
    );

  return (
    <div className="queue">
      <div className="toolbar">
        {(["all", "verified", "verified-mismatch", "couldnt-verify"] as Filter[]).map(
          (f) => (
            <button
              key={f}
              className={filter === f ? "active" : ""}
              onClick={() => {
                setFilter(f);
                setSelected(0);
              }}
            >
              {f} ({f === "all" ? groups.length : groups.filter((g) => g.triage === f).length})
            </button>
          ),
        )}
        <span className="spacer" />
        <button onClick={bulkApprove}>Bulk approve verified…</button>
        <button
          onClick={async () => {
            const result = await api.exportCorrected(WHO);
            window.alert(
              result.workbooks.length === 0
                ? "No corrections to export yet."
                : "Corrected workbooks written:\n" +
                    result.workbooks
                      .map((w) => `${w.workbook} (${w.corrections} corrections)`)
                      .join("\n"),
            );
          }}
        >
          Export corrected Excel
        </button>
      </div>
      <div className="cards">
        {visible.map((g, i) => {
          const negative = g.expected_total.startsWith("-");
          return (
            <div
              key={g.group_id}
              className={[
                "card",
                g.triage,
                i === selected ? "selected" : "",
                negative ? "credit-memo" : "",
              ].join(" ")}
              onClick={() => setOpen(g)}
            >
              <div className="card-head">
                <span className="vendor">{g.vendor}</span>
                <span className="invoice">#{g.invoice_no_raw}</span>
                {negative && <span className="cm-badge">⤺ CREDIT MEMO</span>}
                <span className={`triage ${g.triage}`}>{g.triage}</span>
                {decidedIds.has(g.group_id) && <span className="decided">✓ decided</span>}
              </div>
              <div className="card-amounts">
                <span className="sum">${money(g.expected_total)}</span>
                {g.amount_ladder_step === 2 && (
                  <span className="ladder">{g.verdicts.amount.detail}</span>
                )}
                <span className="route">{g.route}</span>
              </div>
              <div className="verdict-row">
                {(["amount", "invoice_no", "date", "vendor"] as const).map((f) => (
                  <span key={f} className={`pill ${g.verdicts[f].verdict}`}>
                    {f}: {g.verdicts[f].verdict}
                  </span>
                ))}
              </div>
            </div>
          );
        })}
        {visible.length === 0 && <div className="loading">Nothing in this filter.</div>}
      </div>
    </div>
  );
}

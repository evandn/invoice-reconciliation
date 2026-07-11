// Blocking pre-flight screen (spec §4 Stage 7): composition stats, checksums,
// duplicate hits, every orphan/ambiguity — nothing downstream until clean.

import { useEffect, useState } from "react";
import { api, FolderPreflight } from "./api";

export function Preflight({ batch }: { batch: string }) {
  const [folders, setFolders] = useState<FolderPreflight[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    setFolders(null);
    api
      .preflight(batch)
      .then((p) => setFolders(p.folders))
      .catch((e) => setError(String(e)));
  }, [batch]);

  if (error) return <div className="error">{error}</div>;
  if (!folders) return <div className="loading">Pairing {batch}…</div>;

  const blocking = folders.filter((f) => f.blocking);
  const totalGroups = folders.reduce((n, f) => n + f.groups.length, 0);
  const tiers = { exact: 0, punct: 0 };
  folders.forEach((f) =>
    f.groups.forEach((g) => {
      if (g.tier === "exact") tiers.exact += 1;
      if (g.tier === "punct") tiers.punct += 1;
    }),
  );

  return (
    <div className="preflight">
      {blocking.length > 0 ? (
        <div className="banner blocked">
          ⛔ {blocking.length} folder(s) BLOCKED — resolve before review:{" "}
          {blocking.map((f) => f.entity).join(", ")}
        </div>
      ) : (
        <div className="banner ok">
          ✓ Pre-flight clean — {totalGroups} groups paired ({tiers.exact} exact,{" "}
          {tiers.punct} punct tier)
        </div>
      )}
      <table>
        <thead>
          <tr>
            <th>Entity</th>
            <th>Groups</th>
            <th>Checksums</th>
            <th>Orphan PDFs</th>
            <th>Orphan groups</th>
            <th>Hard failures</th>
            <th>Warnings</th>
          </tr>
        </thead>
        <tbody>
          {folders.map((f) => (
            <tr key={f.entity} className={f.blocking ? "blocked-row" : ""}>
              <td>{f.entity}</td>
              <td>{f.groups.length}</td>
              <td>
                {f.checksum.every((c) => c.ok)
                  ? `✓ ${f.checksum.length} workbook(s)`
                  : f.checksum
                      .filter((c) => !c.ok)
                      .map((c) => `✗ ${c.workbook}`)
                      .join(", ")}
              </td>
              <td>{f.orphan_pdfs.length > 0 ? f.orphan_pdfs.join(", ") : "—"}</td>
              <td>{f.orphan_groups.length > 0 ? f.orphan_groups.join(", ") : "—"}</td>
              <td>{f.hard_failures.length > 0 ? f.hard_failures.join("; ") : "—"}</td>
              <td className="warnings">
                {f.warnings.map((w, i) => (
                  <div key={i} title={w.message}>
                    [{w.code}] {w.message}
                  </div>
                ))}
                {f.warnings.length === 0 && "—"}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

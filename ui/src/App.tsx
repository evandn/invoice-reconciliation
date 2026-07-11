import { useEffect, useState } from "react";
import { api, BatchSummary } from "./api";
import { Preflight } from "./Preflight";
import { Queue } from "./Queue";

type View = "preflight" | "queue";

export function App() {
  const [batches, setBatches] = useState<BatchSummary[]>([]);
  const [batch, setBatch] = useState<string | null>(null);
  const [view, setView] = useState<View>("preflight");
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api
      .batches()
      .then((b) => {
        setBatches(b);
        if (b.length > 0) setBatch(b[0].batch);
      })
      .catch((e) => setError(String(e)));
  }, []);

  const current = batches.find((b) => b.batch === batch);

  return (
    <div className="app">
      <header>
        <h1>invoice-recon</h1>
        <select value={batch ?? ""} onChange={(e) => setBatch(e.target.value)}>
          {batches.map((b) => (
            <option key={b.batch} value={b.batch}>
              {b.batch} — {b.groups} groups ({b.verified_mismatch} mismatches,{" "}
              {b.couldnt_verify} to review)
            </option>
          ))}
        </select>
        <nav>
          <button
            className={view === "preflight" ? "active" : ""}
            onClick={() => setView("preflight")}
          >
            Pre-flight
          </button>
          <button
            className={view === "queue" ? "active" : ""}
            onClick={() => setView("queue")}
          >
            Review queue
          </button>
        </nav>
      </header>
      {error && <div className="error">{error}</div>}
      {current && view === "preflight" && <Preflight batch={current.batch} />}
      {current && view === "queue" && <Queue batch={current.batch} />}
    </div>
  );
}

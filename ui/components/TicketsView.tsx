"use client";

import { useCallback, useState } from "react";
import { auditTicket } from "@/lib/api";
import type { TicketProvider, TicketSyncReport } from "@/lib/types";

export default function TicketsView({ repoRoot }: { repoRoot: string }) {
  const [ticketId, setTicketId] = useState("");
  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [provider, setProvider] = useState<TicketProvider>("linear");
  const [report, setReport] = useState<TicketSyncReport | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const run = useCallback(async () => {
    setBusy(true);
    setError(null);
    try {
      setReport(
        await auditTicket({
          ticket_id: ticketId.trim() || "UNSET",
          title: title.trim() || "(untitled ticket)",
          description,
          provider,
          repo_root: repoRoot,
        }),
      );
    } catch (exc) {
      setError(exc instanceof Error ? exc.message : String(exc));
    } finally {
      setBusy(false);
    }
  }, [ticketId, title, description, provider, repoRoot]);

  const drift = report?.drift_report;

  return (
    <section className="pane-spec" aria-labelledby="tickets-heading">
      <div className="pane-head">
        <h2 id="tickets-heading" className="sr-only">
          Ticket audit
        </h2>
        <span className="tab on">Ticket audit</span>
        <span className="meta-right">ticket claims vs repo evidence</span>
      </div>

      <div className="scroll">
        {error ? (
          <p className="error-banner" role="alert">
            {error}
          </p>
        ) : null}

        <div className="form-row">
          <label className="rail-field">
            Provider
            <select
              value={provider}
              onChange={(e) => setProvider(e.target.value as TicketProvider)}
            >
              <option value="linear">linear</option>
              <option value="jira">jira</option>
            </select>
          </label>
          <label className="rail-field">
            Ticket ID
            <input
              type="text"
              value={ticketId}
              onChange={(e) => setTicketId(e.target.value)}
              placeholder={provider === "linear" ? "ENG-123" : "PROJ-456"}
            />
          </label>
          <label className="rail-field">
            Title
            <input
              type="text"
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              placeholder="Ticket title"
            />
          </label>
        </div>

        <label className="rail-field">
          Description — paste ticket body; claims are checked against the repo
          <textarea
            className="prd-source"
            rows={7}
            value={description}
            onChange={(e) => setDescription(e.target.value)}
            placeholder="## Data Model&#10;- `User` in `models.py` with fields `id: str`&#10;&#10;## API Surface&#10;- `GET /users/{id}` returns a `User`"
          />
        </label>

        {report && drift ? (
          <>
            <div className="score-strip">
              <span className="mono">{report.ticket_id}</span>
              <span className="chip">{report.provider}</span>
              <span className={`chip status-${drift.status.toLowerCase()}`}>
                {drift.status}
              </span>
              <span>{drift.findings.length} findings</span>
              <span>
                {drift.matched_contracts}/{drift.total_spec_contracts} contracts
              </span>
            </div>

            <h3 className="section-title">
              Generated comment — verify before posting
            </h3>
            <pre className="mono-block">{report.comment_markdown}</pre>
          </>
        ) : null}

        <button
          type="button"
          className="btn ghost"
          disabled={busy}
          onClick={() => void run()}
        >
          {busy ? "Auditing…" : "Audit ticket"}
        </button>
      </div>
    </section>
  );
}

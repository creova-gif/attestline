"use client";

import { useCallback, useState } from "react";
import { runAgentWorkflow } from "@/lib/api";
import type {
  AgentRunResult,
  AgentWorkflowName,
} from "@/lib/types";

const WORKFLOWS: {
  id: AgentWorkflowName;
  name: string;
  tagline: string;
  steps: string;
}[] = [
  {
    id: "release-check",
    name: "Release check",
    tagline: "Pre-ship gate for the current spec",
    steps: "drift audit → edge cases → scope coverage → PM verdict",
  },
  {
    id: "spec-review",
    name: "Spec review",
    tagline: "Health check with repair suggestions",
    steps: "drift audit → citation/type repairs → PM verdict",
  },
];

const SHIP_TONE: Record<string, string> = {
  ship: "var(--pmc-signal)",
  ship_with_notes: "var(--pmc-amber)",
  hold: "var(--pmc-red-strong)",
};

function VerdictCard({ result }: { result: AgentRunResult }) {
  const tone =
    (result.ship_recommendation && SHIP_TONE[result.ship_recommendation]) ||
    "var(--pmc-steel)";
  return (
    <div className="ag-verdict">
      <div className="ag-verdict-head">
        <span
          className="ag-verdict-chip mono"
          style={{ borderColor: tone, color: tone }}
        >
          {result.ship_recommendation?.replace(/_/g, " ").toUpperCase() ??
            "VERDICT"}
        </span>
        <span className="ag-verdict-headline">
          {result.headline ?? "Workflow complete"}
        </span>
      </div>
      {result.narrative_markdown ? (
        <div className="ag-narrative">{result.narrative_markdown}</div>
      ) : null}
      {result.top_risks.length > 0 ? (
        <div className="ag-section">
          <span className="dash-eyebrow mono">TOP RISKS</span>
          <ul className="ag-risks">
            {result.top_risks.map((risk) => (
              <li key={risk}>{risk}</li>
            ))}
          </ul>
        </div>
      ) : null}
      {result.suggested_spec_edits.length > 0 ? (
        <div className="ag-section">
          <span className="dash-eyebrow mono">SUGGESTED SPEC EDITS</span>
          <ul className="ag-risks">
            {result.suggested_spec_edits.map((edit) => (
              <li key={edit}>{edit}</li>
            ))}
          </ul>
        </div>
      ) : null}
    </div>
  );
}

export default function AgentView({
  repoRoot,
  prdPath,
  prdMarkdown,
}: {
  repoRoot: string;
  prdPath: string;
  prdMarkdown: string;
}) {
  const [result, setResult] = useState<AgentRunResult | null>(null);
  const [running, setRunning] = useState<AgentWorkflowName | null>(null);
  const [error, setError] = useState<string | null>(null);

  const run = useCallback(
    async (workflow: AgentWorkflowName) => {
      setRunning(workflow);
      setError(null);
      try {
        setResult(
          await runAgentWorkflow({
            workflow,
            prd_markdown: prdMarkdown,
            repo_root: repoRoot,
            prd_path: prdPath,
          }),
        );
      } catch (exc) {
        setError(exc instanceof Error ? exc.message : String(exc));
      } finally {
        setRunning(null);
      }
    },
    [prdMarkdown, repoRoot, prdPath],
  );

  return (
    <section className="pane-spec" aria-labelledby="agent-heading">
      <div className="pane-head">
        <h2 id="agent-heading" className="sr-only">
          PM agent
        </h2>
        <span className="tab on">PM agent</span>
        <span className="meta-right">
          multi-step workflows · deterministic gates · cited output
        </span>
      </div>

      <div className="scroll">
        <div className="ag-grid">
          {WORKFLOWS.map((wf) => (
            <div className="ag-card" key={wf.id}>
              <span className="ag-card-name">{wf.name}</span>
              <span className="ag-card-tag">{wf.tagline}</span>
              <span className="ag-card-steps mono">{wf.steps}</span>
              <button
                type="button"
                className="btn primary"
                disabled={running !== null}
                onClick={() => void run(wf.id)}
              >
                {running === wf.id ? "Running…" : "Run workflow"}
              </button>
            </div>
          ))}
        </div>

        {error ? (
          <p className="error-banner" role="alert">
            {error}
          </p>
        ) : null}

        {result ? (
          <>
            <div className="ag-steps" aria-label="Workflow steps">
              {result.steps.map((step, index) => (
                <div className="ag-step" key={step.id}>
                  <span
                    className={`ag-step-mark mono ${
                      step.status === "done"
                        ? "ok"
                        : step.status === "failed"
                          ? "bad"
                          : ""
                    }`}
                  >
                    {index + 1}
                  </span>
                  <span className="ag-step-body">
                    <span className="ag-step-label">{step.label}</span>
                    <span className="ag-step-summary">{step.summary}</span>
                  </span>
                  <span
                    className={`ag-step-status mono ${
                      step.status === "done"
                        ? "ok"
                        : step.status === "failed"
                          ? "bad"
                          : ""
                    }`}
                  >
                    {step.status.toUpperCase()}
                  </span>
                </div>
              ))}
            </div>

            <VerdictCard result={result} />
          </>
        ) : (
          <p className="empty-note">
            Pick a workflow and run it — the agent executes each step against
            the indexed repo and returns a cited verdict.
          </p>
        )}
      </div>
    </section>
  );
}

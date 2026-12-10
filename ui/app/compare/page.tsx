import MkFooter from "@/components/MkFooter";
import MkNav from "@/components/MkNav";
import type { Metadata } from "next";

export const metadata: Metadata = {
  title: "Compare",
  description:
    "How Attestline compares to docs tools, AI coding agents, and code-intelligence platforms — spec-to-code verification is the difference.",
};

const COLS = ["ATTESTLINE", "NOTION · CODA", "AI CODERS", "CODE INTEL"];

type Cell = { mark: "yes" | "partial" | "no"; note?: string };

const ROWS: { label: string; cells: Cell[] }[] = [
  {
    label: "Spec claims checked against code",
    cells: [
      { mark: "yes", note: "deterministic" },
      { mark: "no" },
      { mark: "no" },
      { mark: "partial", note: "maps, doesn't judge" },
    ],
  },
  {
    label: "file:line citation on every claim",
    cells: [
      { mark: "yes" },
      { mark: "no" },
      { mark: "partial", note: "often fabricated" },
      { mark: "partial", note: "symbols only" },
    ],
  },
  {
    label: "Drift flagged at PR time",
    cells: [
      { mark: "yes", note: "CI gate" },
      { mark: "no" },
      { mark: "no" },
      { mark: "partial", note: "manual queries" },
    ],
  },
  {
    label: "AI-generated content labeled",
    cells: [
      { mark: "yes", note: "◈ unverified quarantine" },
      { mark: "no" },
      { mark: "no" },
      { mark: "no" },
    ],
  },
  {
    label: "Local index · no telemetry",
    cells: [
      { mark: "yes" },
      { mark: "no", note: "cloud docs" },
      { mark: "no", note: "sends code to model" },
      { mark: "partial", note: "varies" },
    ],
  },
  {
    label: "Fabricated citations fail the audit",
    cells: [
      { mark: "yes" },
      { mark: "no" },
      { mark: "no", note: "the problem" },
      { mark: "no" },
    ],
  },
  {
    label: "Agent-agnostic (MCP + benchmarks)",
    cells: [
      { mark: "yes", note: "8 tools · 8 tasks" },
      { mark: "no" },
      { mark: "no", note: "one vendor" },
      { mark: "no" },
    ],
  },
];

function Mark({ cell }: { cell: Cell }) {
  const glyph = cell.mark === "yes" ? "✓" : cell.mark === "partial" ? "◐" : "—";
  const cls =
    cell.mark === "yes"
      ? "mk-cmp-yes"
      : cell.mark === "partial"
        ? "mk-cmp-partial"
        : "mk-cmp-no";
  return (
    <span className={`mk-cmp-cell ${cls}`}>
      {glyph}
      {cell.note ? <span className="mk-cmp-note">{cell.note}</span> : null}
    </span>
  );
}

export default function ComparePage() {
  return (
    <main className="mk">
      <MkNav />

      <section className="mk-section mk-compare">
        <p className="mk-eyebrow">COMPARE</p>
        <h1 className="mk-compare-title">Docs tools write. AI tools generate. We verify.</h1>
        <p className="mk-sub">
          Attestline sits downstream of both: it takes whatever your docs, agents, and
          tickets claim, and checks each claim against a deterministic index of your
          actual code.
        </p>

        <div className="mk-cmp-table">
          <div className="mk-cmp-row mk-cmp-head">
            <div className="mk-cmp-cap" />
            {COLS.map((c, i) => (
              <div key={c} className={`mk-cmp-col${i === 0 ? " mk-cmp-col-hot" : ""}`}>
                {c}
              </div>
            ))}
          </div>
          {ROWS.map((r) => (
            <div key={r.label} className="mk-cmp-row">
              <div className="mk-cmp-cap">{r.label}</div>
              {r.cells.map((c, i) => (
                <div key={i} className={`mk-cmp-col${i === 0 ? " mk-cmp-col-hot" : ""}`}>
                  <Mark cell={c} />
                </div>
              ))}
            </div>
          ))}
        </div>

        <p className="mk-fine mono">
          Comparison reflects documented product behavior as of this writing — verify
          competitors&apos; current docs before relying on it in a purchase decision.
        </p>
      </section>

      <MkFooter />
    </main>
  );
}

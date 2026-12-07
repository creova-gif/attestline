"use client";

const SAMPLE_SPEC = `# Sample PRD — billing service

## Requirements

- REQ-001: Users can view an invoice PDF from the billing page.
- REQ-002: Failed payments trigger a retry webhook to the provider.
- REQ-003: Usage is metered per seat per calendar month.

## Edge cases

- REQ-101: Refunds issued mid-cycle prorate the current period.
`;

function StepCard({
  index,
  title,
  detail,
}: {
  index: string;
  title: string;
  detail: string;
}) {
  return (
    <div className="wel-step">
      <span className="wel-step-num mono">{index}</span>
      <div className="wel-step-meta">
        <span className="wel-step-title">{title}</span>
        <span className="wel-step-detail mono">{detail}</span>
      </div>
    </div>
  );
}

export default function WelcomeView({
  active = true,
  onOpenApiAccess,
  onOpenPrdImport,
  onOpenOnboarding,
}: {
  active?: boolean;
  onOpenApiAccess?: () => void;
  onOpenPrdImport?: () => void;
  onOpenOnboarding?: () => void;
}) {
  const exploreSample = () => {
    sessionStorage.setItem("attestline:prd-import-markdown", SAMPLE_SPEC);
    onOpenPrdImport?.();
  };

  return (
    <section className="pane-spec" aria-labelledby="welcome-heading">
      <div className="pane-head">
        <h2 id="welcome-heading" className="sr-only">
          Welcome
        </h2>
        <span className="tab on">Welcome</span>
        <span className="meta-right">{active ? "first run" : ""}</span>
      </div>

      <div className="scroll wel-wrap">
        <div className="wel-card">
          <div className="wel-head">
            <span className="mono wel-eyebrow">FIRST RUN · SETUP</span>
            <h1 className="wel-title">Verify your spec in 3 steps</h1>
            <p className="wel-sub">
              Attestline indexes the contracts in your repository — models,
              routes, schemas — then audits every requirement in your PRD
              against the code that claims to implement it.
            </p>
          </div>

          <div className="wel-steps">
            <StepCard
              index="01"
              title="Connect repo"
              detail="workspace root · read-only index"
            />
            <span className="wel-arrow mono" aria-hidden="true">
              →
            </span>
            <StepCard
              index="02"
              title="Import PRD"
              detail="paste, upload, or repo spec · REQ-ids parsed"
            />
            <span className="wel-arrow mono" aria-hidden="true">
              →
            </span>
            <StepCard
              index="03"
              title="First audit"
              detail="drift report · findings with file:line citations"
            />
          </div>

          <div className="wel-actions">
            <button
              type="button"
              className="btn primary"
              onClick={onOpenApiAccess}
            >
              Connect repository
            </button>
            <button
              type="button"
              className="btn ghost"
              onClick={exploreSample}
            >
              Explore with a sample spec
            </button>
            {onOpenOnboarding ? (
              <button
                type="button"
                className="int-link"
                onClick={onOpenOnboarding}
              >
                Live setup checklist →
              </button>
            ) : null}
          </div>

          <div className="wel-foot">
            <svg
              width="12"
              height="12"
              viewBox="0 0 12 12"
              aria-hidden="true"
            >
              <rect
                x="1.5"
                y="5"
                width="9"
                height="6"
                rx="1.5"
                fill="none"
                stroke="var(--pmc-text-muted)"
                strokeWidth="1.2"
              />
              <path
                d="M4 5V3.5a2 2 0 0 1 4 0V5"
                fill="none"
                stroke="var(--pmc-text-muted)"
                strokeWidth="1.2"
              />
            </svg>
            <span>
              No account required for local audits —{" "}
              <span className="mono">attestline index</span> and{" "}
              <span className="mono">attestline audit</span> run entirely on
              your machine. The hosted API stores only what you send it.
            </span>
          </div>
        </div>
      </div>
    </section>
  );
}

# Agent-arm comparative baseline

Recorded comparative benchmark for the `process_power` M4 evidence leg:
the same external agent CLI drives Attestline benchmark tasks **with**
the Attestline MCP tools wired in (equipped arm) and **without** them
(manual arm — the agent answers with native file/shell tools only).

## Arms

| Arm | What runs | Transcript label |
| --- | --- | --- |
| equipped | `bench-run` — MCP server attached (stdio extension / mcp config) | `Goose` |
| manual | `bench-run --manual` — same prompt minus the MCP instruction, no MCP wiring | `Goose (manual)` |

## Recorded run — 2026-12-23

Agent: `goose` (Block Goose CLI) backed by local Ollama `qwen3.5:latest`
(no cloud credentials — fully offline arm). Tasks ran against the seeded
`evals/dataset` fixtures. Scores are deterministic (`score_agent_runs`):
tool_coverage 40%, call_validity 20%, verdict_match 30%, efficiency 10%.

| Task | Equipped | Manual | Δ |
| --- | --- | --- | --- |
| spec-drift-audit | **70/100** — cov 100%, val 100%, 2 calls, 162s | 10/100 — 0 calls, 61s | +60 |
| repo-index-report | **70/100** — cov 100%, val 100%, 1 call, 106s | 10/100 — 0 calls, 83s | +60 |
| flag-readiness | **70/100** — cov 100%, val 100%, 1 call, 68s | 10/100 — 0 calls, 74s | +60 |

Artifacts: `<task>-<arm>.json` (transcript + score report) and
`<task>-<arm>.transcript.json` (raw transcript) per run.

## Honest interpretation

- **Tool leg is decisive**: the equipped arm hits 100% tool coverage and
  call validity on every task — each lookup goes through the auditable,
  citation-pinned tool surface. The manual arm produces zero verifiable
  calls; its answers carry no citations or ground-truth linkage.
- **verdict_match is model-limited, not product-limited**: qwen3.5 (7B
  local) emits near-empty final answers (`"."`, `"code"`) on both arms,
  so the 30% verdict axis scores 0 everywhere. Re-run with a stronger
  backend (`GOOSE_MODEL`, or a cloud agent once credentials exist) to
  differentiate answer quality; the tool-coverage axis is backend-
  independent.
- This run is `laboratory` tier: real agent CLI, real MCP surface,
  seeded fixtures. Pilot/production tiers still need a design partner.

## Reproduce

```bash
export GOOSE_PROVIDER=ollama GOOSE_MODEL=qwen3.5:latest \
       OLLAMA_HOST=http://127.0.0.1:11434

# equipped arm
attestline bench-run --agent goose --task spec-drift-audit \
  --repo-root evals/dataset/cases/drift-recall-seeded/repo \
  --prd-file evals/dataset/cases/drift-recall-seeded/prd.md \
  --score-local --out equipped.transcript.json --json

# manual arm — same task, no Attestline tools
attestline bench-run --agent goose --task spec-drift-audit \
  --repo-root evals/dataset/cases/drift-recall-seeded/repo \
  --prd-file evals/dataset/cases/drift-recall-seeded/prd.md \
  --score-local --manual --out manual.transcript.json --json
```

`--manual` works for every bench agent (codex, claude, cursor-agent,
gemini, goose): it drops the MCP server wiring from the agent launch
(config flag, project mcp.json, or goose extension) and changes the task
prompt's tool instruction.

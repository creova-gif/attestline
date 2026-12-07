# ADR-029: Experiment Binding — Declared Gates Verified in Code

## Status

Accepted — M48.

## Context

The `experiment` artifact kind existed with no semantics: an experiment
was a title plus free-form attrs. "Experiment management" in the
directive means an experiment is only real when its **rollout gate**
exists in code and its **success metrics** are instrumented — both
checkable against the repo, neither assumable.

## Decision

`src/attestline/experiments.py` `compute_experiment` reads declarations
from `attrs` and verifies them against current state:

- `flag_key` — resolved via `extract_feature_flags(repo_root)` (the M-era
  flag call-site scanner: LaunchDarkly/Statsig/Unleash/generic patterns)
- `metrics` — comma-list or list attr (`primary_metric` shorthand
  accepted); each must name an event in `repo_map.telemetry`

Verdicts:

| status | meaning |
|---|---|
| `bound` | flag call site found AND every declared metric indexed |
| `partial` | flag verified but metrics missing/undeclared |
| `unbound` | no flag call site — the experiment has no rollout gate (verified metrics reported but don't rescue it) |
| `unknown` | declarations exist but no `repo_root` supplied |

Surfaces: `GET /v1/artifacts/{id}/experiment?repo_root=` (org-scoped,
workspace-root boundary) and `attestline artifacts experiment`. Computed
on read; `flag_sites` cites real `file:line` call sites.

## Consequences

- An experiment can't claim a flag that isn't in code — the report names
  the exact call sites it did find.
- Metrics verified against the telemetry index, not string-matched
  against source — consistent with M42's telemetry verification.
- Flag-absence dominates: `unbound` even when metrics check out, because
  an ungated experiment cannot ship.

# benchmarks/

Reproducible product-benchmark evidence for Attestline's M3 (Verified) moat
gate. `attestline benchmark` runs three deterministic legs:

| Leg | What it measures |
| --- | --- |
| eval | Seeded spec-vs-code drift fixture: mismatch recall and fabricated-citation detection (`attestline.eval_runner.run_eval_benchmark`) |
| suite | The deterministic eval case suite (`attestline.eval_runner.run_eval_suite`) |
| perf | Cold vs warm `RepoIndexCache` latency and one drift audit on `--repo` |

## Environment tiers

Every recorded run is stamped with an honesty tier per
`docs/evaluation/EVALUATION_METHODOLOGY.md` — synthetic results are never
presented as production proof:

- `synthetic` — seeded fixtures only
- `laboratory` — controlled local runs (the default)
- `pilot` — design-partner / real-world dry runs
- `production` — live production evidence

Note: the eval and suite legs always run against seeded fixtures; the perf
legs reflect `--repo`. A full run on a real repository is `laboratory` at
minimum — tag `pilot`/`production` only when the repo and context genuinely
qualify.

## Usage

```bash
attestline benchmark                          # run + record + compare
attestline benchmark --environment pilot      # stamp a higher tier
attestline benchmark --skip-perf              # eval legs only (fast)
attestline benchmark --no-record              # don't persist
attestline benchmark --fail-on-regression     # CI gate: exit 1 on regression
attestline benchmark --json                   # machine-readable output
```

Artifacts land in `results/<UTC>-<git-sha>.json` (schema_version 1). When a
prior run of the same tier exists, the CLI prints a delta and lists
regressions — recall drops, new unflagged fabricated citations, suite
flips, or latency regressions beyond 1.5x. Committing `results/` turns git
history into the regression baseline (`--fail-on-regression` gates on the
previous recorded run of the same tier).

Cross-agent transcripts are a separate surface: `bench-run` /
`bench-leaderboard` measure external agent CLIs driving the Attestline MCP.

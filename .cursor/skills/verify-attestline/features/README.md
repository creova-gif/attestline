# Attestline feature map

The maintained list of user-facing features, each with the drive recipe and the
observable end state that proves it works. When a proof touches a feature, use
its file here; when a feature changes, update its file. A proof that only
drives one convenient entry point is incomplete — the map lists them all.

| Feature | File | Primary surface |
|---|---|---|
| Repository indexing (`attestline index`) | [index.md](index.md) | CLI |
| Spec drift audit (`attestline drift`) | [drift.md](drift.md) | CLI + API `/v1/drift/audit` |
| PRD repair (`attestline fix-prd`) | [fix-prd.md](fix-prd.md) | CLI |
| PR impact analysis (`attestline pr-impact`) | [pr-impact.md](pr-impact.md) | CLI |
| Edge-case checklist (`attestline checklist`) | [checklist.md](checklist.md) | CLI + API `/v1/checklist` |
| Split-pane spec canvas (`attestline canvas`) | [canvas.md](canvas.md) | CLI + API `/v1/canvas` |
| Plugin manifest validation (`attestline validate-plugin`) | [validate-plugin.md](validate-plugin.md) | CLI |
| Evaluation benchmark (`attestline eval`) | [eval.md](eval.md) | CLI |
| Ticket auditing (`attestline ticket-sync`) | [ticket-sync.md](ticket-sync.md) | CLI + API webhooks |
| Release notes (`attestline release-notes`) | [release-notes.md](release-notes.md) | CLI |
| Feature-flag audit (`attestline flags`) | [flags.md](flags.md) | CLI + API `/v1/flags/audit` |
| Multi-repo federation (`attestline federate`) | [federate.md](federate.md) | CLI |
| Telemetry verification (`attestline telemetry-verify`) | [telemetry-verify.md](telemetry-verify.md) | CLI + API `/v1/telemetry/verify` |
| Org dashboard (`attestline dashboard`) | [dashboard.md](dashboard.md) | CLI + API `/v1/dashboard` |
| Diagnostics (`attestline doctor`) | [doctor.md](doctor.md) | CLI |
| Comment publishing (`attestline publish`) | [publish.md](publish.md) | CLI |
| Drift summarizer (`attestline summarize`) | [summarize.md](summarize.md) | CLI + API `/v1/summarize` |
| GitHub App management (`attestline github-app`) | [github-app.md](github-app.md) | CLI + API `/v1/github-app/*` |
| MCP server (`attestline mcp`) | [mcp.md](mcp.md) | MCP stdio |
| HTTP API service (`attestline serve`) | [api-server.md](api-server.md) | HTTP |

All 19 subcommands mapped. Last full proof: 2026-11-28 — every command driven
live, outputs captured under `.attestline-verify/evidence/feature-map-2026-11-28/`.

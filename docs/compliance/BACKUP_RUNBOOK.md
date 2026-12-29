# Backup Runbook — Attestline ISMS (ISO A.8.13, risk R-04)

Scope: the two stateful stores a deployment owns — the **org registry**
(`ATTESTLINE_ORG_STORE`) and the **artifact store**
(`ATTESTLINE_ARTIFACT_STORE`). Everything else is reconstructible: code from
git, indexes are rebuildable caches, audit events live in the deployment's
log pipeline (separate retention owner per DEPLOYMENT.md).

## What to back up, per backend

| Backend | Stores | Backup method |
|---|---|---|
| `file` (default) | `.attestline/orgs.json`, artifacts JSON | Copy file; writes are atomic (tempfile+`os.replace`), so a copy is always consistent |
| `sqlite` | `.attestline/orgs.db` (+ `-wal`, `-shm`) | `sqlite3 orgs.db ".backup backup.db"` — the .backup API, never a raw file copy while WAL is live |
| `postgres` | org + artifact tables | `pg_dump` the attestline schema; schedule per provider |

## Procedure

1. **Snapshot** — copy per the table above into a dated backup dir outside
   the deployment host.
2. **Verify** — restore check monthly, not just at disaster:
   - file: `python3 -m attestline.cli orgs list --store <copy>` returns orgs
   - sqlite: `sqlite3 backup.db "PRAGMA integrity_check"` → `ok`, then the
     same `orgs list --backend sqlite --store backup.db`
   - postgres: restore to a scratch DB, `SELECT count(*) FROM orgs`
3. **Retention** — keep 4 weekly + 3 monthly snapshots minimum; delete older
   per the information-deletion policy (A.8.10).
4. **Off-site** — at least one snapshot outside the primary failure domain
   (object storage or a second host).

## Restore

- file/sqlite: stop the server, replace the store file (and `-wal`/`-shm`
  for sqlite), restart. `/readyz` verifies the registry reads cleanly.
- postgres: `pg_restore` into the attestline schema, restart.

## Cadence and ownership

- **Frequency:** daily at minimum while any tenant has real data; the
  stores are small — cost is trivial.
- **Owner:** founder until first hire.
- **Evidence for auditors:** log each backup+verify in the
  `CORRECTIVE_ACTION_LOG.md` operational-records section (or wherever ops
  records live); a verified-restore entry is the artifact Stage 2 wants.

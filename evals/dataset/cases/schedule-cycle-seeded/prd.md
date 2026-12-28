# PRD: Deadlocked rollout

## Pipeline
- REQ-001 scaffold the schema.
- REQ-002 depends on REQ-001 emit the migration.

## Deadlock
- REQ-003 depends on REQ-004 open the channel.
- REQ-004 depends on REQ-003 acknowledge the channel.

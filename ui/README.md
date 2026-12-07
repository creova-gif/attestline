# Attestline UI

Interactive split-pane workspace for Attestline — a Next.js app that replaces the
static `web/canvas.py` HTML render with a live client over the FastAPI backend.

## Layout

- **Left pane — Living PRD:** the PRD markdown (editable), alignment-score
  strip, drift findings sorted by severity, and the generated edge-case
  checklist.
- **Right pane — Repository Contracts:** indexed `RepoMap` — models with
  fields, routes, telemetry events, and ADRs, each with `file:line` citations.

## Running

1. Start the API (requires `attestline[server]`):

   ```bash
   PYTHONPATH=src attestline serve --port 8000
   ```

2. Start the UI:

   ```bash
   cd ui
   npm install
   ATTESTLINE_API_URL=http://localhost:8000 npm run dev
   ```

3. Open http://localhost:3000, set the repo root and PRD path, paste or edit
   the PRD markdown, and run a drift audit.

## Configuration

| Env var               | Default                 | Purpose                                   |
| --------------------- | ----------------------- | ----------------------------------------- |
| `ATTESTLINE_API_URL`    | `http://localhost:8000` | Base URL of `attestline serve`              |
| `ATTESTLINE_API_TOKEN`  | —                       | Bearer token injected by the proxy route  |

The browser never talks to the Python API directly: `app/api/attestline/[...path]`
proxies `/api/attestline/<endpoint>` → `${ATTESTLINE_API_URL}/v1/<endpoint>`,
injecting `ATTESTLINE_API_TOKEN` server-side so no CORS setup is required.

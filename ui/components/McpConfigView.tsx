"use client";

import { useEffect, useState } from "react";
import { getMcpTools } from "@/lib/api";
import type { McpToolsResponse } from "@/lib/types";

type ClientTab = "cursor" | "claude" | "other";

const CURSOR_JSON = `{
  "mcpServers": {
    "attestline": {
      "command": "attestline",
      "args": ["mcp"]
    }
  }
}`;

const CLAUDE_CMD = "claude mcp add attestline -- attestline mcp";

function CopyButton({ text }: { text: string }) {
  const [copied, setCopied] = useState(false);
  return (
    <button
      type="button"
      className="btn ghost mcp-copy"
      onClick={() => {
        void navigator.clipboard.writeText(text).then(() => {
          setCopied(true);
          setTimeout(() => setCopied(false), 1500);
        });
      }}
    >
      {copied ? "Copied" : "⧉ Copy"}
    </button>
  );
}

export default function McpConfigView() {
  const [tab, setTab] = useState<ClientTab>("cursor");
  const [catalog, setCatalog] = useState<McpToolsResponse | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    getMcpTools()
      .then((res) => {
        if (!cancelled) setCatalog(res);
      })
      .catch((exc) => {
        if (!cancelled)
          setError(exc instanceof Error ? exc.message : String(exc));
      });
    return () => {
      cancelled = true;
    };
  }, []);

  const configLabel =
    tab === "cursor"
      ? ".cursor/mcp.json · user config"
      : tab === "claude"
        ? "claude mcp add · user scope"
        : "any MCP client · stdio";

  return (
    <section className="pane-spec" aria-labelledby="mcp-heading">
      <div className="pane-head">
        <h2 id="mcp-heading" className="sr-only">
          MCP server configuration
        </h2>
        <span className="tab on">MCP server</span>
        <span className="meta-right mono">
          {catalog ? `${catalog.count} tools · stdio` : "tool catalog"}
        </span>
      </div>

      <div className="scroll mcp-wrap">
        <div className="mcp-intro">
          <h3 className="mcp-title">MCP server</h3>
          <p className="mcp-sub">
            Attestline exposes a stdio MCP server — <code>attestline mcp</code> —
            so Cursor, Claude, and other MCP clients can index repos, audit
            drift, and generate checklists natively. Requires{" "}
            <code>pip install attestline</code> first.
          </p>
        </div>

        <div className="mcp-tabs" role="tablist">
          {(
            [
              ["cursor", "Cursor"],
              ["claude", "Claude"],
              ["other", "Other"],
            ] as const
          ).map(([key, label]) => (
            <button
              key={key}
              type="button"
              role="tab"
              aria-selected={tab === key}
              className={`mcp-tab${tab === key ? " on" : ""}`}
              onClick={() => setTab(key)}
            >
              {label}
            </button>
          ))}
        </div>

        <div className="mcp-card">
          <div className="mcp-card-head">
            <span className="mcp-card-title mono">{configLabel}</span>
            <CopyButton
              text={tab === "claude" ? CLAUDE_CMD : CURSOR_JSON}
            />
          </div>
          {tab === "claude" ? (
            <pre className="mcp-snippet mono">{CLAUDE_CMD}</pre>
          ) : (
            <pre className="mcp-snippet mono">{CURSOR_JSON}</pre>
          )}
          {tab === "cursor" ? (
            <p className="field-note">
              Project-scoped alternative: commit the same block as{" "}
              <code>.mcp.json</code> at the repo root (this repo ships one —{" "}
              <code>python3 -m attestline.cli mcp</code> with{" "}
              <code>PYTHONPATH=src</code> for source checkouts).
            </p>
          ) : null}
          {tab === "other" ? (
            <p className="field-note">
              Any MCP client that speaks JSON-RPC 2.0 over stdio can launch{" "}
              <code>attestline mcp</code> directly; add{" "}
              <code>--workspace-root /path/to/repo</code> to confine tool{" "}
              <code>repo_root</code> arguments to a directory.
            </p>
          ) : null}
        </div>

        <div className="mcp-card">
          <div className="mcp-card-head">
            <span className="mcp-card-title">
              TOOLS ADVERTISED · tools/list
            </span>
            {catalog ? (
              <span className="plug-chip plug-chip-ok">
                ✓ {catalog.count} tools
              </span>
            ) : null}
          </div>
          {error ? (
            <p className="field-note">Could not load tool catalog: {error}</p>
          ) : catalog ? (
            <div className="mcp-tools">
              {catalog.tools.map((t) => (
                <div key={t.name} className="mcp-tool">
                  <span className="mcp-tool-name mono">{t.name}</span>
                  <span className="mcp-tool-desc">{t.description}</span>
                </div>
              ))}
            </div>
          ) : (
            <p className="field-note">Loading tool catalog…</p>
          )}
        </div>

        <div className="mcp-card">
          <div className="mcp-card-head">
            <span className="mcp-card-title">STATUS</span>
          </div>
          <p className="field-note">
            The tool catalog above is served live by the API from the server's
            own definitions. The MCP server itself runs locally in your MCP
            client over stdio — Attestline cannot observe or test that handshake
            from here. Indexing happens on the client machine against local
            files; no repo content is sent unless a tool explicitly calls the
            hosted API.
          </p>
        </div>
      </div>
    </section>
  );
}

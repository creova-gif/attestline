"use client";

import { useState } from "react";
import type { RepoMap } from "@/lib/types";

type EvidenceTab = "models" | "routes" | "telemetry" | "adrs";

export default function ContractsPane({ repoMap }: { repoMap: RepoMap | null }) {
  const [tab, setTab] = useState<EvidenceTab>("models");

  return (
    <aside className="pane-evidence" aria-labelledby="contracts-pane-heading">
      <div className="pane-head">
        <h2 id="contracts-pane-heading" className="sr-only">
          Repository contracts
        </h2>
        <button
          type="button"
          className={`tab${tab === "models" ? " on" : ""}`}
          onClick={() => setTab("models")}
        >
          Models{repoMap ? ` (${repoMap.models.length})` : ""}
        </button>
        <button
          type="button"
          className={`tab${tab === "routes" ? " on" : ""}`}
          onClick={() => setTab("routes")}
        >
          Routes{repoMap ? ` (${repoMap.routes.length})` : ""}
        </button>
        <button
          type="button"
          className={`tab${tab === "telemetry" ? " on" : ""}`}
          onClick={() => setTab("telemetry")}
        >
          Telemetry{repoMap ? ` (${repoMap.telemetry.length})` : ""}
        </button>
        <button
          type="button"
          className={`tab${tab === "adrs" ? " on" : ""}`}
          onClick={() => setTab("adrs")}
        >
          ADRs{repoMap ? ` (${repoMap.adrs.length})` : ""}
        </button>
        <span className="meta-right">
          {repoMap ? `${repoMap.indexed_files.length} files` : "not indexed"}
        </span>
      </div>

      <div className="scroll">
        {!repoMap ? (
          <p className="empty-note">
            Index a repository to see its models, routes, telemetry, and ADRs.
          </p>
        ) : (
          <>
            {tab === "models" ? (
              repoMap.models.length === 0 ? (
                <p className="empty-note">No model contracts indexed.</p>
              ) : (
                repoMap.models.map((model) => (
                  <div
                    className="ev-card"
                    key={`${model.file_path}:${model.line}`}
                  >
                    <div className="ev-head">
                      <span className="badge method">model</span>
                      {model.name}
                      <code className="cite">
                        {model.file_path}:{model.line}
                      </code>
                    </div>
                    {model.fields.length > 0 ? (
                      <div className="ev-body">
                        <ul className="field-list">
                          {model.fields.map((field) => (
                            <li key={field.name}>
                              <code>{field.name}</code>:{" "}
                              {field.type_annotation}
                              {field.required ? "" : " (optional)"}
                            </li>
                          ))}
                        </ul>
                      </div>
                    ) : null}
                  </div>
                ))
              )
            ) : null}

            {tab === "routes" ? (
              repoMap.routes.length === 0 ? (
                <p className="empty-note">No route contracts indexed.</p>
              ) : (
                repoMap.routes.map((route) => (
                  <div
                    className="ev-card"
                    key={`${route.file_path}:${route.line}`}
                  >
                    <div className="ev-head">
                      <span className="badge method">{route.method}</span>
                      <span className="mono">{route.path}</span>
                      <code className="cite">
                        {route.file_path}:{route.line}
                      </code>
                    </div>
                    {route.request_model || route.response_model ? (
                      <div className="ev-body">
                        {route.request_model
                          ? `req ${route.request_model}`
                          : ""}
                        {route.request_model && route.response_model ? " · " : ""}
                        {route.response_model
                          ? `res ${route.response_model}`
                          : ""}
                      </div>
                    ) : null}
                  </div>
                ))
              )
            ) : null}

            {tab === "telemetry" ? (
              repoMap.telemetry.length === 0 ? (
                <p className="empty-note">No telemetry contracts indexed.</p>
              ) : (
                repoMap.telemetry.map((event) => (
                  <div
                    className="ev-card"
                    key={`${event.file_path}:${event.line}`}
                  >
                    <div className="ev-head">
                      <span className="badge kind">{event.source_kind}</span>
                      <span className="mono">{event.event_name}</span>
                      <code className="cite">
                        {event.file_path}:{event.line}
                      </code>
                    </div>
                    {event.properties.length > 0 ? (
                      <div className="ev-body">
                        props: {event.properties.join(", ")}
                      </div>
                    ) : null}
                  </div>
                ))
              )
            ) : null}

            {tab === "adrs" ? (
              repoMap.adrs.length === 0 ? (
                <p className="empty-note">No ADRs indexed.</p>
              ) : (
                repoMap.adrs.map((adr) => (
                  <div
                    className="ev-card"
                    key={`${adr.file_path}:${adr.line}`}
                  >
                    <div className="ev-head">
                      <span className="badge kind">{adr.status}</span>
                      {adr.adr_id} {adr.title}
                      <code className="cite">
                        {adr.file_path}:{adr.line}
                      </code>
                    </div>
                  </div>
                ))
              )
            ) : null}
          </>
        )}
      </div>
    </aside>
  );
}

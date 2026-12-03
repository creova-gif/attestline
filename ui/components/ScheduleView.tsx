"use client";

import { useState } from "react";
import { ApiError, planSchedule } from "@/lib/api";
import type { ScheduleItem, SchedulePlan } from "@/lib/types";

function ScheduleRow({ item }: { item: ScheduleItem }) {
  return (
    <tr className={item.critical ? "sched-row critical" : "sched-row"}>
      <td className="mono sched-req">{item.req_id}</td>
      <td className="sched-text">
        {item.text}
        {item.critical ? <span className="sched-crit-tag mono">CRITICAL</span> : null}
      </td>
      <td className="mono sched-section">{item.section}</td>
      <td className="mono sched-num">{item.depends_on.join(", ") || "—"}</td>
      <td className="mono sched-num">{item.earliest_start}→{item.earliest_finish}</td>
      <td className="mono sched-num">
        {item.earliest_finish > item.earliest_start
          ? `${item.latest_start}→${item.latest_finish}`
          : "—"}
      </td>
      <td className={`mono sched-num${item.slack === 0 && item.critical ? " sched-zero" : ""}`}>
        {item.earliest_finish > item.earliest_start ? item.slack : "—"}
      </td>
    </tr>
  );
}

export default function ScheduleView({
  repoRoot,
  prdPath,
  prdMarkdown,
}: {
  repoRoot: string;
  prdPath: string;
  prdMarkdown: string;
}) {
  const [plan, setPlan] = useState<SchedulePlan | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const run = async () => {
    setBusy(true);
    setError(null);
    try {
      setPlan(
        await planSchedule({
          prd_markdown: prdMarkdown,
          repo_root: repoRoot,
          prd_path: prdPath,
        }),
      );
    } catch (e) {
      setError(e instanceof ApiError ? e.message : String(e));
      setPlan(null);
    } finally {
      setBusy(false);
    }
  };

  return (
    <section className="pane-spec" aria-labelledby="sched-heading">
      <div className="pane-head">
        <div>
          <h2 id="sched-heading" className="sr-only">
            Schedule &amp; critical path
          </h2>
          <div className="ver-eyebrow mono">Scheduling · moat phase 5</div>
          <div className="ver-title">What has to happen in order — and what doesn&apos;t</div>
          <div className="ver-sub">
            Dependency extraction from explicit spec language, then a
            deterministic CPM pass: earliest/latest times, slack, and the
            critical path through your requirements.
          </div>
        </div>
        <button
          type="button"
          className="btn-primary"
          disabled={busy}
          onClick={() => void run()}
        >
          {busy ? "Computing…" : plan ? "Recompute" : "Build schedule"}
        </button>
      </div>

      {error ? <div className="ver-error">{error}</div> : null}

      {!plan && !busy ? (
        <div className="ver-idle">
          <p>
            Work items are your spec bullets (REQ-001…). Dependencies are
            extracted only from explicit phrases — &quot;depends on REQ-002&quot;,
            &quot;after the invoice pipeline&quot;, &quot;requires …&quot; — resolved
            against REQ ids, section names, and strong text matches. No
            invented estimates: every item has unit duration, so the plan
            reports sequence and slack, not calendar dates.
          </p>
          <p className="ver-idle-note mono">
            Cycles are reported, never silently broken.
          </p>
        </div>
      ) : null}

      {plan ? (
        <>
          {plan.cycles.length > 0 ? (
            <div className="sched-cycle warn">
              <strong>Dependency cycle detected</strong> —{" "}
              {plan.cycles[0].join(" → ")}. Cyclic items are listed but
              excluded from the schedule until the spec breaks the loop.
            </div>
          ) : null}

          <div className="ver-stats">
            <div className="ver-stat">
              <span className="ver-stat-n">{plan.item_count}</span>
              <span className="ver-stat-l mono">ITEMS</span>
            </div>
            <div className="ver-stat">
              <span className="ver-stat-n">{plan.edge_count}</span>
              <span className="ver-stat-l mono">DEPS</span>
            </div>
            <div className="ver-stat dim">
              <span className="ver-stat-n">{plan.items_without_deps}</span>
              <span className="ver-stat-l mono">NO DEPS</span>
            </div>
            <div className="ver-stat">
              <span className="ver-stat-n">{plan.project_duration}</span>
              <span className="ver-stat-l mono">DURATION*</span>
            </div>
            <div className="ver-stat">
              <span className="ver-stat-n">{plan.max_parallel_width}</span>
              <span className="ver-stat-l mono">MAX PARALLEL</span>
            </div>
            <div className="ver-stat warn">
              <span className="ver-stat-n">{plan.critical_path.length}</span>
              <span className="ver-stat-l mono">CRITICAL</span>
            </div>
          </div>

          {plan.critical_path.length > 0 ? (
            <div className="sched-critical mono">
              CRITICAL PATH:{" "}
              {plan.critical_path.map((id, i) => (
                <span key={id}>
                  {i > 0 ? " → " : ""}
                  <strong>{id}</strong>
                </span>
              ))}
            </div>
          ) : null}

          {plan.edges.length > 0 ? (
            <>
              <div className="dec-section mono">DEPENDENCY EDGES</div>
              <div className="sched-edges">
                {plan.edges.map((e) => (
                  <span key={`${e.src}-${e.dst}`} className="sched-edge mono">
                    {e.src} → {e.dst}
                    <em>{e.via}</em>
                  </span>
                ))}
              </div>
            </>
          ) : null}

          <div className="dec-section mono">SCHEDULE — unit durations, ES/EF · LS/LF · slack</div>
          <div className="sched-table-wrap">
            <table className="sched-table">
              <thead>
                <tr>
                  <th>REQ</th>
                  <th>Requirement</th>
                  <th>Section</th>
                  <th>Depends on</th>
                  <th>ES→EF</th>
                  <th>LS→LF</th>
                  <th>Slack</th>
                </tr>
              </thead>
              <tbody>
                {plan.items.map((i) => (
                  <ScheduleRow key={i.req_id} item={i} />
                ))}
              </tbody>
            </table>
          </div>

          <div className="ver-foot mono">
            *Duration is in unit steps (one per requirement), not days — no
            effort estimates exist in the spec. Dependencies come only from
            explicit language; {plan.items_without_deps} of {plan.item_count}{" "}
            items have none detected, so they can run in parallel. Engine{" "}
            {plan.engine}.
          </div>
        </>
      ) : null}
    </section>
  );
}

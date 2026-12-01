"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import {
  cancelBillingSubscription,
  createBillingCheckout,
  createBillingPortal,
  getBillingPlans,
  getBillingSummary,
  getOrgMe,
  resumeBillingSubscription,
} from "@/lib/api";
import type { BillingPlan, BillingSummary } from "@/lib/types";

function formatPrice(plan: BillingPlan): string {
  if (plan.price_cents_monthly === null) return "Custom";
  if (plan.price_cents_monthly === 0) return "$0";
  return `$${(plan.price_cents_monthly / 100).toFixed(0)}/mo`;
}

function formatQuota(quota: number): string {
  if (quota === 0) return "Unlimited";
  return `${quota.toLocaleString()} requests/mo`;
}

function statusLabel(summary: BillingSummary): string {
  if (summary.plan.id === "community" && !summary.plan_status) {
    return "Free plan";
  }
  if (summary.cancel_at_period_end) return "Cancels at period end";
  const map: Record<string, string> = {
    active: "Active",
    trialing: "Trial",
    past_due: "Payment past due",
    unpaid: "Unpaid",
    canceled: "Canceled",
    incomplete: "Incomplete",
    incomplete_expired: "Expired",
    paused: "Paused",
  };
  return map[summary.plan_status] ?? summary.plan_status;
}

function statusTone(summary: BillingSummary): "v" | "w" | "d" | "u" | "" {
  if (summary.plan.id === "community" && !summary.plan_status) return "";
  if (summary.cancel_at_period_end) return "u";
  switch (summary.plan_status) {
    case "active":
    case "trialing":
      return "v";
    case "past_due":
    case "unpaid":
      return "w";
    default:
      return "d";
  }
}

function PlanCard({
  plan,
  current,
  busy,
  onUpgrade,
}: {
  plan: BillingPlan;
  current: boolean;
  busy: boolean;
  onUpgrade: (planId: string) => void;
}) {
  const purchasable = plan.billing_status === "active" && plan.id !== "community";
  return (
    <div className="ev-card">
      <div className="ev-head">
        <span className="mono">{plan.name}</span>
        <span className={`chip ${current ? "v" : ""}`}>
          {current ? "current" : plan.billing_status}
        </span>
      </div>
      <p className="field-note">
        {formatPrice(plan)} · {formatQuota(plan.monthly_request_quota)}
      </p>
      <p>{plan.description}</p>
      <ul>
        {plan.features.map((feature) => (
          <li key={feature} className="field-note">
            {feature}
          </li>
        ))}
      </ul>
      {current ? null : purchasable ? (
        <button
          type="button"
          className="btn"
          disabled={busy}
          onClick={() => onUpgrade(plan.id)}
        >
          Upgrade to {plan.name}
        </button>
      ) : plan.billing_status === "planned" ? (
        <a
          className="btn ghost"
          href="https://github.com/creova-gif/pmcursor"
          target="_blank"
          rel="noreferrer"
        >
          Contact us about {plan.name}
        </a>
      ) : null}
    </div>
  );
}

export default function BillingView() {
  const [plans, setPlans] = useState<BillingPlan[]>([]);
  const [summary, setSummary] = useState<BillingSummary | null>(null);
  const [orgId, setOrgId] = useState<string | undefined>(undefined);
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [confirmCancel, setConfirmCancel] = useState(false);
  const latestRequest = useRef(0);

  const load = useCallback(async () => {
    const requestId = ++latestRequest.current;
    setError(null);
    try {
      const [planResp, me] = await Promise.all([
        getBillingPlans(),
        getOrgMe().catch(() => null),
      ]);
      if (requestId !== latestRequest.current) return;
      setPlans(planResp.plans);
      setOrgId(me?.org_id);
      const sum = await getBillingSummary(me?.org_id);
      if (requestId !== latestRequest.current) return;
      setSummary(sum);
    } catch (exc) {
      if (requestId !== latestRequest.current) return;
      setError(exc instanceof Error ? exc.message : String(exc));
    }
  }, []);

  useEffect(() => {
    void load();
    const params = new URLSearchParams(window.location.search);
    if (params.get("checkout") === "success") {
      setNotice(
        "Checkout complete — your plan activates as soon as Stripe " +
          "confirms the subscription (usually seconds).",
      );
    } else if (params.get("checkout") === "cancel") {
      setNotice("Checkout canceled — no changes were made.");
    }
  }, [load]);

  const checkout = async (planId: string) => {
    setBusy(`checkout:${planId}`);
    setError(null);
    try {
      const origin = window.location.origin;
      const resp = await createBillingCheckout({
        plan_id: planId,
        success_url: `${origin}/workspace?checkout=success`,
        cancel_url: `${origin}/workspace?checkout=cancel`,
        org_id: orgId,
      });
      window.location.href = resp.checkout_url;
    } catch (exc) {
      setError(exc instanceof Error ? exc.message : String(exc));
      setBusy(null);
    }
  };

  const portal = async () => {
    setBusy("portal");
    setError(null);
    try {
      const resp = await createBillingPortal({
        return_url: `${window.location.origin}/workspace`,
        org_id: orgId,
      });
      window.location.href = resp.portal_url;
    } catch (exc) {
      setError(exc instanceof Error ? exc.message : String(exc));
      setBusy(null);
    }
  };

  const subscriptionAction = async (action: "cancel" | "resume") => {
    setBusy(action);
    setError(null);
    try {
      if (action === "cancel") {
        await cancelBillingSubscription({ org_id: orgId });
        setNotice(
          "Cancellation scheduled — your plan stays active until the " +
            "end of the current billing period.",
        );
      } else {
        await resumeBillingSubscription({ org_id: orgId });
        setNotice("Subscription resumed — cancellation withdrawn.");
      }
      setConfirmCancel(false);
      await load();
    } catch (exc) {
      setError(exc instanceof Error ? exc.message : String(exc));
    } finally {
      setBusy(null);
    }
  };

  const effectiveQuota = summary
    ? summary.monthly_request_quota > 0
      ? summary.monthly_request_quota
      : summary.plan_request_quota
    : 0;
  const usagePct =
    summary && effectiveQuota > 0
      ? Math.min(100, Math.round((summary.usage_count / effectiveQuota) * 100))
      : null;

  return (
    <section className="pane-spec" aria-labelledby="billing-heading">
      <div className="pane-head">
        <h2 id="billing-heading" className="sr-only">
          Billing
        </h2>
        <span className="tab on">Billing</span>
        <span className="meta-right">plans, subscription, usage</span>
      </div>
      <div className="scroll">
        {error ? (
          <p className="error-banner" role="alert">
            {error}
          </p>
        ) : null}
        {notice ? <p className="field-note">{notice}</p> : null}
        {!summary ? (
          <p className="empty-note">Loading billing…</p>
        ) : (
          <>
            <div className="score-strip">
              <span className="chip v">{summary.plan.name}</span>{" "}
              <span className={`chip ${statusTone(summary)}`}>
                {statusLabel(summary)}
              </span>{" "}
              <span className="cite">
                {formatPrice(summary.plan)} ·{" "}
                {summary.usage_count.toLocaleString()} requests this period
                {usagePct !== null ? ` (${usagePct}%)` : ""}
              </span>
            </div>
            {usagePct !== null ? (
              <div
                className="score-strip"
                role="progressbar"
                aria-valuenow={usagePct}
                aria-valuemin={0}
                aria-valuemax={100}
                aria-label="Monthly request quota usage"
              >
                <div
                  style={{
                    width: `${usagePct}%`,
                    height: 6,
                    background: "var(--accent, #6c8cff)",
                    borderRadius: 3,
                  }}
                />
              </div>
            ) : null}
            {summary.cancel_at_period_end ? (
              <p className="error-banner" role="status">
                Your subscription cancels at the end of the current
                billing period. Resume any time before then to keep{" "}
                {summary.plan.name}.
              </p>
            ) : null}
            {summary.plan_status === "past_due" ? (
              <p className="error-banner" role="alert">
                Your last payment failed — update your payment method in
                the billing portal to avoid losing {summary.plan.name}.
              </p>
            ) : null}

            <h3 className="section-title">Plans</h3>
            <div className="score-strip" style={{ display: "block" }}>
              {plans.map((plan) => (
                <PlanCard
                  key={plan.id}
                  plan={plan}
                  current={summary.plan.id === plan.id}
                  busy={busy !== null}
                  onUpgrade={(id) => void checkout(id)}
                />
              ))}
            </div>

            {summary.has_stripe_customer ? (
              <>
                <h3 className="section-title">Manage</h3>
                <div className="score-strip">
                  <button
                    type="button"
                    className="btn ghost"
                    disabled={busy !== null}
                    onClick={() => void portal()}
                  >
                    Manage billing &amp; invoices
                  </button>
                  {summary.has_stripe_subscription &&
                  !summary.cancel_at_period_end ? (
                    confirmCancel ? (
                      <>
                        <span className="field-note">
                          Cancel at period end? You keep{" "}
                          {summary.plan.name} until then.
                        </span>
                        <button
                          type="button"
                          className="btn"
                          disabled={busy !== null}
                          onClick={() => void subscriptionAction("cancel")}
                        >
                          Confirm cancel
                        </button>
                        <button
                          type="button"
                          className="btn ghost"
                          disabled={busy !== null}
                          onClick={() => setConfirmCancel(false)}
                        >
                          Keep plan
                        </button>
                      </>
                    ) : (
                      <button
                        type="button"
                        className="btn ghost"
                        disabled={busy !== null}
                        onClick={() => setConfirmCancel(true)}
                      >
                        Cancel subscription
                      </button>
                    )
                  ) : null}
                  {summary.cancel_at_period_end ? (
                    <button
                      type="button"
                      className="btn"
                      disabled={busy !== null}
                      onClick={() => void subscriptionAction("resume")}
                    >
                      Resume subscription
                    </button>
                  ) : null}
                </div>
              </>
            ) : null}
          </>
        )}
      </div>
    </section>
  );
}

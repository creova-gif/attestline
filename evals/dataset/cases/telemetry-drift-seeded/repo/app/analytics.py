"""Product analytics emitters for the checkout funnel."""

posthog = None  # injected PostHog client


def record_checkout(order):
    track_event(
        "checkout.completed",
        {"plan_id": order.plan_id, "amount_cents": order.total_cents},
    )
    posthog.capture(
        order.user_id,
        "signup.started",
        {"source": order.source},
    )

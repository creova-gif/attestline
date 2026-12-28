"""Checkout pricing paths gated behind feature flags."""


def price(order):
    if variation("checkout.new-pricing", False):
        return compute_v2(order)
    if check_gate("checkout.express"):
        return express(order)
    if is_enabled("checkout.retry"):
        return retry(order)
    return compute_v1(order)

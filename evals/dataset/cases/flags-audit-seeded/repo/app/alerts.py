"""Alert digest delivery."""


def maybe_send_digest(user):
    if feature_flag("alerts.digest"):
        send_digest(user)

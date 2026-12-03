"""Notification fan-out for published alerts.

A delivery is recorded for every matching subscription. A channel is only ever
`queued` when a provider is configured for it; with no provider the row is
`blocked` with the reason, so the notification centre can show the truth rather
than a fake "sent" tick.

Nothing here sends an unpublished alert: the caller must pass a published row.
"""

from __future__ import annotations

import os
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from .store import Store

SEVERITY_RANK = {"information": 0, "advisory": 1, "watch": 2, "warning": 3, "emergency": 4}
RATE_LIMIT_PER_HOUR = 5


def channel_providers() -> Dict[str, Optional[str]]:
    """Provider identity per channel, or None when not configured."""

    return {
        "in_app": "nci-in-app",
        "email": os.environ.get("NCI_SMTP_PROVIDER", "").strip() or None,
        "sms": os.environ.get("NCI_SMS_PROVIDER", "").strip() or None,
        "whatsapp": os.environ.get("NCI_WHATSAPP_PROVIDER", "").strip() or None,
    }


def dispatch_for_alert(store: Store, alert: Dict[str, Any]) -> Dict[str, Any]:
    if alert.get("status") != "published":
        return {
            "dispatched": 0,
            "reason": "only a published alert is notified; this alert is not published",
        }
    if alert.get("evidence_class") == "official_warning":
        return {
            "dispatched": 0,
            "reason": (
                "official warnings are not re-sent by NCI; they are preserved and linked to the "
                "authorised issuer"
            ),
        }

    rank = SEVERITY_RANK.get(str(alert.get("severity")), 0)
    subscriptions = store.matching_subscriptions(alert["hazard_id"], alert["area_scope"], rank)
    providers = channel_providers()
    now = datetime.now(timezone.utc)
    outcomes: List[Dict[str, Any]] = []

    for subscription in subscriptions:
        channel = subscription["channel"]
        subscriber = subscription["subscriber_ref"]
        dedupe_key = f"{alert['id']}:{channel}:{subscriber}"
        provider = providers.get(channel)

        if not subscription.get("verified"):
            status, reason = "blocked", "subscription is not verified"
        elif provider is None:
            status, reason = "blocked", f"no {channel} provider is configured"
        elif store.recent_delivery_count(subscriber, now - timedelta(hours=1)) >= RATE_LIMIT_PER_HOUR:
            status, reason = "suppressed", f"rate limit: more than {RATE_LIMIT_PER_HOUR} notifications in an hour"
        else:
            status, reason = "queued", None

        inserted = store.record_delivery(
            alert_id=str(alert["id"]),
            subscriber_ref=subscriber,
            channel=channel,
            dedupe_key=dedupe_key,
            status=status,
            reason=reason,
            provider=provider,
        )
        if inserted:
            outcomes.append({"channel": channel, "status": status, "reason": reason})

    return {
        "dispatched": len(outcomes),
        "outcomes": outcomes,
        "providers": {channel: bool(name) for channel, name in providers.items()},
    }

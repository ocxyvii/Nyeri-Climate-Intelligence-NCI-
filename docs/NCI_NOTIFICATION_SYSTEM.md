# NCI notification system

Stage 12 · written 2026-12-01.

## 1. Rule

A delivery is recorded as `queued` only when a provider for that channel is
configured. Otherwise the row is `blocked` with the reason. NCI never reports a
message as sent when no message was sent, and never sends an unpublished alert.

## 2. Channels

| Channel | Provider | Status in this environment |
| --- | --- | --- |
| In-app | built in | Available. Rows are queued for verified subscribers. |
| Email | SMTP/provider via `NCI_SMTP_PROVIDER` | **Not configured** — rows blocked |
| SMS | approved SMS gateway via `NCI_SMS_PROVIDER` | **Not configured** — rows blocked |
| WhatsApp | WhatsApp Business API via `NCI_WHATSAPP_PROVIDER` | **Not configured** — rows blocked |

Provider identity is read from the environment at request time and shown on
`/notifications`, so the page reflects the deployment rather than a hard-coded
claim. No credentials are stored in the database or the repository.

## 3. Subscriptions and targeting

`notification_preferences` stores, per subscriber and channel:

- `subscriber_ref` — an internal reference, not an email address or phone number;
- `destination_hint` — a masked hint only (e.g. `e***@county.example`);
- `area_slugs` — empty means the whole county;
- `hazards` — empty means every hazard;
- `min_severity` — information, advisory, watch or warning;
- `verified` — a new preference is unverified and not eligible for delivery.

Matching uses `hazard_id` and `area_scope` of the published alert plus the
severity rank. A subscription restricted to Mathira never receives a Kieni alert.

Preferences are written through `POST /notifications/preferences`, protected by
the same operator credential as the alert workflow. A public self-service sign-up
is deliberately not exposed: collecting contact details without a verified
consent flow would be worse than not collecting them.

## 4. Deduplication and rate limits

- Unique dedupe key `alert_id:channel:subscriber_ref` — one delivery per alert per
  subscriber per channel, enforced by a unique index. A retry cannot double-send.
- Rate limit: at most **5** notifications per subscriber per rolling hour; beyond
  that the row is stored as `suppressed` with that reason.
- Fan-out happens **only** on the publish transition, and only for alerts whose
  `evidence_class` is not `official_warning` (official warnings are linked to
  their issuer, not re-sent by NCI).

## 5. Observed result (2026-12-01)

A test subscription was stored for Mathira, `strong_wind`, minimum severity
`watch`, on two channels and marked verified. On publishing a real strong-wind
alert:

```json
{"dispatched": 2,
 "outcomes": [{"channel": "in_app", "status": "queued", "reason": null},
              {"channel": "email", "status": "blocked", "reason": "no email provider is configured"}]}
```

The delivery ledger holds exactly those two rows. A second publish attempt from
the same alert was refused by the lifecycle (already published), and a re-run of
detection created no duplicate deliveries because the alert was reaffirmed rather
than republished.

## 6. What is not implemented

1. No email, SMS or WhatsApp gateway is configured, so nothing has been delivered
   outside NCI.
2. No subscriber-facing verification flow (code or double opt-in). Verification is
   an operator action until that flow is built.
3. No quiet hours, digesting or per-language templates.
4. In-app notifications are queued rows; there is no read/unread inbox UI beyond
   the alert centre and the notification ledger page.
5. No delivery retry worker.

These are stated as gaps rather than simulated. A channel row that says
"blocked — no provider configured" is the correct output for this deployment.

## 7. API

```http
GET  /notifications/summary      # channels, providers, delivery counts
POST /notifications/preferences  # operator-authenticated
```

`GET /notifications/summary` returns each channel with `provider_configured` and
`status`, plus counts by channel and status, and the preference totals with how
many are verified.

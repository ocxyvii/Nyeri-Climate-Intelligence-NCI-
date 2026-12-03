"""Stage 13 administration and operations service.

The module exposes guarded operational actions that cannot be performed from a
browser request: starting a provider synchronisation, retrying or cancelling a
job, and enabling or disabling a provider product. Every write is recorded in
``audit_logs`` with the administrator identity supplied by the Next.js guard.

Read-only administration data is served by the Next.js server routes directly
from PostgreSQL; this module exists for actions that must run inside the worker
process, next to the provider clients and their idempotency rules.
"""

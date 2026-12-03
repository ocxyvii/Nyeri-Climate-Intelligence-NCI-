# NCI Data Sync Configuration

**Table:** `live_sync_schedule` (one row per provider product)
**Worker:** `nci-live` (`services/climate-api/nci_live`)

---

## 1. Current schedules

| Provider | Product | Interval | Enabled | Rationale |
| --- | --- | --- | --- | --- |
| Open-Meteo | `open-meteo-forecast` | 60 min | true | Open-Meteo issues forecast runs hourly; polling faster only repeats the same run. |
| NASA POWER | `nasa-power-daily` | 720 min | true | POWER publishes daily values with multi-day latency; hourly polling would return identical data. |

Schedules are data, not code. Change them with SQL (or an admin tool) and the next worker poll picks the change up:

```sql
update public.live_sync_schedule
set interval_minutes = 180, updated_by = 'admin@example.org'
where provider_slug = 'open-meteo' and product_slug = 'open-meteo-forecast';

update public.live_sync_schedule set enabled = false where product_slug = 'nasa-power-daily';
```

Intervals are constrained to 5–10,080 minutes (7 days). A disabled schedule makes the worker skip the provider without touching its stored values.

---

## 2. When a provider is due

```
due  ⇔  schedule.enabled
   and  (health.last_attempt_at is null
         or health.last_attempt_at + interval ≤ now())
```

`nci-live sync --due` evaluates this in SQL; `nci-live loop` repeats it on a poll interval (default 300 s). A provider that has never run is due immediately.

## 3. Run windows and idempotency

The run window is the current time floored to the provider's interval:

```
idempotency_key = "<provider>:<product>:<window start in UTC>"
```

- A second invocation inside the same window updates the same job and the same observation rows.
- `data_observations` is unique on `(provider, product, location, variable, observed_at)`.
- `forecast_values` are replaced per run only.
- Measured: two forced Open-Meteo runs in the same hour left the observation count at 5,400.

## 4. Failure behaviour

| Situation | Worker behaviour |
| --- | --- |
| HTTP 4xx (bad request, wrong model) | No retry; job `failed`; error recorded; health `failing`; next attempt in 15 min |
| HTTP 429 / 5xx / timeout | Up to 3 attempts with 0.75 s, 1.5 s, 3 s backoff (capped 8 s); then failed |
| Provider returns valid JSON but no usable values | Job succeeds with a warning; health `degraded` |
| Database unavailable | The run fails before ingest; nothing is written; the CLI exits non-zero |
| One provider fails | Other providers still run (`run_due` isolates each) |

## 5. Rate limits and politeness

- Open-Meteo: one request per run covers all six points (multi-location parameter), so the hourly load is one request per hour.
- NASA POWER: one request per point, spaced by 0.6 s; six requests per 12-hour cycle.
- Both clients send a descriptive `user-agent` with a contact address and honour the provider's published terms.

## 6. Timezone rules

- The database stores `timestamptz`; every value is an absolute instant (UTC internally).
- The worker computes windows in UTC.
- The dashboard renders every time in **Africa/Nairobi** and labels it `GMT+3`.
- No stored timestamp is local-naive.

## 7. Missed-job recovery

- There is no in-memory queue to lose: due-ness is derived from the database on every poll.
- If the worker stops, the next start computes due providers from `last_attempt_at` and runs them, oldest first by schedule.
- `source_health.next_sync_at` tells an operator when the next attempt should occur; a `next_sync_at` in the past with no running job means the scheduler is down.
- A job stuck in `running` is visible in `/live/providers` (`running: true`). The worker never marks a job succeeded unless the write completed.

## 8. Operational commands

```bash
cd services/climate-api
export NCI_DATABASE_URL='postgresql://…'

nci-live sync --due                        # run every provider whose interval elapsed
nci-live sync --provider open-meteo --force # deliberate immediate run
nci-live status                            # health, schedule, last/next times
nci-live loop --interval 300               # long-running scheduler
nci-live loop --interval 60 --max-cycles 5 # bounded run for a test
```

Run the loop under a process supervisor (systemd, launchd, container restart policy). It holds no state beyond the database, so it can be restarted at any time.

## 9. Storage growth

Open-Meteo stores 5,184 hourly rows per run window. Because re-ingestion upserts, growth follows the rolling 72-hour horizon rather than the poll rate: roughly 5,184 new timestamps per day (72 horizon hours advancing 24 h/day × 12 variables × 6 points). NASA POWER adds 216 rows per published day-set. The forecast run table keeps one row per window and 336 values for it.

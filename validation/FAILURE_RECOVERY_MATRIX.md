# Failure / recovery matrix — Event Delivery Service (ground hop)

> Behaviour of the local delivery service per failure, with the test that shows it. All evidence is LOCAL_MEASUREMENT over loopback HTTP against the mock receiver. AI-assisted; requires human review. Status 2026-10-28 (Issue #6): every row is implemented on `main` (redrive: #52); all listed tests pass in the release-candidate regression (`TECHNICAL_VALIDATION_REPORT.md` §6).

| Failure | Detection | Automatic response | Operator action | Persistent state | Audit | Evidence (test) |
|---|---|---|---|---|---|---|
| HTTP 503 / 5xx | response status | retry with exponential backoff and deterministic jitter, capped; `max_attempts` | none, or redrive after `failed` (#52) | `deliveries.attempts`, `next_attempt_at`; `delivery_attempts` row | `attempt`, `retry_scheduled` | `test_retry_with_backoff_then_success_and_identical_payload`, `test_retries_progress_in_background` |
| HTTP 429 with Retry-After | status + header | retry no earlier than Retry-After (capped at `max_backoff_s`) | none | as above | as above | `test_retry_after_is_honoured` |
| HTTP 408 / 425 | status | retry (retryable class) | none | as above | as above | `RETRYABLE_STATUS` in `delivery/service.py` |
| HTTP 410 Gone | status | dead letter, no further attempts | redrive with `force_gone` (#52) | `status = dead_letter` | `dead_lettered` | `test_410_gone_dead_letters` |
| HTTP 400 / other 4xx | status | permanent failure, no retry | fix the receiver, then redrive (#52) | `status = failed` | `delivery_failed` (`non_retryable`) | `test_non_retryable_4xx_fails_immediately` |
| Timeout | `httpx.TimeoutException` | retry | none | as 5xx | `attempt` (`timeout`) | `test_timeout_is_retryable` |
| Connection refused | `httpx.TransportError` | retry | none | as 5xx | `attempt` (`connection_error`) | `test_connection_error_is_retryable` |
| Attempts exhausted | attempt count | `failed`; the event ends `failed` (terminal, never reopened) | redrive (#52; same `delivery_id`, frozen payload) | `status = failed` | `delivery_failed` (`attempts_exhausted`) | `test_attempts_exhausted_marks_event_failed` |
| Lost response (receiver accepted, sender saw an error) | — | resend with the same `webhook-id`; the receiver answers `duplicate: true`; one workflow item | none | — | `attempt` | `test_receiver_deduplicates_redelivery_after_lost_response` |
| Persistent endpoint outage | consecutive transient failures ≥ threshold (opt-in breaker) | breaker opens: due rows deferred without attempts; one half-open probe after cool-down; cool-down × factor, capped | none; state via `GET /v0/delivery/endpoints` | `endpoint_health` | `breaker_opened` / `breaker_deferred` / `breaker_half_open` / `breaker_closed` | `test_breaker.py` (#35); `test_breaker_dispatch.py` (#43) |
| Endpoint recovers | probe 2xx | breaker closes; deferred rows go out in priority order | none | `endpoint_health` reset | `breaker_closed` | `test_deferral_keeps_the_retry_budget_and_probe_success_closes` (#43) |
| One endpoint down, others healthy | per-endpoint breaker | other endpoints continue in the same round (no head-of-line blocking) | none | — | — | `test_open_endpoint_does_not_block_another_endpoint` (#43) |
| Process restart / crash mid-attempt | `in_flight` rows at start | rows return to `pending`, due now; the receiver de-duplicates the resend | none | `deliveries` | `recovered_in_flight` | `test_in_flight_rows_are_recovered_on_start`, `test_stop_and_restart_loses_nothing_and_duplicates_nothing` |
| Restart while a breaker is open | persisted state | still open after restart; no burst | none | `endpoint_health` | — | `test_open_state_survives_restart` (#43) |
| Duplicate ingest / enqueue | `event_id` / `delivery_id` uniqueness | duplicate ingest rejected (409); enqueue is a no-op | none | UNIQUE constraints | — | `test_enqueue_idempotent_and_duplicate_ingest_rejected` |
| Duplicate acknowledgment | `ack_id` / Idempotency-Key | idempotent replay returns the original | none | `acknowledgments` | `acknowledged` once | `test_ack_rules_and_idempotency` |
| Duplicate redrive request | `redrive_id` | idempotent | — | `delivery_redrives` | `delivery_redrive_requested` once; `delivery_redrive_duplicate` for the replay | `test_redrive.py::test_same_redrive_id_is_idempotent`, `::test_derived_redrive_id_deduplicates_a_double_submit` |
| Unconfigured recipient | no endpoint for a routed recipient | delivery `failed` (`no_endpoint_configured`); event fails honestly | configure the endpoint | `deliveries` | `delivery_unroutable` | `test_unroutable_recipient_fails_event_honestly` |
| Non-loopback endpoint configured | config validation | refused at load time (safety guard) | — | — | — | `test_non_loopback_endpoints_are_refused` |
| Concurrent API read during dispatch | — | store reads serialised by the lock; no wrong reads | — | — | — | `test_store_concurrency.py` (#42) |
| Audit tampering (edit or delete inside the chain) | `verify_audit()` | reports invalid, with the first bad sequence | investigate | `audit_log` | — | `test_audit_chain_detects_tampering_and_deletion` (tail truncation needs an external anchor, L-33) |

**Transport retries vs application de-duplication vs operator redrive**
- **Transport retries:** automatic, within `max_attempts`, with the same `delivery_id` and payload bytes.
- **Application de-duplication:** the receiver keys on `webhook-id` = `delivery_id`, so a resent or redriven message never creates a second workflow item.
- **Operator redrive:** an explicit, audited request (#52, `delivery-redrive` / `POST /v0/deliveries/{id}/redrive`) that gives a `failed` or `dead_letter` delivery a new attempt budget. It keeps the same `delivery_id` and frozen payload, and never reopens the Event Object.

Delivery is at-least-once with receiver de-duplication. **No exactly-once transport is claimed.**

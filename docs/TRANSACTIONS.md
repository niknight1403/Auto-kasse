# Sprint 07 – Pilot transaction lifecycle

The local operator-token protected API supports opening a transaction for a previously stored INSTANT_APPROVED pilot pass with a versioned price snapshot, reading the transaction, and cancelling it with a reason. The server takes the amount and item lines from the stored pass, never from a client-supplied amount. Flagged passes cannot be opened, even if a review note exists: an actual corrected cart flow is still required.

- POST /api/transactions with {"pass_id":"..."} creates one transaction per pass.
- GET /api/transactions/{transaction_id} retrieves the saved snapshot and event journal.
- POST /api/transactions/{transaction_id}/cancel with {"reason":"..."} records cancellation.
- Supply X-Operator-Token as described in PILOT.md; do not include personal data in reasons.

SQLite uniqueness and BEGIN IMMEDIATE serialize conflicting opens. Repeated opens return the current existing record, including cancelled records. Identical cancellation retries return the existing record; conflicting reasons are rejected. Transaction creation and cancellation each append an event in the same database transaction. Price snapshots remain unchanged. The event journal is append-only through this API, not tamper-proof storage against a database administrator.

Only PAYMENT_UNAVAILABLE and CANCELLED states exist. This is intentionally not a payment provider, a live charge, a refund, or a fiscal receipt. All responses explicitly deny payment authorization and physical gate opening. Synthetic and unverified sensor-pass provenance is preserved. Historical passes without catalog fingerprints require a new capture before opening a pilot transaction. The current shopper interface does not yet expose these endpoints.

Before commercial use, integrate authenticated merchant and device identities, corrected cart revisions, a real payment provider using official interfaces, signed and replay-safe provider events, reconciled transaction totals, certified fiscal integration, privacy/retention controls, independent security and hardware acceptance. Do not equate pilot INSTANT_APPROVED with permission to charge a customer. CI regression tests include concurrent opens, authorization, retries and blocked payment semantics.

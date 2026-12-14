# Sprint 08 – Digital pilot documents

The local operator-token protected routes GET /api/transactions/{transaction_id}/pilot-receipt and GET /api/transactions/{transaction_id}/pilot-receipt.txt return a JSON and printable text representation of the persisted transaction. Both are explicitly marked test documents, not fiscal receipts or proof of payment.

The document uses the stored versioned pricing snapshot rather than current catalog prices. It checks quantity, line amounts, discounts, deposits, total and illustrative VAT totals for consistency before returning the document. Amounts are integer cents. SHA-256 fingerprints the canonical JSON representation without the hash field; the hash is for content comparison, not a TSE signature or tamper-proof certification. A cancelled transaction displays its current state and retains the original item prices. Its document fingerprint changes to reflect the new state.

All responses have fiscal_receipt=false, payment_authorized=false, gate_open=false and tse_status=NOT_CONFIGURED. No fiscal provider calls, TSE signatures, DSFinV-K exports or live sales are performed. The text format is intended for local pilot inspection; no printer driver or customer distribution is implemented.

Before commercial use, select an authorized certified fiscal solution, verify applicable legal requirements and implement its documented transaction lifecycle, reconciliation and export. Obtain real fiscal provider credentials through a secure authorized process. Independently validate tax treatment, receipt format, retention, privacy and operational fallback. The internal document hash cannot replace certified fiscal security. CI tests exercise stored snapshots, authorization, duplicate reads, cancellation and inconsistent data rejection.

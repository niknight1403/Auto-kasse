# CartPulse 2.1 – Non-fiscal pilot audit

The authenticated GET /api/pilot-audit/export endpoint exports all stored pilot transactions (maximum 500 transactions and 20 MB canonical JSON; no silent truncation) in a consistent SQLite snapshot. It validates stored pass and receipt amounts, transaction opening/cancellation events, and the known Stripe test attempt journal. Provider observations are stored pilot records, not a new Stripe API verification. It excludes key fingerprints and credentials. It does not include unrelated passes or constitute a complete store journal.

Each record includes a non-fiscal test receipt and transaction events. Records are linked by SHA-256 inside the export, and the complete payload has a canonical SHA-256. Save the JSON privately and preserve its export_sha256 independently in a trusted location. The offline verifier checks against that independently retained digest:

```sh
PYTHONPATH=src python -m cartpulse.fiscal_audit private-audit/export.json --expected-sha256 YOUR_INDEPENDENTLY_RETAINED_DIGEST
```

This checks integrity of a particular export, not authenticity or completeness of the original database. An attacker able to replace both the export and its independently retained fingerprint could defeat the comparison. The chain is constructed at export time, not an append-only signed transaction log. It is not a certified TSE, DSFinV-K export, tax receipt, trusted timestamp or proof of payment. Actual revenue remains null; all payment, fiscal and gate authorization flags remain false. Limit access and protect retention of private exports. Do not expose the operator token or commit export files.

CI covers empty exports, immutable pricing validation through the receipt code, ordinary cancellation, test provider cancellation with fixture responses, missing opening events and modified export contents. Real certified fiscal integration, vendor credentials, full lifecycle, export requirements, independent compliance review and physical retail acceptance remain separate work.

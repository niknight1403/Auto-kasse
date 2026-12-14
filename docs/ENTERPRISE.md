# Sprint 12 – Local enterprise inventory interchange

CartPulse exposes a versioned JSON interface for complete store inventory snapshots, supplier directories and per-SKU reorder planning. This is a local pilot interchange contract, not a certified SAP, Microsoft Dynamics or other vendor-specific integration.

Configure CARTPULSE_STORE_TOKENS as a private JSON object mapping store IDs to distinct random secrets of at least 32 characters. Generate secrets with Python secrets.token_urlsafe(32). Never commit the environment or secrets. Send the appropriate X-Store-Token header. A global operator token is not accepted by these routes. The existing checkout, catalog, ROI and operator APIs are not tenant-isolated by this module; the deployment must remain local-only.

Routes:
- PUT /api/enterprise/stores/{store_id}/snapshot imports a complete snapshot.
- GET /api/enterprise/stores/{store_id}/snapshot exports the latest snapshot.
- GET /api/enterprise/stores/{store_id}/snapshot/{revision} exports an exact historical revision.
- POST /api/enterprise/stores/{store_id}/planning/{sku_id} calculates a recommendation using stored supplier lead time, stock and demand history. Optional body fields: review_days (default 2), safety_days (default 1).

The import body includes revision (starting at 1), as_of (ISO date), source (scenario or merchant_supplied_unverified), suppliers (supplier_id, name, lead_days) and items (sku_id, supplier_id, on_hand, reserved, incoming_within_lead_time, pack_size, history containing daily day/units records). Every item requires 14–180 consecutive days ending at as_of. Each snapshot holds at most 500 items and 500 suppliers. Duplicate references and unknown suppliers are rejected. Revisions must advance by one and dates must not regress. Identical retries return the stored result; conflicting retries fail. Stored records and planning results carry source and snapshot fingerprint.

No external ERP connection, supplier order, stock mutation in a retailer's system, payment or verified revenue is executed. Credentials are scoped to this module only, not a complete enterprise identity system. Before production, add authenticated TLS, centrally managed individual identities, rate/body limits, tenant-scoped checkout and catalog, database migrations, audit/retention policies, vendor-specific mappings, large-assortment performance testing and real authorized merchant data. Test fixtures cover isolation, revision checks and the supplier planning contract.

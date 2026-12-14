# Sprint 06 – Merchant product catalog

Import a retailer-authorized UTF-8 comma-separated CSV file outside the repository. The import CLI requires all columns (including explicit zero deposit and promotion values where appropriate):
```csv
sku_id,gtin_ean,name,category,unit_price_cents,vat_rate_bps,pfand_cents,nominal_weight_g,weight_tolerance_g,promo_type,promo_value
SKU-EXAMPLE,4006381333931,Example product,Example,259,700,0,1035,18,NONE,0
```
This row is illustrative, not an actual product/GTIN assignment. Preserve leading zeros in GTIN strings. Use integer cents, VAT basis points and gram weights; only 700/1900 basis points are supported by this pilot, not a complete tax classification system. Promotions: NONE or MULTI_BUY_3_FOR_2 with promo_value=0, PERCENT_OFF with value 1–100. Validate actual product identity, taxes, deposit and promotions with the merchant before any live use.

```sh
PYTHONPATH=src python -m cartpulse.catalog_import /private/catalog.csv /private/catalog.json
export CARTPULSE_CATALOG_FILE=/private/catalog.json
PYTHONPATH=src uvicorn cartpulse.api:app --host 127.0.0.1 --port 8000
```
For Docker, mount the private snapshot read-only and set CARTPULSE_CATALOG_FILE to its container path. Restart the service for changes. Do not commit commercial catalogs. Import rejects invalid or duplicate SKU/GTIN, invalid numeric data, missing/extra columns and oversized files. It writes a sorted snapshot atomically. Startup fails on a missing or invalid configured snapshot, rather than silently reverting to sample prices. SHA-256 detects accidental content changes; it is not a signature or proof of merchant authorization.

GET /api/catalog/info exposes the active catalog fingerprint and source. New pass results record the catalog fingerprint, source and item prices. Retrying an identical stored pass returns the original result, even after catalog changes. Existing historical results are not retroactively modified. The synthetic simulator retains its independent sample catalog and is not mixed into merchant product pricing. The API remains local-only, not a production POS. No automatic ERP synchronization, price change approval, weighable item support, age-check, fiscal receipt or actual payment is claimed. No real merchant catalog was supplied for testing; regression fixtures are illustrative.

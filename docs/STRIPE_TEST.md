# Stripe Terminal test preparation

The local pilot now has an opt-in server-side PaymentIntent adapter. It uses Stripe's official API at https://api.stripe.com/v1, pinned to 2026-11-18.endive, with EUR and card_present. Reference:
- https://docs.stripe.com/api/payment_intents/create
- https://docs.stripe.com/api/payment_intents/retrieve
- https://docs.stripe.com/api/idempotent_requests
- https://docs.stripe.com/terminal/payments/collect-card-payment?terminal-sdk-platform=server-driven

Set CARTPULSE_ENABLE_STRIPE_TEST=1 and CARTPULSE_STRIPE_TEST_KEY to an authorized Stripe test secret (sk_test_ or rk_test_) in the private process environment. Never commit secrets, paste them into logs, or use live keys. Keep service bound to localhost. Operator token required. Open a synthetic pilot transaction using the existing API.

POST /api/transactions/{transaction_id}/stripe-test reserves a durable attempt before issuing the provider request and uses the immutable stored amount; no client-supplied amount or card data. Retrying uses the same Stripe idempotency key and test key fingerprint; unresolved attempts older than 20 hours require manual reconciliation rather than blind recreation. A test key change also requires reconciliation. GET on the same path retrieves a fresh provider observation and checks mode, ID, currency, amount, transaction metadata and successful received amount. Raw provider secrets and response bodies are not returned. Local transaction cancellation is blocked once a Stripe test attempt has been reserved, until a future reconciliation/cancellation workflow is implemented.

Only synthetic open transactions may create test intents. No reader registration, card collection, terminal process call, capture/refund, webhook handling or provider cancellation is implemented. No real money is charged. Even a provider test success does not authorize payment in CartPulse, a fiscal receipt or opening a gate. CI uses isolated provider contract fixtures and HTTP mock transport; these do not verify a real Stripe account or terminal. A live test API call requires an authorized test key and explicit opt-in. Test-mode operation, hardware acceptance, actual payment flow, reconciliation, merchant authentication, fiscal compliance and production review remain open.

# CartPulse 2.1 – Stationary sensor fusion

This local CLI connects actual camera acquisition, the trained local detector, calibrated multi-view association, read-only serial scale sampling and a validated merchant catalog snapshot. It evaluates a single stationary cart, not a continuous moving checkout lane.

Install requirements.txt and requirements-camera.txt. Prepare the capture config, rig poses, model and merchant catalog snapshot according to CAMERA_CAPTURE.md, CAMERA_GEOMETRY.md, LOCAL_DETECTOR.md and MERCHANT_CATALOG.md. Use a private capture directory (mode 700). Use only a supervised authorized area without people, a stationary cart and a locally connected scale whose supported ASCII stream and calibration have been independently measured.

Example invocation (all calibration/device values are illustrative; replace them with measured values):

```sh
PYTHONPATH=src python -m cartpulse.live_fusion camera-config.json private-rig.json private-dataset/model.json private-catalog.json private-captures --port /dev/ttyUSB0 --zero-g 0 --span-raw-g 10000 --span-reference-g 10000 --tare-g 21500 --cart-type STANDARD_METAL_WIRE --controlled-area
```

The program takes five serial samples before and after the camera capture; it clears buffered input at the beginning of each sample batch on the real device. It uses the common host monotonic clock, checks bracketing of the capture, a maximum total bracket of 5 seconds and a maximum 2-second gap on either side. Both scale batches must be stable, with spread and between-batch gross weight difference at most 20 g. The catalog-based tolerance is 65 g plus half the per-item tolerance, capped at 500 g; these are provisional pilot settings, not certified metrology. Unresolved vision groups, unknown catalog SKUs, absent multi-view candidates, inconsistent tare or weight mismatch block the aggregate candidate total.

The report includes review-required candidate line items and integer-cent prices including configured discounts/deposits, net weights before and after, alerts, catalog/manifest/model fingerprints and measured elapsed processing time. No tax receipt is generated. The report remains OPERATOR_ASSIST even when consistency checks pass. No checkout API submission, transaction, charge or physical gate action occurs. A matching weight does not prove that the correct products or all products were recognized.

Host grab timestamps are not camera exposure timestamps. Serial timestamps indicate host sample completion, not instrument-attested times. Camera opening and slow drivers may exceed the bracket; use a supervised process timeout. This is not hard-real-time software; no latency guarantee is made. Images are retained only as configured crops, which are not anonymized; the capture session may remain for authorized investigation if a later sensor or inference stage fails. Apply private storage and retention rules. Real pilot acceptance requires measured scale and camera calibration, synchronization, actual product datasets, static-cart repeatability, disconnect and tampering tests, and independent safety/payment/fiscal review.

CI executes actual OpenCV video decoding, local detector training and inference, geometry, pyserial loopback framing and catalog reconciliation using synthetic fixtures. It also checks stale timestamps, unstable scales, changes in weight, unknown SKUs and unresolved vision. This is end-to-end software verification, not physical hardware acceptance.

# CartPulse 2.1 – Hardware diagnostics

The local preflight CLI checks camera/rig compatibility, detector labels against the merchant catalog, frame acquisition, resolution, crop brightness/contrast/detail and host-side grab skew. It reads three five-sample scale batches against a declared known gross reference load. No images are saved and no commands are sent to the scale. This is diagnostic software, not calibration certification or a hardware acceptance result.

Use the same private configuration, rig, trained model and validated catalog as the stationary fusion CLI. Install requirements.txt and requirements-camera.txt. Use a supervised authorized area without people, a stationary cart and an independently measured reference gross load. Example values below are illustrative and must be replaced with actual calibrated settings.

```sh
PYTHONPATH=src python -m cartpulse.hardware_diagnostics camera-config.json private-rig.json private-dataset/model.json private-catalog.json --port /dev/ttyUSB0 --zero-g 0 --span-raw-g 10000 --span-reference-g 10000 --tare-g 21500 --reference-g 22500 --cart-type STANDARD_METAL_WIRE --controlled-area
```

The report contains separate configuration, camera and scale checks, model/rig/catalog hashes and diagnostic alerts. A blocked preflight returns exit code 2. Defaults: ROI mean 25–230, standard deviation at least 8, Laplacian variance at least 20; gross reference error and between-batch repeatability at most 20 g. Optional --limits JSON supplies pilot threshold overrides. Use a textured reference target in every ROI; these image metrics are heuristics, not accuracy guarantees. Host grab skew is not exposure synchronization. The scale reference is supplied by the operator, not independently verified by the program. Three batches at one load cannot establish linearity or repeatability across the operating range. A driver may hang; apply an external process timeout and do not proceed on timeout or nonzero exit.

## Physical acceptance (not performed by CI)

- Record actual camera models, firmware, physical mounting, intrinsics, calibration target and measured reprojection/localization error across the cart.
- Confirm synchronized exposures, repeatability under motion/occlusion, representative lighting and actual labeled retail products.
- Use independently traceable reference masses across the operating range; repeat loading/unloading, test tare, drift and disconnect/reconnect under supervision.
- Verify fail-closed behavior with missing cameras, wrong resolution, unstable weights, stale sensor data and ambiguous product matches.
- Record evidence and independent sign-off; never treat PREFLIGHT_CHECKS_PASSED as a certified hardware or commercial acceptance. No payment or gate control is permitted.

CI executes actual OpenCV decoding of generated video fixtures and pyserial loopback framing, plus configuration and diagnostic report tests. These are software checks only. Physical devices, production certification and any guarantee of recognition accuracy remain outstanding.

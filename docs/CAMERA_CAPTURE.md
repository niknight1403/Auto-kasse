# CartPulse 2.1 – multi-camera acquisition

The optional OpenCV module reads local camera device indices, not network streams. It requests a configured resolution, grabs one frame from each configured device, rejects excessive host-side grab skew and unexpected resolutions, then writes only the configured rectangular crops and a SHA-256 manifest to a private session directory. This is acquisition evidence, not product recognition, calibrated camera geometry, actual exposure synchronization or hardware attestation.

Install on a trusted Linux pilot computer with Python and supported local USB cameras:

```sh
pip install -r requirements.txt -r requirements-camera.txt
mkdir -m 700 private-captures
```

Save a private camera configuration as JSON, e.g.:

```json
{
  "width": 640,
  "height": 480,
  "max_grab_skew_ms": 100,
  "cameras": [
    {"camera_id": "left", "device": 0, "roi": [100, 100, 400, 280]},
    {"camera_id": "right", "device": 1, "roi": [120, 100, 400, 280]}
  ]
}
```

Adjust device indices, resolution and ROI to the real rig; these values are examples, not hardware discovery or calibration. Test only in an authorized controlled area without people, then run:

```sh
PYTHONPATH=src python -m cartpulse.capture camera-config.json private-captures --controlled-area
```

A successful session contains one PNG crop per camera and manifest.json. The application stores no full frames; however cropping does not anonymize images, and camera buffers may still contain full frames. Protect the directory, avoid personal data, and define retention before any field use. Host timestamps measure completion of sequential grab operations, not sensor exposure times. A stalled camera driver may block; run under a supervisor with a process timeout. No direct checkout submission occurs. Do not assign arbitrary confidence or 3D locations to captures.

Tests decode generated MJPEG video files using real OpenCV, check crop dimensions and hashes, reject invalid configurations and prevent partial sessions on resolution failure. These files are synthetic fixtures, not a physical camera acceptance test. Real camera compatibility, synchronization, geometry calibration, scale integration, representative training data and recognition performance remain open. No payment or barrier control is permitted.

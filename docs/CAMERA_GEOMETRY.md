# CartPulse 2.1 – Camera geometry

The offline geometry module estimates a camera pose from known 3D landmarks and their corresponding image pixels using OpenCV solvePnP. Intrinsics and lens distortion must be measured independently for the actual camera, lens, focus and resolution. This module does not estimate intrinsics or automatically detect landmarks. The fixed cart coordinate system matches GatePassInput: x from -0.3 to 0.3 m, y from -0.5 to 0.5 m, z from 0 to 0.6 m. Use a rigid, measured calibration fixture and consistent coordinates across all cameras.

Install optional dependencies using requirements-camera.txt. For each camera prepare a JSON object with camera_id, intrinsics (width, height, fx, fy, cx, cy, distortion containing k1,k2,p1,p2,k3), training (8–200 distinct noncoplanar landmarks) and validation (4–100 independent noncoplanar landmarks). Each landmark has world (3 coordinates in meters) and pixel (2 coordinates in full-frame pixels). Do not use the training landmarks again for validation. The pose is rejected if the training RMSE exceeds 2 px, validation RMSE exceeds 3 px or maximum validation error exceeds 5 px.

```sh
PYTHONPATH=src python -m cartpulse.geometry pose left-landmarks.json > left-pose.json
```

Repeat for each camera. To triangulate a single physical point, prepare a JSON object with cameras (2–8 saved pose objects) and observations (2–8 objects containing camera_id and pixel). Pixel coordinates must be converted from the retained image crop to the full-frame coordinate system by adding the ROI x/y offsets from the capture manifest. All observations must refer to the same physical point in a static cart; neither this tool nor the acquisition module verifies temporal exposure synchronization or product identity. Do not mix correspondences from different articles or sessions.

```sh
PYTHONPATH=src python -m cartpulse.geometry triangulate observations.json
```

The solver undistorts pixels, computes camera centers and world-space rays, estimates their least-squares intersection and rejects insufficient camera baseline (under 5 cm), insufficient ray separation (under 5 degrees), ill-conditioned geometry, points outside the cart volume or behind a camera, and individual reprojection errors over 4 pixels. These are pilot rejection thresholds, not certified measurement tolerances. Output coordinates, errors and baseline are inspection aids. The result requires review and never authorizes payment or a physical gate.

CI uses numerically generated projections with known poses and points, including lens distortion, an independent validation set, inconsistent correspondences and coincident cameras. This verifies the mathematical implementation, not a physical rig. Before store use, measure real intrinsics, calibration target tolerances, repeated localization errors across the entire cart, occlusion, lighting, drift and synchronization. Automatic object detection and cross-camera identity association remain separate work. Keep calibration and capture files private. No external service or paid model is required.

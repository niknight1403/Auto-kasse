# CartPulse 2.1 – Local object detector

This experimental supervised detector combines HOG shape features and RGB histograms with a class-balanced regularized linear model. It searches square windows at several scales, rejects background and low score/margin candidates, suppresses overlapping detections, and rejects strongly overlapping rival classes. It runs locally on CPU without an API, model download or cloud inference.

Install requirements.txt and requirements-camera.txt. Prepare a private dataset directory with a JSON training manifest: a list of objects with image (path relative to the manifest) and sku_id (the merchant SKU or __background__ for negative examples). Supply 9–2000 distinct manually labeled crops, at least two SKU classes and background, with at least three examples per class. These are minimum software constraints, not sufficient data for production accuracy. Use representative product packaging, orientations, lighting, partial occlusions and hard negative examples. Keep entire capture sessions separate between training and evaluation. Exact duplicate decoded crops are rejected, but near-duplicates and session leakage are not automatically detected.

```sh
PYTHONPATH=src python -m cartpulse.detector train private-dataset/train.json private-dataset/model.json
PYTHONPATH=src python -m cartpulse.detector detect private-dataset/model.json private-captures/session-example/left.png --sizes 32 48 64 96 128
```

The model file is JSON numeric coefficients, labels and training digests, not executable pickle. The train command refuses to overwrite an existing model. Input images are local single-frame PNG/JPEG/WebP files with pixel and byte limits. Output includes candidate SKU, square box_xywh in decoded image coordinates, uncalibrated score and margin, window count and ambiguous group count. A detected box is not a verified item count or exact article geometry. Add ROI offsets before using full-frame coordinates. The score is not a probability and must not be copied into the checkout engine confidence field.

Default acceptance score 0.55 and margin 0.2 are provisional. The detector caps windows and candidate groups; a budget overflow requires review rather than silently truncating output. Background classification is not guaranteed out-of-distribution rejection. Dense/occluded or non-square products, similar packaging, and overlapping objects may be missed or duplicated. The module cannot automatically associate objects across cameras and does not submit gate passes.

CI trains on deliberately synthetic shape/color crops and locates two objects in a separate composite image. It also checks background rejection, invalid coefficients, duplicate data and window limits. This proves an executable trained detection pipeline, not a trained retail model, physical camera validation or retail accuracy. Next requirements: real labeled datasets with session-disjoint holdout, per-class precision/recall and count errors, unknown product rejection evaluation, cross-camera association with geometry, independent weight verification and supervised pilot acceptance. Payment and gate authorization remain false.

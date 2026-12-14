# Sprint 03 – Local vision baseline

This offline experimental nearest-reference classifier reads actual JPEG, PNG or WebP product crops. It downsamples RGB images, learns labeled reference vectors and reports candidates with distance and separation from the second class. Distances are not calibrated confidence probabilities. It never authorizes payment or opens a gate. No cloud calls, pretrained weights or downloaded training images.

## Local dataset

Use retailer-authorized, isolated product crops without people or customer information. Keep images and model artifacts outside Git. Separate training, tuning and final evaluation by physical product instance, capture session and store; exact image duplicates are rejected, but near-duplicates and session leakage still require manual dataset governance. Include unfamiliar products, package variants, reflections, occlusions and poor lighting. Example train.json in a dataset directory:
```json
[
  {"sku_id":"SKU-MILK-01","image":"milk-front.png"},
  {"sku_id":"SKU-BREAD-01","image":"bread-front.png"}
]
```
At least two known classes required; use multiple representative views in a real experiment. Use actual image files, not these names as placeholders.

```sh
pip install -r requirements.txt
PYTHONPATH=src python -m cartpulse.vision train /private/data/train.json /private/data/model.json
PYTHONPATH=src python -m cartpulse.vision predict /private/data/model.json /private/data/crop.png
PYTHONPATH=src python -m cartpulse.vision benchmark /private/data/model.json /private/data/test.json
```

Tune rejection thresholds on a validation split, not the final test split. Report coverage, accepted accuracy, rejection rate, unknown acceptance and class-specific failures on independently labeled data. Automated tests use generated colored images to validate code behavior, not real shelf accuracy.

## Commercial boundary

This is classification of pre-cropped images, not multi-object detection, counting or tracking. It is intentionally not connected to automatic checkout authorization. It is not a robust retail model; similar packaging and lighting can cause mistakes. Next steps: labeled real crops, detection/segmentation, hardware capture, synchronized camera calibration, model license review, uncertainty calibration and supervised cart-level evaluation. No real retailer dataset or hardware was available. No commercial accuracy or throughput is claimed.

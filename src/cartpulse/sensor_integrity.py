"""Conservative checks on declared sensor metadata, not device attestation."""
from collections import defaultdict
from math import dist

MAX_CAPTURE_MS=5000
MAX_SCALE_AGE_MS=500
CONFLICT_RADIUS_M=.025
CONFLICT_TIME_MS=100

def integrity_alerts(g):
    codes=set()
    w=g.sensor_window
    # A missing window is legacy pilot input; never claim it was verified.
    if w is not None:
        expected=set(w.expected_camera_ids)
        observed=set(w.observed_camera_ids)
        if len(expected)!=len(w.expected_camera_ids) or len(observed)!=len(w.observed_camera_ids):
            codes.add("DUPLICATE_CAMERA_ID")
        if expected-observed:
            codes.add("CAMERA_MISSING")
        if observed-expected:
            codes.add("UNEXPECTED_CAMERA")
        if not 0<=w.ended_ms-w.started_ms<=MAX_CAPTURE_MS:
            codes.add("INVALID_CAPTURE_WINDOW")
        if not w.started_ms<=w.scale_timestamp_ms<=w.ended_ms or w.ended_ms-w.scale_timestamp_ms>MAX_SCALE_AGE_MS:
            codes.add("STALE_SCALE")
        for d in g.detections:
            if d.camera_id not in expected or d.camera_id not in observed:
                codes.add("UNEXPECTED_CAMERA")
            if not w.started_ms<=d.timestamp_ms<=w.ended_ms:
                codes.add("DETECTION_OUTSIDE_WINDOW")
    frames=defaultdict(dict)
    relevant=[]
    for d in g.detections:
        # Metadata checks apply to every frame, but privacy/mesh flags exclude SKU comparisons.
        previous=frames[d.camera_id].get(d.frame_idx)
        if previous is not None and previous!=d.timestamp_ms:
            codes.add("FRAME_TIMESTAMP_CONFLICT")
        frames[d.camera_id][d.frame_idx]=d.timestamp_ms
        if not d.outside_cart_human_region and not d.is_cart_mesh_artifact:
            relevant.append(d)
    for camera in frames.values():
        ordered=[ts for _,ts in sorted(camera.items())]
        if any(b<a for a,b in zip(ordered,ordered[1:])):
            codes.add("FRAME_CLOCK_REGRESSION")
    for i,a in enumerate(relevant):
        for b in relevant[i+1:]:
            if (a.camera_id!=b.camera_id and a.sku_id!=b.sku_id
                and abs(a.timestamp_ms-b.timestamp_ms)<=CONFLICT_TIME_MS
                and dist(a.position_3d,b.position_3d)<=CONFLICT_RADIUS_M):
                codes.add("CROSS_CAMERA_SKU_CONFLICT")
    return sorted(codes)

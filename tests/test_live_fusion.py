import json
import cv2
import numpy as np
from PIL import Image
import pytest
import serial
from cartpulse.capture import CaptureConfig
from cartpulse.association import Rig
from cartpulse.geometry import Intrinsics,Pose
from cartpulse.detector import BACKGROUND,train
from cartpulse.live_fusion import ScaleReading,reconcile,capture_and_reconcile
from cartpulse.catalog import CatalogService
from cartpulse.models import CartType
from cartpulse.scale import Calibration

MILK="SKU-MILK-01"
BREAD="SKU-BREAD-01"
CART=CartType.STANDARD_METAL_WIRE

def reading(ms,kg=22.535,stable=True,spread=0):
    return ScaleReading(weight_sample=dict(gross_weight_kg=kg,cart_type=CART,tare_weight_kg=21.5,stable=stable),
        sample_count=5,spread_g=spread,received_monotonic_ms=ms,pilot_only=True,hardware_attested=False)

def candidates(sku=MILK):
    return dict(candidate_groups=[dict(sku_id=sku)],unresolved_groups=[],detector_ambiguous_groups=0)

def test_reconciliation_safety():
    def run(a,b,groups=None):
        return reconcile(groups if groups is not None else candidates(),CatalogService(),a,b,started_ms=1000,ended_ms=1100,expected_tare_g=21500)
    result=run(reading(900),reading(1200))
    assert result["sensor_consistency_passed"]
    assert result["candidate_total_cents"]==149
    assert result["status"]=="OPERATOR_ASSIST"
    assert result["requires_review"] and not result["payment_authorized"] and not result["gate_open"]
    for a,b,g,code in [
        (reading(3000),reading(3100),None,"STALE_OR_UNBRACKETED_CAPTURE"),
        (reading(900),reading(1200,stable=False),None,"UNSTABLE_SCALE"),
        (reading(900),reading(1200,kg=22.7),None,"WEIGHT_CHANGED_DURING_CAPTURE"),
        (reading(900,kg=23),reading(1200,kg=23),None,"WEIGHT_MISMATCH"),
        (reading(900),reading(1200),candidates("UNKNOWN"),"UNKNOWN_CATALOG_SKU"),
        (reading(900),reading(1200),{**candidates(),"unresolved_groups":[{"reason":"SINGLE_VIEW"}]},"UNRESOLVED_VISION")]:
        result=run(a,b,g)
        assert code in result["alerts"]
        assert not result["sensor_consistency_passed"] and result["candidate_total_cents"] is None
        assert not result["gate_open"]

def patch(label,v):
    if label==BACKGROUND: return np.full((32,32,3),100+v,dtype=np.uint8)
    rgb=np.zeros((32,32,3),dtype=np.uint8)
    if label==MILK:
        rgb[:]=[220,20+v,20]
        rgb[:,12:20]=245
    else:
        rgb[:]=[20,20+v,220]
        rgb[12:20,:]=245
    return rgb

def test_full_offline_capture_and_serial_fusion(tmp_path):
    rows=[]
    for label in [BACKGROUND,MILK,BREAD]:
        for v in [0,2,4,6]:
            path=tmp_path/f"{label}-{v}.png"
            Image.fromarray(patch(label,v)).save(path)
            rows.append(dict(image=path.name,sku_id=label))
    training=tmp_path/"train.json"
    training.write_text(json.dumps(rows))
    model=train(training)
    k=Intrinsics(width=640,height=480,fx=640,fy=640,cx=320,cy=240)
    rig=Rig(cameras=[Pose(camera_id=cid,intrinsics=k,rotation_vector=(0,0,0),translation_m=(t,0,1.4),
        training_rmse_px=0,validation_rmse_px=0,validation_max_px=0) for cid,t in [("left",.2),("right",-.2)]])
    config=CaptureConfig(width=640,height=480,cameras=[
        dict(camera_id="left",device=0,roi=[384,224,32,32]),
        dict(camera_id="right",device=1,roi=[224,224,32,32])])
    files={}
    for c in config.cameras:
        path=tmp_path/(c.camera_id+".avi")
        writer=cv2.VideoWriter(str(path),cv2.VideoWriter_fourcc(*"MJPG"),10,(640,480))
        assert writer.isOpened()
        try:
            frame=np.full((480,640,3),108,dtype=np.uint8)
            x,y,w,h=c.roi
            frame[y:y+h,x:x+w]=cv2.cvtColor(patch(MILK,8),cv2.COLOR_RGB2BGR)
            writer.write(frame)
        finally: writer.release()
        files[c.camera_id]=path
    out=tmp_path/"captures"
    out.mkdir(mode=0o700)
    # Real pyserial loopback transport with synthetic weight telemetry.
    with serial.serial_for_url("loop://",timeout=.1) as port:
        port.write(b"ST,22535,g\n"*10)
        result=capture_and_reconcile(config,rig,model,CatalogService(),port,Calibration(0,10000,10000),
            CART,21500,out,controlled_area=True,offline_files=files,sizes=[32])
    assert result["capture_source"]=="offline_fixture"
    assert result["candidate_counts"]=={MILK:1}
    assert result["sensor_consistency_passed"],result["alerts"]
    assert result["candidate_total_cents"]==149
    assert result["net_weight_before_after_g"]==[1035,1035]
    assert len(result["capture_manifest_sha256"])==64
    assert result["status"]=="OPERATOR_ASSIST" and not result["hardware_attested"]
    assert not result["complete_cart_count_verified"] and not result["payment_authorized"] and not result["gate_open"]

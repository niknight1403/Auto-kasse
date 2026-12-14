import cv2
import numpy as np
import pytest
import serial
from cartpulse.capture import CaptureConfig
from cartpulse.association import Rig
from cartpulse.geometry import Intrinsics,Pose
from cartpulse.detector import DIM,BACKGROUND
from cartpulse.catalog import CatalogService
from cartpulse.hardware_diagnostics import Limits,check_configuration,probe_cameras,probe_scale,report
from cartpulse.models import CartType
from cartpulse.scale import Calibration

def configuration():
    return CaptureConfig(width=320,height=240,max_grab_skew_ms=1000,cameras=[
        dict(camera_id="left",device=0,roi=[40,30,160,100]),
        dict(camera_id="right",device=1,roi=[80,60,120,80])])

def video(path,bright=True,width=320,height=240):
    writer=cv2.VideoWriter(str(path),cv2.VideoWriter_fourcc(*"MJPG"),10,(width,height))
    assert writer.isOpened()
    try:
        if bright:
            y,x=np.indices((height,width))
            gray=np.where(((x//8+y//8)%2)==0,60,190).astype(np.uint8)
        else:
            gray=np.zeros((height,width),dtype=np.uint8)
        writer.write(cv2.cvtColor(gray,cv2.COLOR_GRAY2BGR))
    finally: writer.release()

def test_camera_quality_and_resolution(tmp_path):
    a=tmp_path/"a.avi";b=tmp_path/"b.avi"
    video(a);video(b)
    paths={"left":a,"right":b}
    config=configuration()
    limits=Limits()
    with pytest.raises(ValueError,match="Authorized"):
        probe_cameras(config,limits,controlled_area=False,offline_files=paths)
    result=probe_cameras(config,limits,controlled_area=True,offline_files=paths)
    assert result["ok"] and not result["images_saved"]
    assert result["source"]=="offline_fixture" and not result["exposure_synchronized"]
    video(b,bright=False)
    result=probe_cameras(config,limits,controlled_area=True,offline_files=paths)
    assert not result["ok"]
    assert {"ROI_DARK","ROI_LOW_CONTRAST","ROI_LOW_DETAIL"}<=set(result["cameras"][1]["alerts"])
    video(b,width=640,height=480)
    result=probe_cameras(config,limits,controlled_area=True,offline_files=paths)
    assert "RESOLUTION_MISMATCH" in result["cameras"][1]["alerts"]
    assert {p.name for p in tmp_path.iterdir()}=={"a.avi","b.avi"}

def collect(frames):
    with serial.serial_for_url("loop://",timeout=.05) as port:
        port.write(b"".join(frames))
        return probe_scale(port,Calibration(0,10000,10000),CartType.STANDARD_METAL_WIRE,21500,22500,Limits())

def test_scale_reference_and_repeatability():
    good=collect([b"ST,22500,g\n"]*15)
    assert good["ok"] and good["maximum_reference_error_g"]==0 and good["repeatability_g"]==0
    assert not good["reference_independently_verified"]
    bad=collect([b"ST,22500,g\n"]*5+[b"ST,22550,g\n"]*10)
    assert {"REFERENCE_WEIGHT_MISMATCH","SCALE_REPEATABILITY_FAILED"}<=set(bad["alerts"])
    unstable=collect([b"US,22500,g\n"]*15)
    assert "SCALE_UNSTABLE" in unstable["alerts"]
    assert "SCALE_READ_FAILED" in collect([])["alerts"]

def test_configuration_and_report():
    c=configuration()
    k=Intrinsics(width=320,height=240,fx=320,fy=320,cx=160,cy=120)
    rig=Rig(cameras=[Pose(camera_id=cid,intrinsics=k,rotation_vector=(0,0,0),translation_m=(t,0,1.4),
        training_rmse_px=0,validation_rmse_px=0,validation_max_px=0) for cid,t in [("left",.2),("right",-.2)]])
    # Numeric model schema fixture; actual model training is tested in test_detector.
    model={"schema":1,"feature_dim":DIM,"labels":[BACKGROUND,"SKU-MILK-01","SKU-BREAD-01"],
        "coefficients":np.zeros((DIM+1,3)).tolist(),"training_digests":[f"{i:064x}" for i in range(9)]}
    result=check_configuration(c,rig,model,CatalogService())
    assert result["ok"]
    healthy=report(result,{"ok":True},{"ok":True},Limits())
    assert healthy["status"]=="PREFLIGHT_CHECKS_PASSED"
    assert not healthy["physical_acceptance"] and not healthy["production_approved"] and not healthy["payment_authorized"]
    model["labels"][1]="UNKNOWN"
    result=check_configuration(c,rig,model,CatalogService())
    assert result["alerts"]==["MODEL_SKU_NOT_IN_CATALOG"]
    assert report(result,{"ok":True},{"ok":True},Limits())["status"]=="PREFLIGHT_BLOCKED"

import hashlib
import json
import cv2
import numpy as np
import pytest
from cartpulse.capture import CaptureConfig,acquire

def configuration():
    return dict(width=320,height=240,max_grab_skew_ms=1000,cameras=[
        dict(camera_id="left",device=0,roi=[40,30,160,100]),
        dict(camera_id="right",device=1,roi=[80,60,120,80])])

def video(path,color,width=320,height=240):
    writer=cv2.VideoWriter(str(path),cv2.VideoWriter_fourcc(*"MJPG"),10,(width,height))
    assert writer.isOpened()
    try:
        for i in range(3):
            frame=np.full((height,width,3),color,dtype=np.uint8)
            writer.write(frame)
    finally:
        writer.release()

def test_actual_decoded_capture(tmp_path):
    a=tmp_path/"a.avi"
    b=tmp_path/"b.avi"
    video(a,(20,80,150))
    video(b,(160,30,20))
    out=tmp_path/"private"
    out.mkdir(mode=0o700)
    config=CaptureConfig.model_validate(configuration())
    paths={"left":a,"right":b}
    with pytest.raises(ValueError,match="confirmation"):
        acquire(config,out,controlled_area=False,offline_files=paths)
    result=acquire(config,out,controlled_area=True,offline_files=paths)
    report=json.loads((result/"manifest.json").read_text())
    assert report["source"]=="offline_fixture"
    assert not report["hardware_attested"] and not report["exposure_synchronized"]
    assert not report["payment_authorized"] and not report["gate_open"]
    assert len(report["frames"])==2
    assert {p.name for p in result.iterdir()}=={"manifest.json","left.png","right.png"}
    for row in report["frames"]:
        path=result/row["file"]
        image=cv2.imread(str(path))
        assert image.shape[:2]==(row["roi"][3],row["roi"][2])
        assert hashlib.sha256(path.read_bytes()).hexdigest()==row["sha256"]
    assert result.stat().st_mode & 0o077==0
    assert not list(out.glob(".capture-*"))

def test_wrong_resolution_fails_without_saved_frames(tmp_path):
    a=tmp_path/"a.avi"
    b=tmp_path/"b.avi"
    video(a,(20,80,150))
    video(b,(160,30,20),640,480)
    out=tmp_path/"private"
    out.mkdir(mode=0o700)
    with pytest.raises(RuntimeError,match="resolution"):
        acquire(CaptureConfig.model_validate(configuration()),out,controlled_area=True,offline_files={"left":a,"right":b})
    assert not list(out.iterdir())

def test_reject_duplicate_and_full_frame():
    data=configuration()
    data["cameras"][1]["device"]=0
    with pytest.raises(ValueError,match="unique"):
        CaptureConfig.model_validate(data)
    data=configuration()
    data["cameras"][0]["roi"]=[0,0,320,240]
    with pytest.raises(ValueError,match="Full-frame"):
        CaptureConfig.model_validate(data)
    data=configuration()
    data["cameras"][0]["roi"]=[300,0,80,80]
    with pytest.raises(ValueError,match="outside"):
        CaptureConfig.model_validate(data)

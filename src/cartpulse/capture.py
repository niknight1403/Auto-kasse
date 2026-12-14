"""Opt-in local camera acquisition for controlled, empty-of-people pilot areas.

No full-frame retention, network streams, recognition or gate authorization.
ROI cropping reduces stored image area but is not anonymization.
"""
import argparse
from contextlib import ExitStack
import hashlib
import json
import os
from pathlib import Path
import tempfile
import time
from typing import Annotated
from pydantic import Field, model_validator
from .models import Strict

CameraID=Annotated[str,Field(min_length=1,max_length=64,pattern=r"^[A-Za-z0-9_-]+$")]
Coord=Annotated[int,Field(strict=True,ge=0,le=8192)]

class Camera(Strict):
    camera_id: CameraID
    device: int=Field(strict=True,ge=0,le=63)
    # Pixel coordinates at the configured actual frame resolution.
    roi: tuple[Coord,Coord,Coord,Coord]

    @model_validator(mode="after")
    def valid_roi(self):
        x,y,w,h=self.roi
        if w<16 or h<16: raise ValueError("ROI too small")
        return self

class CaptureConfig(Strict):
    cameras: list[Camera]=Field(min_length=2,max_length=8)
    width: int=Field(strict=True,ge=320,le=3840)
    height: int=Field(strict=True,ge=240,le=2160)
    max_grab_skew_ms: int=Field(default=100,strict=True,ge=1,le=1000)

    @model_validator(mode="after")
    def unique(self):
        if len({c.camera_id for c in self.cameras})!=len(self.cameras) or len({c.device for c in self.cameras})!=len(self.cameras):
            raise ValueError("Camera IDs and device indices must be unique")
        for c in self.cameras:
            x,y,w,h=c.roi
            if x+w>self.width or y+h>self.height:
                raise ValueError("ROI outside configured frame")
            if (x,y,w,h)==(0,0,self.width,self.height):
                raise ValueError("Full-frame retention is not permitted")
        return self

def acquire(config:CaptureConfig,directory:Path,*,controlled_area:bool,offline_files=None):
    if not controlled_area:
        raise ValueError("Explicit confirmation of controlled capture area required")
    import cv2
    directory=Path(directory).resolve(strict=True)
    if not directory.is_dir() or directory.stat().st_mode & 0o077:
        raise ValueError("Use an existing private output directory (chmod 700)")
    if offline_files is not None and set(offline_files)!={c.camera_id for c in config.cameras}:
        raise ValueError("Offline sources must match every camera")
    with ExitStack() as stack:
        opened=[]
        for c in config.cameras:
            if offline_files is None:
                source=c.device
            else:
                source=Path(offline_files[c.camera_id]).resolve(strict=True)
                if not source.is_file(): raise ValueError("Offline source must be a local file")
                source=str(source)
            device=cv2.VideoCapture(source)
            stack.callback(device.release)
            if not device.isOpened(): raise RuntimeError("Camera unavailable: "+c.camera_id)
            if offline_files is None:
                device.set(cv2.CAP_PROP_FRAME_WIDTH,config.width)
                device.set(cv2.CAP_PROP_FRAME_HEIGHT,config.height)
            opened.append((c,device))
        start=time.monotonic_ns()
        stamps={}
        for c,device in opened:
            if not device.grab(): raise RuntimeError("Frame unavailable: "+c.camera_id)
            stamps[c.camera_id]=time.monotonic_ns()
        skew=(max(stamps.values())-min(stamps.values()))/1_000_000
        if skew>config.max_grab_skew_ms:
            raise RuntimeError("Host frame-grab skew exceeds configured maximum")
        # All frames must pass validation before anything is written.
        encoded=[]
        for c,device in opened:
            ok,frame=device.retrieve()
            if not ok or frame is None or frame.shape[:2]!=(config.height,config.width):
                raise RuntimeError("Unexpected frame resolution: "+c.camera_id)
            x,y,w,h=c.roi
            ok,data=cv2.imencode(".png",frame[y:y+h,x:x+w])
            if not ok: raise RuntimeError("Crop encoding failed")
            encoded.append((c,bytes(data)))
        # Temporary session remains private; publish only a complete session.
        tmp=Path(tempfile.mkdtemp(prefix=".capture-",dir=directory))
        try:
            records=[]
            for c,data in encoded:
                filename=c.camera_id+".png"
                with (tmp/filename).open("xb") as f: f.write(data)
                records.append({"camera_id":c.camera_id,"file":filename,"roi":list(c.roi),"sha256":hashlib.sha256(data).hexdigest(),"host_grab_monotonic_ns":stamps[c.camera_id]})
            report={"schema":1,"source":"local_camera_unverified" if offline_files is None else "offline_fixture",
                "capture_started_monotonic_ns":start,"capture_finished_monotonic_ns":time.monotonic_ns(),
                "host_grab_skew_ms":round(skew,3),"frames":records,"hardware_attested":False,
                "exposure_synchronized":False,"privacy_anonymized":False,"requires_review":True,
                "payment_authorized":False,"gate_open":False}
            (tmp/"manifest.json").write_text(json.dumps(report,indent=2),encoding="utf-8")
            target=directory/("session-"+tmp.name.removeprefix(".capture-"))
            if target.exists(): raise FileExistsError("Session already exists")
            tmp.rename(target)
            return target
        finally:
            if tmp.exists():
                for p in tmp.iterdir(): p.unlink()
                tmp.rmdir()

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("config",type=Path)
    parser.add_argument("output",type=Path)
    parser.add_argument("--controlled-area",action="store_true",help="Confirm authorized capture area without people; crop is not anonymization")
    args=parser.parse_args()
    try:
        config=CaptureConfig.model_validate_json(args.config.read_text(encoding="utf-8"))
        print(acquire(config,args.output,controlled_area=args.controlled_area))
    except (ValueError,RuntimeError,OSError,ImportError) as exc:
        parser.exit(2,"Capture rejected: "+str(exc)+"\n")

if __name__=="__main__":
    main()

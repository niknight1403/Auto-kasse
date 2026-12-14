"""Local diagnostic report. No image retention, device commands or checkout approval."""
import argparse
import hashlib
import json
from pathlib import Path
import time
from contextlib import ExitStack
from pydantic import Field
import cv2
import numpy as np
from .models import Strict,CartType
from .capture import CaptureConfig
from .association import Rig,read_json
from .detector import validate
from .catalog_import import load_snapshot,fingerprint
from .scale import Calibration,read_sample,ScaleError

class Limits(Strict):
    min_mean: float=Field(default=25,ge=0,le=100)
    max_mean: float=Field(default=230,ge=155,le=255)
    min_contrast: float=Field(default=8,ge=0,le=100)
    min_laplacian_variance: float=Field(default=20,ge=0,le=10000)
    max_reference_error_g: float=Field(default=20,gt=0,le=100)
    max_repeatability_g: float=Field(default=20,gt=0,le=100)

def check_configuration(config,rig,model,catalog):
    alerts=[]
    if {c.camera_id for c in config.cameras}!={p.camera_id for p in rig.cameras} or any((p.intrinsics.width,p.intrinsics.height)!=(config.width,config.height) for p in rig.cameras):
        alerts.append("RIG_CONFIG_MISMATCH")
    labels,_=validate(model)
    unknown=sorted(set(labels)-{"__background__"}-set(catalog.by_sku))
    if unknown: alerts.append("MODEL_SKU_NOT_IN_CATALOG")
    return {"ok":not alerts,"alerts":alerts,"unknown_model_skus":unknown,
        "catalog_sha256":fingerprint(catalog.list_all()),
        "model_sha256":hashlib.sha256(json.dumps(model,sort_keys=True,separators=(",",":"),allow_nan=False).encode()).hexdigest(),
        "rig_sha256":hashlib.sha256(json.dumps(rig.model_dump(mode="json"),sort_keys=True,separators=(",",":"),allow_nan=False).encode()).hexdigest()}

def probe_cameras(config:CaptureConfig,limits:Limits,*,controlled_area:bool,offline_files=None):
    if not controlled_area: raise ValueError("Authorized controlled area required")
    if offline_files is not None and set(offline_files)!={c.camera_id for c in config.cameras}:
        raise ValueError("Offline sources must match every camera")
    reports=[];stamps={}
    with ExitStack() as stack:
        devices=[]
        for c in config.cameras:
            row={"camera_id":c.camera_id,"alerts":[]}
            reports.append(row)
            if offline_files is None:
                source=c.device
            else:
                p=Path(offline_files[c.camera_id]).resolve(strict=True)
                if not p.is_file(): raise ValueError("Offline camera source must be local file")
                source=str(p)
            try:
                cap=cv2.VideoCapture(source)
                stack.callback(cap.release)
                if not cap.isOpened():
                    row["alerts"].append("CAMERA_UNAVAILABLE")
                    continue
                if offline_files is None:
                    cap.set(cv2.CAP_PROP_FRAME_WIDTH,config.width)
                    cap.set(cv2.CAP_PROP_FRAME_HEIGHT,config.height)
                devices.append((c,cap,row))
            except cv2.error:
                row["alerts"].append("CAMERA_DRIVER_ERROR")
        grabbed=[]
        for c,cap,row in devices:
            try:
                if not cap.grab():
                    row["alerts"].append("FRAME_UNAVAILABLE")
                    continue
                stamps[c.camera_id]=time.monotonic_ns()
                grabbed.append((c,cap,row))
            except cv2.error:
                row["alerts"].append("CAMERA_DRIVER_ERROR")
        for c,cap,row in grabbed:
            try:
                ok,frame=cap.retrieve()
                if not ok or frame is None:
                    row["alerts"].append("FRAME_UNAVAILABLE")
                    continue
                row["resolution"]=[int(frame.shape[1]),int(frame.shape[0])]
                if frame.shape[:2]!=(config.height,config.width):
                    row["alerts"].append("RESOLUTION_MISMATCH")
                    continue
                x,y,w,h=c.roi
                gray=cv2.cvtColor(frame[y:y+h,x:x+w],cv2.COLOR_BGR2GRAY)
                mean=float(gray.mean());contrast=float(gray.std())
                sharp=float(cv2.Laplacian(gray,cv2.CV_64F).var())
                row["roi_metrics"]={"mean":round(mean,3),"contrast":round(contrast,3),"laplacian_variance":round(sharp,3)}
                if mean<limits.min_mean: row["alerts"].append("ROI_DARK")
                if mean>limits.max_mean: row["alerts"].append("ROI_BRIGHT")
                if contrast<limits.min_contrast: row["alerts"].append("ROI_LOW_CONTRAST")
                if sharp<limits.min_laplacian_variance: row["alerts"].append("ROI_LOW_DETAIL")
            except cv2.error:
                row["alerts"].append("CAMERA_DRIVER_ERROR")
    skew=(max(stamps.values())-min(stamps.values()))/1e6 if len(stamps)==len(config.cameras) else None
    alerts=[]
    if skew is None: alerts.append("CAMERA_SET_INCOMPLETE")
    elif skew>config.max_grab_skew_ms: alerts.append("HOST_GRAB_SKEW")
    for row in reports: row["ok"]=not row["alerts"]
    return {"ok":not alerts and all(r["ok"] for r in reports),"alerts":alerts,"cameras":reports,
            "host_grab_skew_ms":skew,"source":"offline_fixture" if offline_files is not None else "local_camera_unverified",
            "images_saved":False,"exposure_synchronized":False}

def probe_scale(reader,calibration,cart_type,tare_g,reference_g,limits:Limits,*,reset=None):
    if not 0<tare_g<=reference_g<=calibration.max_g: raise ValueError("Invalid declared reference gross load")
    readings=[];alerts=[]
    for _ in range(3):
        try:
            if reset is not None: reset()
            row=read_sample(reader,calibration,cart_type,tare_g)
        except (ScaleError,OSError) as exc:
            alerts.append("SCALE_READ_FAILED")
            return {"ok":False,"alerts":alerts,"readings":readings,"error":str(exc)}
        readings.append(row)
    weights=[round(r["weight_sample"]["gross_weight_kg"]*1000,3) for r in readings]
    error=max(abs(g-reference_g) for g in weights)
    repeat=max(weights)-min(weights)
    if any(not r["weight_sample"]["stable"] for r in readings): alerts.append("SCALE_UNSTABLE")
    if error>limits.max_reference_error_g: alerts.append("REFERENCE_WEIGHT_MISMATCH")
    if repeat>limits.max_repeatability_g: alerts.append("SCALE_REPEATABILITY_FAILED")
    return {"ok":not alerts,"alerts":alerts,"declared_reference_g":reference_g,"readings":readings,
            "maximum_reference_error_g":round(error,3),"repeatability_g":round(repeat,3),"reference_independently_verified":False}

def report(config_result,camera_result,scale_result,limits):
    passed=all(r["ok"] for r in (config_result,camera_result,scale_result))
    return {"schema":1,"status":"PREFLIGHT_CHECKS_PASSED" if passed else "PREFLIGHT_BLOCKED",
        "configuration":config_result,"camera":camera_result,"scale":scale_result,
        "limits":limits.model_dump(mode="json"),"requires_review":True,"hardware_attested":False,
        "physical_acceptance":False,"production_approved":False,"payment_authorized":False,"gate_open":False}

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ("config","rig","model","catalog"): parser.add_argument(name,type=Path)
    parser.add_argument("--port",required=True)
    parser.add_argument("--baud",type=int,default=9600,choices=[1200,2400,4800,9600,19200,38400,57600,115200])
    for name in ("zero-g","span-raw-g","span-reference-g","tare-g","reference-g"): parser.add_argument("--"+name,type=int,required=True)
    parser.add_argument("--cart-type",required=True,choices=[c.value for c in CartType])
    parser.add_argument("--limits",type=Path)
    parser.add_argument("--controlled-area",action="store_true")
    args=parser.parse_args()
    if not args.controlled_area or "://" in args.port: parser.error("Authorized controlled area and local serial device required")
    import serial
    try:
        config=CaptureConfig.model_validate(read_json(args.config,100000))
        rig=Rig.model_validate(read_json(args.rig,100000))
        model=read_json(args.model,20000000)
        catalog=load_snapshot(args.catalog)
        limits=Limits.model_validate(read_json(args.limits,10000)) if args.limits else Limits()
        cal=Calibration(args.zero_g,args.span_raw_g,args.span_reference_g)
        conf=check_configuration(config,rig,model,catalog)
        cameras=probe_cameras(config,limits,controlled_area=True)
        try:
            with serial.Serial(args.port,baudrate=args.baud,timeout=.25,write_timeout=.25) as port:
                scale=probe_scale(port,cal,CartType(args.cart_type),args.tare_g,args.reference_g,limits,reset=port.reset_input_buffer)
        except (OSError,serial.SerialException):
            scale={"ok":False,"alerts":["SCALE_UNAVAILABLE"]}
        result=report(conf,cameras,scale,limits)
        print(json.dumps(result,indent=2,allow_nan=False))
        if result["status"]!="PREFLIGHT_CHECKS_PASSED": parser.exit(2)
    except (ValueError,OSError,KeyError,cv2.error) as exc:
        parser.exit(2,"Preflight rejected: "+str(exc)+"\n")

if __name__=="__main__":
    main()

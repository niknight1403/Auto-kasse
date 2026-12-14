"""Offline candidate association. Never a verified cart count or checkout approval."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
from typing import Annotated
import cv2
import numpy as np
from pydantic import Field,model_validator
from .capture import CameraID,Coord
from .detector import BACKGROUND,detect,load_image
from .geometry import Pose,GeometryInput,Observation,triangulate
from .models import Strict

MAX_OBSERVATIONS=80
MAX_SKEW_NS=100_000_000

class Candidate(Strict):
    sku_id: str=Field(min_length=1,max_length=80)
    box_xywh: tuple[Coord,Coord,Coord,Coord]
    score: float
    margin: float=Field(gt=0)

class View(Strict):
    camera_id: CameraID
    roi: tuple[Coord,Coord,Coord,Coord]
    host_grab_monotonic_ns: int=Field(ge=0)
    detections: list[Candidate]=Field(max_length=MAX_OBSERVATIONS)
    ambiguous_groups: int=Field(ge=0)

class Rig(Strict):
    cameras: list[Pose]=Field(min_length=2,max_length=8)

    @model_validator(mode="after")
    def unique(self):
        if len({c.camera_id for c in self.cameras})!=len(self.cameras):
            raise ValueError("Duplicate pose")
        return self

def associate(rig:Rig,views:list[View]):
    poses={p.camera_id:p for p in rig.cameras}
    ids=[v.camera_id for v in views]
    if len(set(ids))!=len(ids) or set(ids)!=set(poses):
        raise ValueError("Capture views must match every calibrated camera")
    stamps=[v.host_grab_monotonic_ns for v in views]
    if max(stamps)-min(stamps)>MAX_SKEW_NS:
        raise ValueError("Host frame-grab skew exceeds association limit")
    records=[]
    for view in sorted(views,key=lambda v:v.camera_id):
        x,y,w,h=view.roi
        p=poses[view.camera_id]
        if w<16 or h<16 or x+w>p.intrinsics.width or y+h>p.intrinsics.height:
            raise ValueError("ROI incompatible with camera calibration")
        for i,d in enumerate(view.detections):
            a,b,c,e=d.box_xywh
            if c==0 or e==0 or a+c>w or b+e>h or d.sku_id==BACKGROUND:
                raise ValueError("Invalid detection box or label")
            records.append({"id":f"{view.camera_id}:{i}","camera_id":view.camera_id,
                "sku_id":d.sku_id,"pixel":(x+a+c/2,y+b+e/2),"box_xywh":list(d.box_xywh)})
    if len(records)>MAX_OBSERVATIONS:
        raise ValueError("Observation budget exceeded; manual review required")

    def fit(indices):
        obs=[Observation(camera_id=records[i]["camera_id"],pixel=records[i]["pixel"]) for i in indices]
        try:
            return triangulate(GeometryInput(cameras=rig.cameras,observations=obs))
        except (ValueError,cv2.error,np.linalg.LinAlgError):
            return None

    # Include incompatible SKU edges: a geometric conflict must not be hidden
    # by pre-filtering on a possibly incorrect classifier label.
    neighbors=[set() for _ in records]
    for i,a in enumerate(records):
        for j in range(i+1,len(records)):
            b=records[j]
            if a["camera_id"]!=b["camera_id"] and fit([i,j]) is not None:
                neighbors[i].add(j)
                neighbors[j].add(i)
    unseen=set(range(len(records)))
    groups=[];unresolved=[]
    while unseen:
        first=min(unseen)
        component={first};frontier=[first];unseen.remove(first)
        while frontier:
            for n in sorted(neighbors[frontier.pop()] & unseen):
                unseen.remove(n);component.add(n);frontier.append(n)
        indexes=sorted(component)
        rows=[records[i] for i in indexes]
        cameras={r["camera_id"] for r in rows}
        skus={r["sku_id"] for r in rows}
        reason=None
        if len(rows)<2: reason="SINGLE_VIEW"
        elif len(cameras)!=len(rows): reason="AMBIGUOUS_SAME_CAMERA"
        elif len(skus)!=1: reason="CROSS_CAMERA_SKU_CONFLICT"
        elif any(not (component-{i})<=neighbors[i] for i in indexes): reason="INCONSISTENT_PAIR_GEOMETRY"
        else:
            result=fit(indexes)
            if result is None: reason="INCONSISTENT_MULTIVIEW_GEOMETRY"
        if reason:
            unresolved.append({"reason":reason,"observations":rows})
        else:
            groups.append({"sku_id":rows[0]["sku_id"],"observations":rows,
                "position_3d_m":result["position_3d_m"],"reprojection_error_px":result["reprojection_error_px"]})
    ambiguity=sum(v.ambiguous_groups for v in views)
    return {"candidate_groups":groups,"unresolved_groups":unresolved,
        "candidate_counts":dict(Counter(g["sku_id"] for g in groups)),
        "input_observations":len(records),"detector_ambiguous_groups":ambiguity,
        "requires_review":True,"complete_cart_count_verified":False,
        "hardware_attested":False,"exposure_synchronized":False,
        "payment_authorized":False,"gate_open":False}

def read_json(path,limit):
    if path.stat().st_size>limit: raise ValueError("JSON file too large")
    return json.loads(path.read_text(encoding="utf-8"))

def run_session(session:Path,rig:Rig,model:dict,*,sizes=(32,48,64,96,128)):
    session=Path(session).resolve(strict=True)
    manifest=read_json(session/"manifest.json",100_000)
    if manifest.get("schema")!=1 or manifest.get("source") not in {"offline_fixture","local_camera_unverified"}:
        raise ValueError("Unsupported capture manifest")
    frames=manifest["frames"]
    if not isinstance(frames,list) or not 2<=len(frames)<=8:
        raise ValueError("Invalid frame list")
    poses={p.camera_id:p for p in rig.cameras}
    if len({r["camera_id"] for r in frames})!=len(frames) or {r["camera_id"] for r in frames}!=set(poses):
        raise ValueError("Capture/rig mismatch")
    views=[]
    for row in frames:
        cid=row["camera_id"]
        if row["file"]!=cid+".png": raise ValueError("Unexpected capture filename")
        image=session/row["file"]
        if image.is_symlink() or not image.is_file() or image.stat().st_size>12_000_000:
            raise ValueError("Invalid capture image")
        expected=row["sha256"]
        if hashlib.sha256(image.read_bytes()).hexdigest()!=expected:
            raise ValueError("Capture checksum mismatch")
        if tuple(load_image(image).shape[:2])!=(row["roi"][3],row["roi"][2]):
            raise ValueError("Capture crop resolution mismatch")
        result=detect(model,image,sizes=sizes)
        if hashlib.sha256(image.read_bytes()).hexdigest()!=expected:
            raise ValueError("Capture changed during inference")
        views.append(View(camera_id=cid,roi=row["roi"],host_grab_monotonic_ns=row["host_grab_monotonic_ns"],
            detections=result["detections"],ambiguous_groups=result["ambiguous_groups"]))
    result=associate(rig,views)
    result["capture_source"]=manifest["source"]
    result["model_sha256"]=hashlib.sha256(json.dumps(model,sort_keys=True,separators=(",",":"),allow_nan=False).encode()).hexdigest()
    result["capture_frame_sha256"]={r["camera_id"]:r["sha256"] for r in frames}
    return result

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("session",type=Path);parser.add_argument("rig",type=Path);parser.add_argument("model",type=Path)
    parser.add_argument("--sizes",type=int,nargs="+",default=[32,48,64,96,128])
    args=parser.parse_args()
    try:
        rig=Rig.model_validate(read_json(args.rig,100_000))
        print(json.dumps(run_session(args.session,rig,read_json(args.model,20_000_000),sizes=args.sizes),allow_nan=False,indent=2))
    except (ValueError,TypeError,KeyError,IndexError,OSError,cv2.error,np.linalg.LinAlgError) as exc:
        parser.exit(2,"Association rejected: "+str(exc)+"\n")

if __name__=="__main__":
    main()

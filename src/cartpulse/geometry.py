"""Offline camera geometry using measured intrinsics and labeled correspondences.

World coordinates in meters; image coordinates in full-frame pixels.
No automatic object matching, hardware certification or checkout authorization.
"""
import argparse
import json
from pathlib import Path
from typing import Annotated
import cv2
import numpy as np
from pydantic import Field,model_validator
from .models import Strict
from .capture import CameraID

Point2=tuple[float,float]
Point3=tuple[float,float,float]

class Intrinsics(Strict):
    width: int=Field(ge=320,le=3840)
    height: int=Field(ge=240,le=2160)
    fx: float=Field(gt=0,le=50000)
    fy: float=Field(gt=0,le=50000)
    cx: float=Field(ge=0)
    cy: float=Field(ge=0)
    distortion: tuple[float,float,float,float,float]=(0.,0.,0.,0.,0.)

    @model_validator(mode="after")
    def check_center(self):
        if self.cx>=self.width or self.cy>=self.height:
            raise ValueError("Principal point outside image")
        return self

    def matrix(self):
        return np.array([[self.fx,0,self.cx],[0,self.fy,self.cy],[0,0,1.]],dtype=np.float64)

class Landmark(Strict):
    world: Point3
    pixel: Point2

class PoseInput(Strict):
    camera_id: CameraID
    intrinsics: Intrinsics
    training: list[Landmark]=Field(min_length=8,max_length=200)
    validation: list[Landmark]=Field(min_length=4,max_length=100)

class Pose(Strict):
    camera_id: CameraID
    intrinsics: Intrinsics
    rotation_vector: Point3
    translation_m: Point3
    training_rmse_px: float=Field(ge=0,le=2)
    validation_rmse_px: float=Field(ge=0,le=3)
    validation_max_px: float=Field(ge=0,le=5)

class Observation(Strict):
    camera_id: CameraID
    pixel: Point2

class GeometryInput(Strict):
    cameras: list[Pose]=Field(min_length=2,max_length=8)
    observations: list[Observation]=Field(min_length=2,max_length=8)

def pixels(intrinsics,points):
    a=np.asarray(points,dtype=np.float64)
    if np.any(a<0) or np.any(a[:,0]>=intrinsics.width) or np.any(a[:,1]>=intrinsics.height):
        raise ValueError("Pixel outside calibrated image")
    return a

def solve_pose(data:PoseInput):
    obj=np.asarray([p.world for p in data.training],dtype=np.float64)
    val=np.asarray([p.world for p in data.validation],dtype=np.float64)
    if np.max(np.abs(np.concatenate([obj,val])))>10:
        raise ValueError("Landmarks outside local calibration volume")
    if len(set(map(tuple,obj)))!=len(obj) or len(set(map(tuple,val)))!=len(val) or set(map(tuple,obj))&set(map(tuple,val)):
        raise ValueError("Duplicate or overlapping calibration and validation landmarks")
    if np.linalg.matrix_rank(obj-obj.mean(axis=0))!=3 or np.linalg.matrix_rank(val-val.mean(axis=0))!=3:
        raise ValueError("Noncoplanar calibration and validation points required")
    train_px=pixels(data.intrinsics,[p.pixel for p in data.training])
    valid_px=pixels(data.intrinsics,[p.pixel for p in data.validation])
    if len(set(map(tuple,train_px)))!=len(train_px) or len(set(map(tuple,valid_px)))!=len(valid_px):
        raise ValueError("Duplicate image landmarks")
    k=data.intrinsics.matrix()
    d=np.asarray(data.intrinsics.distortion)
    ok,r,t=cv2.solvePnP(obj,train_px,k,d,flags=cv2.SOLVEPNP_ITERATIVE)
    if not ok or not np.isfinite(r).all() or not np.isfinite(t).all():
        raise ValueError("Pose fit failed")
    rotation=cv2.Rodrigues(r)[0]
    def errors(world,pixel):
        if np.any((world@rotation.T+t.reshape(3))[:,2]<=0):
            raise ValueError("Landmark behind camera")
        projected=cv2.projectPoints(world,r,t,k,d)[0].reshape(-1,2)
        return np.linalg.norm(projected-pixel,axis=1)
    train_error=errors(obj,train_px)
    valid_error=errors(val,valid_px)
    return Pose(camera_id=data.camera_id,intrinsics=data.intrinsics,rotation_vector=tuple(r.ravel()),translation_m=tuple(t.ravel()),
        training_rmse_px=float(np.sqrt(np.mean(train_error**2))),
        validation_rmse_px=float(np.sqrt(np.mean(valid_error**2))),
        validation_max_px=float(np.max(valid_error)))

def triangulate(data:GeometryInput):
    poses={p.camera_id:p for p in data.cameras}
    ids=[o.camera_id for o in data.observations]
    if len(poses)!=len(data.cameras) or len(set(ids))!=len(ids) or set(ids)-set(poses):
        raise ValueError("Invalid or duplicate camera observations")
    rays=[]
    matrix=np.zeros((3,3))
    rhs=np.zeros(3)
    for o in data.observations:
        p=poses[o.camera_id]
        pixel=pixels(p.intrinsics,[o.pixel])
        r=np.array(p.rotation_vector)
        t=np.array(p.translation_m)
        rotation=cv2.Rodrigues(r)[0]
        xy=cv2.undistortPoints(pixel.reshape(1,1,2),p.intrinsics.matrix(),np.array(p.intrinsics.distortion)).reshape(2)
        direction=rotation.T@np.array([*xy,1.])
        direction/=np.linalg.norm(direction)
        center=-rotation.T@t
        if not np.isfinite(direction).all() or not np.isfinite(center).all():
            raise ValueError("Invalid camera ray")
        projector=np.eye(3)-np.outer(direction,direction)
        matrix+=projector
        rhs+=projector@center
        rays.append((p,o,center,direction,rotation,t))
    baseline=max(np.linalg.norm(a[2]-b[2]) for i,a in enumerate(rays) for b in rays[i+1:])
    angle=max(np.degrees(np.arccos(np.clip(abs(np.dot(a[3],b[3])),0,1))) for i,a in enumerate(rays) for b in rays[i+1:])
    if baseline<.05 or angle<5 or np.linalg.cond(matrix)>10000:
        raise ValueError("Insufficient independent viewing geometry")
    point=np.linalg.solve(matrix,rhs)
    if not np.isfinite(point).all() or not (-.3<=point[0]<=.3 and -.5<=point[1]<=.5 and 0<=point[2]<=.6):
        raise ValueError("Triangulated point outside cart bounds")
    errors={}
    for p,o,center,direction,rotation,t in rays:
        if (rotation@point+t)[2]<=0:
            raise ValueError("Triangulated point behind camera")
        pixel=cv2.projectPoints(point.reshape(1,3),np.array(p.rotation_vector),t,p.intrinsics.matrix(),np.array(p.intrinsics.distortion))[0].reshape(2)
        error=float(np.linalg.norm(pixel-np.asarray(o.pixel)))
        if not np.isfinite(error) or error>4:
            raise ValueError("Reprojection error exceeds pilot limit")
        errors[p.camera_id]=error
    return {"position_3d_m":point.tolist(),"reprojection_error_px":errors,
            "max_ray_angle_deg":float(angle),"max_baseline_m":float(baseline),
            "requires_review":True,"correspondence_verified":False,"hardware_attested":False,
            "payment_authorized":False,"gate_open":False}

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command",choices=["pose","triangulate"])
    parser.add_argument("input",type=Path)
    args=parser.parse_args()
    try:
        raw=args.input.read_text(encoding="utf-8")
        result=solve_pose(PoseInput.model_validate_json(raw)).model_dump(mode="json") if args.command=="pose" else triangulate(GeometryInput.model_validate_json(raw))
        print(json.dumps(result,indent=2,allow_nan=False))
    except (ValueError,OSError,cv2.error,np.linalg.LinAlgError) as exc:
        parser.exit(2,"Geometry rejected: "+str(exc)+"\n")

if __name__=="__main__":
    main()

import itertools
import cv2
import numpy as np
import pytest
from cartpulse.geometry import Intrinsics,PoseInput,GeometryInput,solve_pose,triangulate

K=Intrinsics(width=640,height=480,fx=700,fy=700,cx=320,cy=240,distortion=(.01,-.005,0.,0.,0.))
TRAIN=list(itertools.product([-.15,.15],[-.2,.2],[.05,.45]))
VALID=[(-.1,-.1,.1),(.1,-.1,.2),(-.1,.1,.3),(.1,.1,.15)]

def project(point,t):
    return cv2.projectPoints(np.array([point],dtype=float),np.zeros(3),np.array(t,dtype=float),K.matrix(),np.array(K.distortion))[0].reshape(2).tolist()

def calibration(cid,t):
    return dict(camera_id=cid,intrinsics=K.model_dump(),
        training=[dict(world=p,pixel=project(p,t)) for p in TRAIN],
        validation=[dict(world=p,pixel=project(p,t)) for p in VALID])

def test_pose_and_triangulation():
    left=(.25,0,1.5)
    right=(-.25,0,1.5)
    poses=[solve_pose(PoseInput.model_validate(calibration("left",left))),solve_pose(PoseInput.model_validate(calibration("right",right)))]
    for p,t in zip(poses,[left,right]):
        assert p.validation_rmse_px<1e-5
        assert np.allclose(p.translation_m,t,atol=1e-6)
    point=(.08,.12,.25)
    obs=[dict(camera_id="left",pixel=project(point,left)),dict(camera_id="right",pixel=project(point,right))]
    d=triangulate(GeometryInput.model_validate(dict(cameras=poses,observations=obs)))
    assert np.allclose(d["position_3d_m"],point,atol=1e-6)
    assert max(d["reprojection_error_px"].values())<1e-5
    assert d["requires_review"] and not d["hardware_attested"] and not d["gate_open"]
    obs[1]["pixel"][1]+=25
    with pytest.raises(ValueError,match="Reprojection"):
        triangulate(GeometryInput.model_validate(dict(cameras=poses,observations=obs)))

def test_calibration_validation():
    data=calibration("left",(.25,0,1.5))
    data["validation"][0]["pixel"][0]+=30
    with pytest.raises(ValueError):
        solve_pose(PoseInput.model_validate(data))
    data=calibration("left",(.25,0,1.5))
    data["validation"][0]=data["training"][0]
    with pytest.raises(ValueError,match="overlapping"):
        solve_pose(PoseInput.model_validate(data))

def test_degenerate_geometry_and_cart_bounds():
    t=(.25,0,1.5)
    a=solve_pose(PoseInput.model_validate(calibration("left",t)))
    b=a.model_copy(update={"camera_id":"right"})
    obs=[dict(camera_id=id,pixel=project((0.,0.,.2),t)) for id in ["left","right"]]
    with pytest.raises(ValueError,match="Insufficient"):
        triangulate(GeometryInput.model_validate(dict(cameras=[a,b],observations=obs)))
    t2=(-.25,0,1.5)
    b=solve_pose(PoseInput.model_validate(calibration("right",t2)))
    point=(.35,0.,.3)
    obs=[dict(camera_id=id,pixel=project(point,tr)) for id,tr in [("left",t),("right",t2)]]
    with pytest.raises(ValueError,match="outside cart"):
        triangulate(GeometryInput.model_validate(dict(cameras=[a,b],observations=obs)))

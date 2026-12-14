import hashlib
import json
import cv2
import numpy as np
from PIL import Image
import pytest
from cartpulse.association import Rig,View,associate,run_session
from cartpulse.detector import BACKGROUND,train
from cartpulse.geometry import Intrinsics,Pose

K=Intrinsics(width=640,height=480,fx=640,fy=640,cx=320,cy=240)

def rig():
    return Rig(cameras=[Pose(camera_id=cid,intrinsics=K,rotation_vector=(0,0,0),
        translation_m=(t,0,1.4),training_rmse_px=0,validation_rmse_px=0,validation_max_px=0)
        for cid,t in [("left",.2),("right",-.2)]])

def candidate(p,pose,sku="SKU-A"):
    px=cv2.projectPoints(np.array([p],dtype=float),np.zeros(3),np.array(pose.translation_m),K.matrix(),np.zeros(5))[0].reshape(2)
    return dict(sku_id=sku,box_xywh=[round(px[0])-16,round(px[1])-16,32,32],score=.9,margin=.5)

def view(pose,ds,stamp=1000000):
    return View(camera_id=pose.camera_id,roi=(0,0,640,480),host_grab_monotonic_ns=stamp,detections=ds,ambiguous_groups=0)

def test_unique_and_single_views():
    r=rig()
    a,b=r.cameras
    p=(0.,-.2,.2)
    q=(.08,.24,.2)
    result=associate(r,[view(a,[candidate(p,a),candidate(q,a)]),view(b,[candidate(p,b),candidate(q,b)])])
    assert result["candidate_counts"]=={"SKU-A":2}
    assert not result["unresolved_groups"]
    assert all(len(g["observations"])==2 for g in result["candidate_groups"])
    assert np.allclose(result["candidate_groups"][0]["position_3d_m"],p,atol=.01)
    assert not result["complete_cart_count_verified"] and result["requires_review"]
    result=associate(r,[view(a,[candidate(p,a)]),view(b,[])])
    assert result["candidate_counts"]=={}
    assert result["unresolved_groups"][0]["reason"]=="SINGLE_VIEW"

def test_conflict_and_ambiguity():
    r=rig()
    a,b=r.cameras
    p=(0.,0.,.2)
    d=candidate(p,a)
    e=candidate(p,b)
    result=associate(r,[view(a,[d]),view(b,[{**e,"sku_id":"SKU-B"}])])
    assert result["unresolved_groups"][0]["reason"]=="CROSS_CAMERA_SKU_CONFLICT"
    assert not result["candidate_groups"]
    result=associate(r,[view(a,[d,d]),view(b,[e])])
    assert result["unresolved_groups"][0]["reason"]=="AMBIGUOUS_SAME_CAMERA"
    assert not result["candidate_groups"]
    with pytest.raises(ValueError,match="skew"):
        associate(r,[view(a,[d]),view(b,[e],stamp=200_000_000)])
    with pytest.raises(ValueError,match="match"):
        associate(r,[view(a,[d])])

def patch(label,v):
    if label==BACKGROUND: return np.full((32,32,3),100+v,dtype=np.uint8)
    image=np.zeros((32,32,3),dtype=np.uint8)
    if label=="SKU-A":
        image[:]=[220,20+v,20]
        image[:,12:20]=245
    else:
        image[:]=[20,20+v,220]
        image[12:20,:]=245
    return image

def test_capture_manifest_to_learned_candidates(tmp_path):
    rows=[]
    for label in [BACKGROUND,"SKU-A","SKU-B"]:
        for v in range(4):
            path=tmp_path/f"{label}-{v}.png"
            Image.fromarray(patch(label,v)).save(path)
            rows.append(dict(sku_id=label,image=path.name))
    training=tmp_path/"train.json"
    training.write_text(json.dumps(rows))
    model=train(training)
    session=tmp_path/"session"
    session.mkdir()
    frames=[]
    for cid,x in [("left",384),("right",224)]:
        image=session/(cid+".png")
        Image.fromarray(patch("SKU-A",8)).save(image)
        frames.append(dict(camera_id=cid,file=image.name,roi=[x,224,32,32],sha256=hashlib.sha256(image.read_bytes()).hexdigest(),host_grab_monotonic_ns=1000000))
    manifest=session/"manifest.json"
    manifest.write_text(json.dumps(dict(schema=1,source="offline_fixture",frames=frames)))
    result=run_session(session,rig(),model,sizes=[32])
    assert result["candidate_counts"]=={"SKU-A":1}
    assert np.allclose(result["candidate_groups"][0]["position_3d_m"],(0,0,.2),atol=1e-6)
    assert result["capture_source"]=="offline_fixture"
    assert not result["payment_authorized"] and not result["gate_open"]
    with (session/"left.png").open("ab") as f: f.write(b"changed")
    with pytest.raises(ValueError,match="checksum"):
        run_session(session,rig(),model,sizes=[32])

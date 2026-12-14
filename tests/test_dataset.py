import numpy as np
from PIL import Image
import pytest
from cartpulse.dataset import Dataset,evaluate,inspect,match,Annotation,UNKNOWN
from cartpulse.detector import BACKGROUND

def patch(label,v):
    if label==BACKGROUND:
        return np.full((32,32,3),100+v,dtype=np.uint8)
    rgb=np.zeros((32,32,3),dtype=np.uint8)
    if label=="SKU-A":
        rgb[:]=[220,20+v,20]
        rgb[:,12:20]=245
    else:
        rgb[:]=[20,20+v,220]
        rgb[12:20,:]=245
    return rgb

def fixture(root):
    train=[]
    for label in [BACKGROUND,"SKU-A","SKU-B"]:
        for v in [0,2,4,6]:
            name=f"{label}-{v}.png"
            Image.fromarray(patch(label,v)).save(root/name)
            train.append(dict(image=name,sku_id=label,session_id="train"))
    Image.fromarray(np.concatenate([patch("SKU-A",8),patch(BACKGROUND,8),patch("SKU-B",8)],axis=1)).save(root/"scene.png")
    Image.fromarray(patch(BACKGROUND,9)).save(root/"empty.png")
    return dict(schema_version=1,source="synthetic_fixture",training=train,holdout=[
        dict(image="scene.png",session_id="holdout-1",objects=[dict(sku_id="SKU-A",box_xywh=[0,0,32,32]),dict(sku_id="SKU-B",box_xywh=[64,0,32,32])]),
        dict(image="empty.png",session_id="holdout-2",objects=[])])

def test_train_evaluate_real_inference(tmp_path):
    data=Dataset.model_validate(fixture(tmp_path))
    model,r=evaluate(tmp_path,data,sizes=[32],stride_fraction=1)
    assert r["micro"]==dict(tp=2,fp=0,fn=0,precision=1.,recall=1.)
    assert r["exact_scene_detection_rate"]==1
    assert r["mean_absolute_sku_count_error"]==0
    assert r["unknown_overlap_rate"] is None
    assert r["empty_scenes_with_detection"]==0
    assert len(r["model_sha256"])==64 and len(r["dataset_sha256"])==64
    assert r["source"]=="synthetic_fixture" and not r["production_approved"]
    assert not r["payment_authorized"] and not r["gate_open"]
    assert len(model["training_digests"])==12

def test_leakage_and_bounds(tmp_path):
    data=fixture(tmp_path)
    data["holdout"][0]["session_id"]="train"
    with pytest.raises(ValueError,match="session overlap"):
        Dataset.model_validate(data)
    data["holdout"][0]["session_id"]="holdout-1"
    data["holdout"][1]["image"]=data["training"][0]["image"]
    with pytest.raises(ValueError,match="Duplicate decoded"):
        inspect(tmp_path,Dataset.model_validate(data))
    data["holdout"][1]["image"]="empty.png"
    data["holdout"][0]["objects"][1]["box_xywh"]=[80,0,32,32]
    with pytest.raises(ValueError,match="outside scene"):
        inspect(tmp_path,Dataset.model_validate(data))

def test_unknown_false_accept(tmp_path):
    data=fixture(tmp_path)
    Image.fromarray(patch("SKU-A",10)).save(tmp_path/"unknown.png")
    data["holdout"].append(dict(image="unknown.png",session_id="holdout-3",objects=[dict(sku_id=UNKNOWN,box_xywh=[0,0,32,32])]))
    _,r=evaluate(tmp_path,Dataset.model_validate(data),sizes=[32],stride_fraction=1)
    assert r["unknown_objects"]==1 and r["unknown_objects_with_detection"]==1
    assert r["micro"]["fp"]==1
    assert r["exact_scene_detection_rate"]==pytest.approx(2/3)

def test_matching_does_not_double_count():
    truth=[Annotation(sku_id="SKU-A",box_xywh=(0,0,32,32))]
    predictions=[dict(sku_id="SKU-A",box_xywh=[0,0,32,32]) for _ in range(2)]
    p,t=match(predictions,truth)
    assert len(p)==len(t)==1

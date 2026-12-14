import json
import numpy as np
from PIL import Image
import pytest
from cartpulse.detector import BACKGROUND,train,detect,validate,iou

def patch(label,variant):
    # Synthetic geometric objects, deliberately not real retail training data.
    if label==BACKGROUND:
        return np.full((32,32,3),100+variant,dtype=np.uint8)
    rgb=np.zeros((32,32,3),dtype=np.uint8)
    if label=="SKU-A":
        rgb[:]=[220,20+variant,20]
        rgb[:,12:20]=[245,245,245]
    else:
        rgb[:]=[20,20+variant,220]
        rgb[12:20,:]=[245,245,245]
    return rgb

def dataset(tmp_path):
    rows=[]
    for label in [BACKGROUND,"SKU-A","SKU-B"]:
        for v in [0,2,4,6]:
            path=tmp_path/f"{label}-{v}.png"
            Image.fromarray(patch(label,v)).save(path)
            rows.append(dict(sku_id=label,image=path.name))
    manifest=tmp_path/"train.json"
    manifest.write_text(json.dumps(rows))
    return manifest

def test_localization_from_new_image(tmp_path):
    model=train(dataset(tmp_path))
    # Three distinct windows with unseen pixel values. Two products plus background.
    scene=np.concatenate([patch("SKU-A",8),patch(BACKGROUND,8),patch("SKU-B",8)],axis=1)
    path=tmp_path/"scene.png"
    Image.fromarray(scene).save(path)
    result=detect(model,path,sizes=[32],stride_fraction=1)
    assert result["windows"]==3
    assert {d["sku_id"]:d["box_xywh"] for d in result["detections"]}=={"SKU-A":[0,0,32,32],"SKU-B":[64,0,32,32]}
    assert result["requires_review"] and not result["score_is_probability"]
    assert not result["payment_authorized"] and not result["gate_open"]
    bg=tmp_path/"background.png"
    Image.fromarray(patch(BACKGROUND,9)).save(bg)
    assert detect(model,bg,sizes=[32])["detections"]==[]

def test_duplicate_and_invalid_model(tmp_path):
    manifest=dataset(tmp_path)
    rows=json.loads(manifest.read_text())
    model=train(manifest)
    model["coefficients"][0][0]=float("nan")
    with pytest.raises(ValueError,match="coefficients"):
        validate(model)
    rows.append(rows[0])
    manifest.write_text(json.dumps(rows))
    with pytest.raises(ValueError,match="Duplicate"):
        train(manifest)
    assert iou([0,0,32,32],[0,0,32,32])==1
    assert iou([0,0,32,32],[32,0,32,32])==0

def test_multiscale_budget(tmp_path):
    model=train(dataset(tmp_path))
    path=tmp_path/"large.png"
    Image.new("RGB",(1200,1200)).save(path)
    with pytest.raises(ValueError,match="budget"):
        detect(model,path,sizes=[16],stride_fraction=.25)

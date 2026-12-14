import json
from PIL import Image
import pytest
from cartpulse.vision import train,predict,benchmark

def dataset(root,name,rows):
    data=[]
    for i,(sku,color) in enumerate(rows):
        path=root/f"{name}-{i}.png"
        Image.new("RGB",(32,32),color).save(path)
        data.append({"sku_id":sku,"image":path.name})
    manifest=root/f"{name}.json"
    manifest.write_text(json.dumps(data))
    return manifest

def test_classification_and_holdout(tmp_path):
    trainset=dataset(tmp_path,"train",[("A",(255,0,0)),("B",(0,255,0))])
    model=train(trainset)
    testset=dataset(tmp_path,"test",[("A",(245,5,0)),("B",(0,250,5)),("UNKNOWN",(0,0,255))])
    a=predict(model,tmp_path/"test-0.png")
    assert a["candidate_sku"]=="A"
    assert a["requires_review"] and not a["gate_open"] and not a["payment_authorized"]
    assert predict(model,tmp_path/"test-2.png")["candidate_sku"] is None
    d=benchmark(model,testset)
    assert (d["correct"],d["wrong"],d["rejected"])==(2,0,1)
    assert d["unknown_accepted"]==0
    assert d["coverage"]==2/3
    with pytest.raises(ValueError,match="overlap"): benchmark(model,trainset)

def test_reject_duplicate_and_ambiguous(tmp_path):
    duplicate=dataset(tmp_path,"duplicate",[("A",(1,2,3)),("B",(1,2,3))])
    with pytest.raises(ValueError,match="Duplicate"): train(duplicate)
    refs=dataset(tmp_path,"refs",[("A",(100,100,100)),("B",(102,100,100))])
    model=train(refs)
    Image.new("RGB",(32,32),(101,100,100)).save(tmp_path/"ambiguous.png")
    assert predict(model,tmp_path/"ambiguous.png")["candidate_sku"] is None

def test_invalid_model(tmp_path):
    model=train(dataset(tmp_path,"refs",[("A",(255,0,0)),("B",(0,255,0))]))
    model["references"][0]["feature"][0]=float("nan")
    with pytest.raises(ValueError,match="Invalid feature"):predict(model,tmp_path/"refs-0.png")

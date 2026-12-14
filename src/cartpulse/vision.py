"""Offline nearest-reference image classifier for pre-cropped product images.

Experimental baseline, not a detector or calibrated probability model.
No network, no automatic checkout authorization.
"""
import argparse
import hashlib
import json
import math
from pathlib import Path
from PIL import Image, ImageOps

SIZE=16
FEATURE_LENGTH=SIZE*SIZE*3
MAX_BYTES=12_000_000
MAX_PIXELS=12_000_000

def extract(path):
    path=Path(path)
    if path.stat().st_size>MAX_BYTES:
        raise ValueError("Image too large")
    with Image.open(path) as image:
        if image.format not in {"JPEG","PNG","WEBP"} or image.width*image.height>MAX_PIXELS:
            raise ValueError("Unsupported or oversized image")
        if getattr(image,"n_frames",1)!=1:
            raise ValueError("Animated images not supported")
        rgb=ImageOps.exif_transpose(image).convert("RGB")
        digest=hashlib.sha256(str(rgb.size).encode()+b":"+rgb.tobytes()).hexdigest()
        thumb=ImageOps.contain(rgb,(SIZE,SIZE),Image.Resampling.BILINEAR)
        canvas=Image.new("RGB",(SIZE,SIZE),(127,127,127))
        canvas.paste(thumb,((SIZE-thumb.width)//2,(SIZE-thumb.height)//2))
        return [v/255 for v in canvas.tobytes()],digest

def load_examples(manifest):
    manifest=Path(manifest)
    records=json.loads(manifest.read_text(encoding="utf-8"))
    if not isinstance(records,list) or not 1<=len(records)<=5000:
        raise ValueError("Expected 1–5000 labeled crops")
    root=manifest.resolve().parent
    examples=[]
    seen=set()
    for row in records:
        sku=row["sku_id"]
        if not isinstance(sku,str) or not sku or len(sku)>80:
            raise ValueError("Invalid SKU")
        path=(root/row["image"]).resolve()
        if not path.is_relative_to(root):
            raise ValueError("Image must be inside dataset directory")
        feature,digest=extract(path)
        if digest in seen:
            raise ValueError("Duplicate image content")
        seen.add(digest)
        examples.append({"sku_id":sku,"feature":feature,"digest":digest})
    return examples

def validate_model(model):
    if model.get("schema")!=1 or model.get("feature_length")!=FEATURE_LENGTH:
        raise ValueError("Unsupported model")
    refs=model["references"]
    if not isinstance(refs,list) or not 1<=len(refs)<=5000:
        raise ValueError("Invalid reference count")
    for row in refs:
        f=row["feature"]
        if len(f)!=FEATURE_LENGTH or any(not isinstance(x,(int,float)) or not math.isfinite(x) or not 0<=x<=1 for x in f):
            raise ValueError("Invalid feature vector")
        if not isinstance(row["sku_id"],str) or not row["sku_id"]:
            raise ValueError("Invalid SKU")
    return refs

def train(manifest):
    refs=load_examples(manifest)
    if len({r["sku_id"] for r in refs})<2:
        raise ValueError("At least two product classes required")
    return {"schema":1,"feature_length":FEATURE_LENGTH,"references":refs}

def _predict(refs,feature,max_distance,min_margin):
    if not (0<max_distance<=1 and 0<=min_margin<=1):
        raise ValueError("Invalid rejection thresholds")
    distances={}
    for row in refs:
        d=math.sqrt(sum((a-b)**2 for a,b in zip(feature,row["feature"]))/FEATURE_LENGTH)
        sku=row["sku_id"]
        distances[sku]=min(d,distances.get(sku,1.0))
    ranked=sorted(distances.items(),key=lambda x:(x[1],x[0]))
    sku,best=ranked[0]
    margin=ranked[1][1]-best if len(ranked)>1 else 0
    accepted=len(ranked)>1 and best<=max_distance and margin>=min_margin and margin>0
    return {"candidate_sku":sku if accepted else None,"nearest_sku":sku,"distance":round(best,6),"margin":round(margin,6),"requires_review":True,"payment_authorized":False,"gate_open":False}

def predict(model,path,max_distance=.22,min_margin=.04):
    refs=validate_model(model)
    feature,_=extract(path)
    return _predict(refs,feature,max_distance,min_margin)

def benchmark(model,manifest,max_distance=.22,min_margin=.04):
    refs=validate_model(model)
    test=load_examples(manifest)
    if {r["digest"] for r in refs}&{r["digest"] for r in test}:
        raise ValueError("Train/test image content overlap")
    counts={"samples":len(test),"correct":0,"wrong":0,"rejected":0}
    known={r["sku_id"] for r in refs}
    unknown_count=unknown_accepted=0
    for row in test:
        result=_predict(refs,row["feature"],max_distance,min_margin)
        candidate=result["candidate_sku"]
        if row["sku_id"] not in known:
            unknown_count+=1
            if candidate is not None: unknown_accepted+=1
        if candidate is None: counts["rejected"]+=1
        elif candidate==row["sku_id"]: counts["correct"]+=1
        else: counts["wrong"]+=1
    accepted=counts["correct"]+counts["wrong"]
    return {**counts,"coverage":accepted/len(test),"accuracy_on_accepted":counts["correct"]/accepted if accepted else None,
            "unknown_samples":unknown_count,"unknown_accepted":unknown_accepted,
            "experimental":True,"requires_review":True}

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest="command",required=True)
    t=sub.add_parser("train")
    t.add_argument("manifest");t.add_argument("model")
    for name in ("predict","benchmark"):
        p=sub.add_parser(name);p.add_argument("model");p.add_argument("input")
        p.add_argument("--max-distance",type=float,default=.22);p.add_argument("--min-margin",type=float,default=.04)
    a=parser.parse_args()
    if a.command=="train":
        model=train(a.manifest)
        Path(a.model).write_text(json.dumps(model,separators=(",",":")),encoding="utf-8")
        print(json.dumps({"references":len(model["references"]),"experimental":True}))
    else:
        model=json.loads(Path(a.model).read_text(encoding="utf-8"))
        fn=predict if a.command=="predict" else benchmark
        print(json.dumps(fn(model,a.input,a.max_distance,a.min_margin),indent=2))
if __name__=="__main__":
    main()

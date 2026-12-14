"""Experimental local object detector with supervised crop training.

HOG/color features and regularized linear classification; no cloud model,
calibrated probability, automatic checkout or hardware attestation.
"""
import argparse
import hashlib
import json
from pathlib import Path
import cv2
import numpy as np
from PIL import Image,ImageOps
from pydantic import Field
from .models import Strict

BACKGROUND="__background__"
WINDOW=32
HOG=cv2.HOGDescriptor((32,32),(16,16),(8,8),(8,8),9)
DIM=int(HOG.getDescriptorSize())+24
MAX_WINDOWS=12000

class Example(Strict):
    image: str=Field(min_length=1,max_length=512)
    sku_id: str=Field(min_length=1,max_length=80)

def load_image(path):
    path=Path(path)
    if path.stat().st_size>12_000_000: raise ValueError("Image too large")
    with Image.open(path) as im:
        if im.format not in {"PNG","JPEG","WEBP"} or im.width*im.height>12_000_000 or getattr(im,"n_frames",1)!=1:
            raise ValueError("Unsupported image")
        return np.asarray(ImageOps.exif_transpose(im).convert("RGB"))

def feature(rgb):
    small=cv2.resize(rgb,(WINDOW,WINDOW),interpolation=cv2.INTER_AREA)
    gray=cv2.cvtColor(small,cv2.COLOR_RGB2GRAY)
    hog=HOG.compute(gray).reshape(-1)
    color=np.concatenate([np.histogram(small[:,:,i],bins=8,range=(0,256))[0]/(WINDOW*WINDOW) for i in range(3)])
    return np.concatenate([hog,color]).astype(np.float64)

def digest(rgb):
    return hashlib.sha256(str(rgb.shape).encode()+b":"+rgb.tobytes()).hexdigest()

def train(manifest):
    manifest=Path(manifest).resolve(strict=True)
    if manifest.stat().st_size>2_000_000: raise ValueError("Manifest too large")
    return train_examples(manifest.parent,json.loads(manifest.read_text()))

def train_examples(root,rows):
    root=Path(root).resolve(strict=True)
    if not isinstance(rows,list) or not 9<=len(rows)<=2000:
        raise ValueError("Expected 9 to 2000 labeled crops")
    examples=[Example.model_validate(r) for r in rows]
    labels=sorted({r.sku_id for r in examples})
    if BACKGROUND not in labels or not 3<=len(labels)<=64 or any(sum(r.sku_id==label for r in examples)<3 for label in labels):
        raise ValueError("Need background and at least two SKUs, three crops per class")
    x=[];y=[];seen=set()
    for row in examples:
        p=(root/row.image).resolve(strict=True)
        if not p.is_relative_to(root): raise ValueError("Image outside dataset")
        rgb=load_image(p)
        if min(rgb.shape[:2])<16: raise ValueError("Crop too small")
        key=digest(rgb)
        if key in seen: raise ValueError("Duplicate training crop")
        seen.add(key)
        x.append(np.append(feature(rgb),1.))
        y.append(labels.index(row.sku_id))
    x=np.array(x)
    targets=np.eye(len(labels))[y]
    # Class-balanced ridge regression, preserving an explicit background class.
    weights=np.array([len(y)/(len(labels)*y.count(label)) for label in y])
    regularizer=np.eye(DIM+1)*.1
    regularizer[-1,-1]=0
    coefficients=np.linalg.solve(x.T@(x*weights[:,None])+regularizer,x.T@(targets*weights[:,None]))
    return {"schema":1,"feature_dim":DIM,"labels":labels,"coefficients":coefficients.tolist(),
            "training_digests":sorted(seen),"experimental":True}

def validate(model):
    if model.get("schema")!=1 or model.get("feature_dim")!=DIM: raise ValueError("Unsupported detector model")
    labels=model["labels"]
    if not isinstance(labels,list) or not 3<=len(labels)<=64 or any(not isinstance(s,str) or not 1<=len(s)<=80 for s in labels) or len(set(labels))!=len(labels) or BACKGROUND not in labels:
        raise ValueError("Invalid labels")
    coef=np.asarray(model["coefficients"],dtype=float)
    if coef.shape!=(DIM+1,len(labels)) or not np.isfinite(coef).all() or np.max(np.abs(coef))>10000:
        raise ValueError("Invalid coefficients")
    hashes=model["training_digests"]
    if not isinstance(hashes,list) or not 9<=len(hashes)<=2000 or any(not isinstance(h,str) or len(h)!=64 or any(c not in "0123456789abcdef" for c in h) for h in hashes):
        raise ValueError("Invalid training fingerprints")
    return labels,coef

def iou(a,b):
    x,y,w,h=a
    u,v,s,t=b
    overlap=max(0,min(x+w,u+s)-max(x,u))*max(0,min(y+h,v+t)-max(y,v))
    return overlap/(w*h+s*t-overlap)

def detect(model,image,*,sizes=(32,48,64,96,128),stride_fraction=.5,min_score=.55,min_margin=.2):
    labels,coef=validate(model)
    if not 1<=len(sizes)<=12 or len(set(sizes))!=len(sizes) or any(type(s)!=int or not 16<=s<=512 for s in sizes) or not .25<=stride_fraction<=1 or not 0<=min_score<=1 or not 0<min_margin<=1:
        raise ValueError("Invalid detection settings")
    rgb=load_image(image)
    h,w=rgb.shape[:2]
    candidates=[];count=0
    for size in sizes:
        if size>min(h,w): continue
        stride=max(1,int(size*stride_fraction))
        xs=list(range(0,w-size+1,stride));ys=list(range(0,h-size+1,stride))
        if xs[-1]!=w-size: xs.append(w-size)
        if ys[-1]!=h-size: ys.append(h-size)
        if count+len(xs)*len(ys)>MAX_WINDOWS: raise ValueError("Window budget exceeded; use a smaller ROI or fewer scales")
        for y in ys:
            for x in xs:
                count+=1
                scores=np.append(feature(rgb[y:y+size,x:x+size]),1.)@coef
                order=np.argsort(scores)
                best,second=int(order[-1]),int(order[-2])
                margin=float(scores[best]-scores[second])
                if labels[best]!=BACKGROUND and scores[best]>=min_score and margin>=min_margin:
                    candidates.append({"sku_id":labels[best],"box_xywh":[x,y,size,size],
                        "score":float(scores[best]),"margin":margin})
    if len(candidates)>1000: raise ValueError("Too many candidate windows; review required")
    # Suppress overlapping hypotheses, but reject strongly overlapping rival classes.
    accepted=[];ambiguous=0
    candidates.sort(key=lambda c:(-c["score"],-c["margin"],c["sku_id"],c["box_xywh"]))
    suppressed=set()
    for i,c in enumerate(candidates):
        if i in suppressed: continue
        overlaps=[(j,d) for j,d in enumerate(candidates[i+1:],i+1) if j not in suppressed and iou(c["box_xywh"],d["box_xywh"])>=.5]
        if any(d["sku_id"]!=c["sku_id"] for _,d in overlaps):
            ambiguous+=1
        else:
            accepted.append(c)
        suppressed.update(j for j,_ in overlaps)
    return {"image_sha256":digest(rgb),"windows":count,"detections":accepted,"ambiguous_groups":ambiguous,
            "score_is_probability":False,"requires_review":True,"hardware_attested":False,
            "payment_authorized":False,"gate_open":False}

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest="command",required=True)
    t=sub.add_parser("train")
    t.add_argument("manifest",type=Path);t.add_argument("model",type=Path)
    d=sub.add_parser("detect")
    d.add_argument("model",type=Path);d.add_argument("image",type=Path)
    d.add_argument("--sizes",type=int,nargs="+",default=[32,48,64,96,128])
    args=parser.parse_args()
    try:
        if args.command=="train":
            model=train(args.manifest)
            with args.model.open("x",encoding="utf-8") as f: json.dump(model,f,allow_nan=False)
            print(json.dumps({"classes":model["labels"],"samples":len(model["training_digests"]),"experimental":True}))
        else:
            if args.model.stat().st_size>20_000_000: raise ValueError("Model too large")
            print(json.dumps(detect(json.loads(args.model.read_text()),args.image,sizes=args.sizes),allow_nan=False))
    except (ValueError,OSError,KeyError,cv2.error,np.linalg.LinAlgError) as exc:
        parser.exit(2,"Detection rejected: "+str(exc)+"\n")

if __name__=="__main__":
    main()

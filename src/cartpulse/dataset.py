"""Offline dataset audit and holdout evaluation. No production authorization."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
from typing import Annotated,Literal
from pydantic import Field,model_validator
from .models import Strict
from .detector import BACKGROUND,train_examples,detect,load_image,digest,iou

UNKNOWN="__unknown__"
Token=Annotated[str,Field(min_length=1,max_length=80)]
Coord=Annotated[int,Field(strict=True,ge=0,le=12000000)]

class Crop(Strict):
    image: str=Field(min_length=1,max_length=512)
    session_id: Token
    sku_id: Token

class Annotation(Strict):
    sku_id: Token
    box_xywh: tuple[Coord,Coord,Coord,Coord]

class Scene(Strict):
    image: str=Field(min_length=1,max_length=512)
    session_id: Token
    objects: list[Annotation]=Field(max_length=100)

class Dataset(Strict):
    schema_version: Literal[1]
    source: Literal["synthetic_fixture","merchant_labeled_unverified"]
    training: list[Crop]=Field(min_length=9,max_length=2000)
    holdout: list[Scene]=Field(min_length=2,max_length=200)

    @model_validator(mode="after")
    def splits(self):
        if {r.session_id for r in self.training}&{r.session_id for r in self.holdout}:
            raise ValueError("Training/holdout session overlap")
        labels={r.sku_id for r in self.training}
        if UNKNOWN in labels or BACKGROUND not in labels or len(labels)<3:
            raise ValueError("Training requires background and at least two known SKUs")
        seen={a.sku_id for r in self.holdout for a in r.objects}
        if BACKGROUND in seen or seen-(labels|{UNKNOWN}):
            raise ValueError("Holdout uses invalid SKU; label unseen products as __unknown__")
        if not (labels-{BACKGROUND})<=seen or not any(not r.objects for r in self.holdout):
            raise ValueError("Holdout must cover each trained SKU and at least one empty scene")
        return self

def canonical(value):
    return json.dumps(value,sort_keys=True,separators=(",",":"),allow_nan=False).encode()

def inspect(root,data):
    root=Path(root).resolve(strict=True)
    records={};seen=set()
    for row in [*data.training,*data.holdout]:
        path=(root/row.image).resolve(strict=True)
        if not path.is_relative_to(root) or not path.is_file():
            raise ValueError("Image outside dataset")
        rgb=load_image(path)
        key=digest(rgb)
        if key in seen: raise ValueError("Duplicate decoded image across dataset")
        seen.add(key)
        h,w=rgb.shape[:2]
        if isinstance(row,Scene):
            boxes=set()
            for a in row.objects:
                x,y,bw,bh=a.box_xywh
                if bw<1 or bh<1 or x+bw>w or y+bh>h:
                    raise ValueError("Annotation outside scene")
                if a.box_xywh in boxes: raise ValueError("Duplicate annotation box")
                boxes.add(a.box_xywh)
        records[row.image]={"sha256_decoded":key,"width":w,"height":h}
    return records

def match(predictions,truth):
    # Maximum-cardinality one-to-one matching of same-SKU boxes with IoU >= .5.
    edges=[]
    for p in predictions:
        choices=[(iou(p["box_xywh"],a.box_xywh),j) for j,a in enumerate(truth) if p["sku_id"]==a.sku_id]
        edges.append([j for overlap,j in sorted(choices,reverse=True) if overlap>=.5])
    assigned={}
    def augment(i,visited):
        for j in edges[i]:
            if j in visited: continue
            visited.add(j)
            if j not in assigned or augment(assigned[j],visited):
                assigned[j]=i
                return True
        return False
    for i in range(len(predictions)):
        augment(i,set())
    return set(assigned.values()),set(assigned)

def evaluate(root,data,*,sizes=(32,48,64,96,128),stride_fraction=.5,min_score=.55,min_margin=.2):
    root=Path(root).resolve(strict=True)
    before=inspect(root,data)
    model=train_examples(root,[dict(image=r.image,sku_id=r.sku_id) for r in data.training])
    if set(model["training_digests"])!={before[r.image]["sha256_decoded"] for r in data.training}:
        raise ValueError("Training images changed")
    labels=set(model["labels"])-{BACKGROUND}
    tp=Counter();fp=Counter();fn=Counter()
    unknown=unknown_hit=exact=0
    absolute_count_error=0
    empty_scenes=empty_false_positive=0
    ambiguity=0
    rows=[]
    for scene in data.holdout:
        report=detect(model,root/scene.image,sizes=sizes,stride_fraction=stride_fraction,min_score=min_score,min_margin=min_margin)
        if report["image_sha256"]!=before[scene.image]["sha256_decoded"]:
            raise ValueError("Holdout image changed")
        if report["windows"]==0: raise ValueError("No detection windows in holdout scene")
        predictions=report["detections"]
        truth=scene.objects
        matched_p,matched_t=match(predictions,truth)
        for i,p in enumerate(predictions):
            (tp if i in matched_p else fp)[p["sku_id"]]+=1
        for j,a in enumerate(truth):
            if a.sku_id==UNKNOWN:
                unknown+=1
                unknown_hit+=any(iou(p["box_xywh"],a.box_xywh)>=.5 for p in predictions)
            elif j not in matched_t:
                fn[a.sku_id]+=1
        expected=Counter(a.sku_id for a in truth)
        observed=Counter(p["sku_id"] for p in predictions)
        error=sum(abs(expected[k]-observed[k]) for k in expected.keys()|observed.keys())
        absolute_count_error+=error
        exact+=int(len(matched_p)==len(predictions)==len(truth) and report["ambiguous_groups"]==0)
        ambiguity+=report["ambiguous_groups"]
        if not truth:
            empty_scenes+=1
            empty_false_positive+=bool(predictions)
        rows.append({"session_id":scene.session_id,"image_sha256":report["image_sha256"],"true_objects":len(truth),"predicted_objects":len(predictions),"matched":len(matched_p),"absolute_sku_count_error":error,"ambiguous_groups":report["ambiguous_groups"]})
    if inspect(root,data)!=before: raise ValueError("Dataset changed during evaluation")
    def metrics(t,p,n):
        return {"tp":t,"fp":p,"fn":n,"precision":t/(t+p) if t+p else None,"recall":t/(t+n) if t+n else None}
    result={"schema_version":1,"source":data.source,"dataset_sha256":hashlib.sha256(canonical({"manifest":data.model_dump(mode="json"),"images":before})).hexdigest(),
            "model_sha256":hashlib.sha256(canonical(model)).hexdigest(),
            "training_samples":len(data.training),"holdout_scenes":len(data.holdout),
            "settings":{"sizes":list(sizes),"stride_fraction":stride_fraction,"min_score":min_score,"min_margin":min_margin,"iou_threshold":.5},
            "micro":metrics(sum(tp.values()),sum(fp.values()),sum(fn.values())),
            "per_sku":{k:metrics(tp[k],fp[k],fn[k]) for k in sorted(labels)},
            "exact_scene_detection_rate":exact/len(rows),"mean_absolute_sku_count_error":absolute_count_error/len(rows),
            "unknown_objects":unknown,"unknown_objects_with_detection":unknown_hit,
            "unknown_overlap_rate":unknown_hit/unknown if unknown else None,
            "empty_scenes":empty_scenes,"empty_scenes_with_detection":empty_false_positive,
            "ambiguous_groups":ambiguity,"scenes":rows,"session_ids_declared_unverified":True,
            "requires_review":True,"production_approved":False,"hardware_attested":False,
            "payment_authorized":False,"gate_open":False}
    return model,result

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest",type=Path)
    parser.add_argument("model_output",type=Path)
    parser.add_argument("--sizes",nargs="+",type=int,default=[32,48,64,96,128])
    args=parser.parse_args()
    try:
        if args.manifest.stat().st_size>4_000_000: raise ValueError("Manifest too large")
        data=Dataset.model_validate_json(args.manifest.read_text(encoding="utf-8"))
        model,result=evaluate(args.manifest.resolve().parent,data,sizes=args.sizes)
        with args.model_output.open("x",encoding="utf-8") as f: json.dump(model,f,allow_nan=False)
        print(json.dumps(result,indent=2,allow_nan=False))
    except (ValueError,OSError,KeyError) as exc:
        parser.exit(2,"Dataset rejected: "+str(exc)+"\n")

if __name__=="__main__":
    main()

"""Stationary cart pilot acquisition: camera candidates, bracketed weight, catalog.

Never a payable transaction or verified cart count. No fabricated confidence.
"""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import time
from typing import Literal
from pydantic import Field
from .models import Strict,CartType,WeightTelemetrySample,PromotionType
from .capture import CaptureConfig,acquire
from .association import Rig,run_session,read_json
from .scale import Calibration,read_sample
from .catalog_import import load_snapshot,fingerprint
from .engine import round_ratio

MAX_WINDOW_MS=5000
MAX_BRACKET_MS=2000
MAX_DRIFT_G=20

class ScaleReading(Strict):
    weight_sample: WeightTelemetrySample
    sample_count: int=Field(ge=3,le=25)
    spread_g: float=Field(ge=0,le=500000)
    received_monotonic_ms: int=Field(ge=0)
    pilot_only: Literal[True]
    hardware_attested: Literal[False]

def reconcile(association,catalog,before:ScaleReading,after:ScaleReading,*,started_ms:int,ended_ms:int,expected_tare_g:int):
    alerts=[]
    def alert(code):
        if code not in alerts: alerts.append(code)
    a,b=before.weight_sample,after.weight_sample
    if not (before.received_monotonic_ms<=started_ms<=ended_ms<=after.received_monotonic_ms
            and after.received_monotonic_ms-before.received_monotonic_ms<=MAX_WINDOW_MS
            and started_ms-before.received_monotonic_ms<=MAX_BRACKET_MS
            and after.received_monotonic_ms-ended_ms<=MAX_BRACKET_MS):
        alert("STALE_OR_UNBRACKETED_CAPTURE")
    if a.cart_type!=b.cart_type or abs(a.tare_weight_kg*1000-expected_tare_g)>.01 or abs(b.tare_weight_kg*1000-expected_tare_g)>.01 or min(a.gross_weight_kg,b.gross_weight_kg)*1000<expected_tare_g:
        alert("INVALID_TARE")
    if not a.stable or not b.stable or max(before.spread_g,after.spread_g)>MAX_DRIFT_G:
        alert("UNSTABLE_SCALE")
    if abs(a.gross_weight_kg-b.gross_weight_kg)*1000>MAX_DRIFT_G+.000001:
        alert("WEIGHT_CHANGED_DURING_CAPTURE")
    if association["unresolved_groups"] or association["detector_ambiguous_groups"]:
        alert("UNRESOLVED_VISION")
    counts=Counter(g["sku_id"] for g in association["candidate_groups"])
    if not counts: alert("NO_MULTIVIEW_CANDIDATES")
    unknown=sorted(set(counts)-set(catalog.by_sku))
    if unknown: alert("UNKNOWN_CATALOG_SKU")
    lines=[]
    expected_weight=0.
    tolerance=65.
    for sku,qty in sorted(counts.items()):
        if sku in unknown: continue
        item=catalog.get(sku)
        gross=qty*item.unit_price_cents
        discount=(qty//3)*item.unit_price_cents if item.promo_type==PromotionType.MULTI_BUY_3_FOR_2 else round_ratio(gross*item.promo_value,100) if item.promo_type==PromotionType.PERCENT_OFF else 0
        deposit=qty*item.pfand_cents
        lines.append({"sku_id":sku,"name":item.name,"quantity":qty,"unit_price_cents":item.unit_price_cents,
            "discount_cents":discount,"deposit_cents":deposit,"candidate_total_cents":gross-discount+deposit})
        expected_weight+=qty*item.nominal_weight_g
        tolerance+=qty*item.weight_tolerance_g*.5
    tolerance=min(tolerance,500.)
    measured=[round(w.gross_weight_kg*1000-expected_tare_g,2) for w in (a,b)]
    if not unknown and any(abs(m-expected_weight)>tolerance for m in measured):
        alert("WEIGHT_MISMATCH")
    return {"status":"OPERATOR_ASSIST","alerts":alerts,
        "sensor_consistency_passed":not alerts,"requires_review":True,
        "candidate_counts":dict(counts),"unknown_catalog_skus":unknown,
        "candidate_line_items":lines,"candidate_total_cents":sum(l["candidate_total_cents"] for l in lines) if not alerts else None,
        "catalog_sha256":fingerprint(catalog.list_all()),"catalog_source":catalog.source,
        "net_weight_before_after_g":measured,"candidate_catalog_weight_g":round(expected_weight,2),
        "weight_tolerance_g":tolerance,"scale_before":before.model_dump(mode="json"),"scale_after":after.model_dump(mode="json"),
        "capture_started_ms":started_ms,"capture_ended_ms":ended_ms,
        "complete_cart_count_verified":False,"hardware_attested":False,"exposure_synchronized":False,
        "payment_authorized":False,"gate_open":False,"fiscal_receipt":False,"pilot_only":True}

def capture_and_reconcile(config,rig,model,catalog,reader,calibration,cart_type,tare_g,output,*,controlled_area,offline_files=None,sizes=(32,48,64,96,128)):
    if not controlled_area: raise ValueError("Controlled stationary cart area confirmation required")
    if not 0<tare_g<=100000: raise ValueError("Invalid measured tare")
    if {c.camera_id for c in config.cameras}!={p.camera_id for p in rig.cameras} or any((p.intrinsics.width,p.intrinsics.height)!=(config.width,config.height) for p in rig.cameras):
        raise ValueError("Capture configuration does not match calibrated rig")
    started=time.perf_counter()
    before=ScaleReading.model_validate(read_sample(reader,calibration,cart_type,tare_g))
    session=acquire(config,output,controlled_area=True,offline_files=offline_files)
    after=ScaleReading.model_validate(read_sample(reader,calibration,cart_type,tare_g))
    manifest_path=session/"manifest.json"
    manifest_hash=hashlib.sha256(manifest_path.read_bytes()).hexdigest()
    manifest=read_json(manifest_path,100000)
    start_ms=manifest["capture_started_monotonic_ns"]//1000000
    end_ms=manifest["capture_finished_monotonic_ns"]//1000000
    association=run_session(session,rig,model,sizes=sizes)
    if hashlib.sha256(manifest_path.read_bytes()).hexdigest()!=manifest_hash:
        raise ValueError("Capture manifest changed")
    result=reconcile(association,catalog,before,after,started_ms=start_ms,ended_ms=end_ms,expected_tare_g=tare_g)
    result.update({"capture_session":session.name,"capture_manifest_sha256":manifest_hash,
        "capture_source":manifest["source"],"association":association,
        "processing_elapsed_ms":round((time.perf_counter()-started)*1000,3)})
    return result

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("config",type=Path);parser.add_argument("rig",type=Path)
    parser.add_argument("model",type=Path);parser.add_argument("catalog",type=Path)
    parser.add_argument("output",type=Path)
    parser.add_argument("--port",required=True)
    parser.add_argument("--baud",type=int,default=9600,choices=[1200,2400,4800,9600,19200,38400,57600,115200])
    parser.add_argument("--zero-g",type=int,required=True)
    parser.add_argument("--span-raw-g",type=int,required=True)
    parser.add_argument("--span-reference-g",type=int,required=True)
    parser.add_argument("--tare-g",type=int,required=True)
    parser.add_argument("--cart-type",required=True,choices=[c.value for c in CartType])
    parser.add_argument("--sizes",type=int,nargs="+",default=[32,48,64,96,128])
    parser.add_argument("--controlled-area",action="store_true")
    args=parser.parse_args()
    if not args.controlled_area or "://" in args.port:
        parser.error("Authorized stationary cart area and local serial device required")
    import serial
    try:
        config=CaptureConfig.model_validate(read_json(args.config,100000))
        rig=Rig.model_validate(read_json(args.rig,100000))
        model=read_json(args.model,20000000)
        catalog=load_snapshot(args.catalog)
        cal=Calibration(args.zero_g,args.span_raw_g,args.span_reference_g)
        with serial.Serial(args.port,baudrate=args.baud,timeout=.25,write_timeout=.25) as port:
            # Drop queued samples before each acquisition, never send commands.
            class FreshReader:
                def __init__(self): self.calls=0
                def read_until(self,expected,size):
                    if self.calls%5==0: port.reset_input_buffer()
                    self.calls+=1
                    return port.read_until(expected,size)
            result=capture_and_reconcile(config,rig,model,catalog,FreshReader(),cal,CartType(args.cart_type),args.tare_g,args.output,controlled_area=True,sizes=args.sizes)
        print(json.dumps(result,indent=2,allow_nan=False))
    except (ValueError,RuntimeError,OSError,KeyError,ImportError,serial.SerialException) as exc:
        parser.exit(2,"Capture rejected: "+str(exc)+"\n")

if __name__=="__main__":
    main()

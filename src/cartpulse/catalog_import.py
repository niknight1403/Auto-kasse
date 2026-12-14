"""Offline validation of merchant-authorized product catalogs. Pilot only."""
import argparse
import csv
import hashlib
import io
import json
import os
import re
import tempfile
from pathlib import Path
from .models import CatalogItem, PromotionType
from .catalog import CatalogService

MAX_BYTES=20_000_000
MAX_ROWS=50_000
COLUMNS=tuple(CatalogItem.model_fields)

def gtin_valid(value):
    if not re.fullmatch(r"[0-9]{8}|[0-9]{12}|[0-9]{13}|[0-9]{14}",value):
        return False
    return sum(int(c)*(3 if i%2 else 1) for i,c in enumerate(reversed(value)))%10==0

def validate_items(rows):
    if not isinstance(rows,list) or not 1<=len(rows)<=MAX_ROWS:
        raise ValueError("Invalid catalog row count")
    items=[]
    skus=set()
    gtins=set()
    for n,row in enumerate(rows,1):
        try:
            item=CatalogItem.model_validate(row)
            if not re.fullmatch(r"[A-Za-z0-9_.-]{1,80}",item.sku_id):
                raise ValueError("Invalid SKU")
            if not gtin_valid(item.gtin_ean):
                raise ValueError("Invalid GTIN checksum")
            if not (1<=len(item.name.strip())<=200 and 1<=len(item.category.strip())<=100):
                raise ValueError("Invalid name/category")
            if item.vat_rate_bps not in (700,1900):
                raise ValueError("Unsupported pilot VAT configuration")
            if item.pfand_cents>100000:
                raise ValueError("Deposit exceeds pilot limit")
            if item.promo_type==PromotionType.PERCENT_OFF:
                if not 1<=item.promo_value<=100:
                    raise ValueError("Invalid percentage promotion")
            elif item.promo_value!=0:
                raise ValueError("Unexpected promotion value")
            normalized=item.gtin_ean.zfill(14)
            if item.sku_id in skus or normalized in gtins:
                raise ValueError("Duplicate SKU or GTIN")
            skus.add(item.sku_id)
            gtins.add(normalized)
            items.append(item)
        except (ValueError,TypeError) as exc:
            raise ValueError(f"Invalid catalog row {n}: {exc}") from exc
    return sorted(items,key=lambda i:i.sku_id)

def read_bounded(path):
    with Path(path).open("rb") as stream:
        data=stream.read(MAX_BYTES+1)
    if len(data)>MAX_BYTES:
        raise ValueError("Catalog exceeds size limit")
    return data

def canonical(items):
    return json.dumps([i.model_dump(mode="json") for i in items],ensure_ascii=False,sort_keys=True,separators=(",",":"),allow_nan=False)

def fingerprint(items):
    return hashlib.sha256(canonical(sorted(items,key=lambda i:i.sku_id)).encode("utf-8")).hexdigest()

def from_csv(path):
    reader=csv.DictReader(io.StringIO(read_bounded(path).decode("utf-8-sig"),newline=""),strict=True)
    if reader.fieldnames is None or len(reader.fieldnames)!=len(COLUMNS) or set(reader.fieldnames)!=set(COLUMNS):
        raise ValueError("CSV headers must match catalog schema")
    rows=[]
    for row in reader:
        if len(rows)>=MAX_ROWS:
            raise ValueError("Too many rows")
        if None in row or any(v is None or not v.strip() for v in row.values()):
            raise ValueError("Missing or extra CSV columns")
        rows.append({k:v.strip() for k,v in row.items()})
    return validate_items(rows)

def write_snapshot(items,path):
    path=Path(path)
    items=validate_items([i.model_dump(mode="json") for i in items])
    payload=json.dumps({"schema":1,"sha256":fingerprint(items),"items":json.loads(canonical(items))},ensure_ascii=False,indent=2)
    if len(payload.encode("utf-8"))>MAX_BYTES:
        raise ValueError("Snapshot exceeds size limit")
    tmp=None
    try:
        with tempfile.NamedTemporaryFile(mode="w",encoding="utf-8",dir=path.parent,delete=False) as out:
            tmp=Path(out.name)
            out.write(payload)
            out.flush()
            os.fsync(out.fileno())
        os.replace(tmp,path)
    finally:
        if tmp is not None:
            tmp.unlink(missing_ok=True)
    return fingerprint(items)

def load_snapshot(path):
    data=json.loads(read_bounded(path))
    if not isinstance(data,dict) or set(data)!={"schema","sha256","items"} or data["schema"]!=1:
        raise ValueError("Invalid snapshot schema")
    items=validate_items(data["items"])
    if data["sha256"]!=fingerprint(items):
        raise ValueError("Catalog snapshot checksum mismatch")
    return CatalogService(items,source="merchant_snapshot")

def configured_catalog():
    path=os.getenv("CARTPULSE_CATALOG_FILE")
    return load_snapshot(path) if path else CatalogService()

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv")
    parser.add_argument("snapshot")
    args=parser.parse_args()
    if Path(args.csv).resolve()==Path(args.snapshot).resolve():
        parser.error("Input and output must be different files")
    items=from_csv(args.csv)
    print(json.dumps({"items":len(items),"sha256":write_snapshot(items,args.snapshot),"pilot_only":True}))

if __name__=="__main__":
    main()

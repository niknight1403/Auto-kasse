"""Non-fiscal pilot audit bundle. Not a TSE, DSFinV-K or proof of payment."""
import argparse
from contextlib import closing
from datetime import datetime
import hashlib
import hmac
import json
from pathlib import Path
import re
from fastapi import APIRouter,Header,HTTPException
from .transactions import authorize,schema,get
from .receipts import receipt,fingerprint

MAX_TRANSACTIONS=500
MAX_BYTES=20_000_000
DISCLAIMER="PILOT AUDIT - NO FISCAL EXPORT - NO PROOF OF PAYMENT"

def canonical(data):
    return json.dumps(data,sort_keys=True,separators=(",",":"),ensure_ascii=False,allow_nan=False).encode("utf-8")

def digest(data):
    return hashlib.sha256(canonical(data)).hexdigest()

def validate_transaction(tx,pass_row,attempt):
    tid=tx["transaction_id"]
    source,status,total,snapshot=pass_row
    if source!=tx["source"] or status!="INSTANT_APPROVED" or total!=tx["total_cents"] or json.loads(snapshot)!=tx["snapshot"]:
        raise HTTPException(409,"Transaction/pass snapshot mismatch")
    doc=receipt(tx)
    if not re.fullmatch(r"[a-f0-9]{64}",doc["catalog_sha256"]):
        raise HTTPException(409,"Invalid catalog fingerprint")
    doc["document_sha256"]=fingerprint(doc)
    events=tx["events"]
    if not events or events[0]["event_type"]!="TRANSACTION_OPENED" or events[0]["details"]!={"total_cents":total,"source":source}:
        raise HTTPException(409,"Missing or inconsistent opening event")
    kinds=[e["event_type"] for e in events]
    expected=["TRANSACTION_OPENED"]
    if attempt:
        expected.append("STRIPE_TEST_RESERVED")
        if attempt["provider_id"]:
            expected.append("STRIPE_TEST_CREATED")
        if attempt["provider_status"]=="canceled":
            expected.append("STRIPE_TEST_CANCELLED")
            if tx["state"]!="CANCELLED" or not attempt["provider_id"]:
                raise HTTPException(409,"Inconsistent test cancellation")
        elif tx["state"]=="CANCELLED":
            raise HTTPException(409,"Unreconciled test attempt")
    if tx["state"]=="CANCELLED":
        expected.append("TRANSACTION_CANCELLED")
        if not tx["cancel_reason"] or events[-1]["details"]!={"reason":tx["cancel_reason"]}:
            raise HTTPException(409,"Invalid cancellation reason")
    elif tx["state"]!="PAYMENT_UNAVAILABLE" or tx["cancel_reason"] is not None:
        raise HTTPException(409,"Invalid transaction state")
    if kinds!=expected or any(b["seq"]<=a["seq"] for a,b in zip(events,events[1:])):
        raise HTTPException(409,"Unexpected event sequence")
    if attempt and attempt["provider_id"]:
        created=next(e["details"] for e in events if e["event_type"]=="STRIPE_TEST_CREATED")
        if created.get("provider_id")!=attempt["provider_id"]:
            raise HTTPException(409,"Provider identifier mismatch")
        if attempt["provider_status"]=="canceled":
            cancelled=next(e["details"] for e in events if e["event_type"]=="STRIPE_TEST_CANCELLED")
            if cancelled!={"provider_id":attempt["provider_id"],"status":"canceled"}:
                raise HTTPException(409,"Provider cancellation event mismatch")
        elif created.get("status")!=attempt["provider_status"]:
            raise HTTPException(409,"Stored test status mismatch")
    return {"transaction_id":tid,"pass_id":tx["pass_id"],"receipt":doc,
        "events":events,"stripe_test_attempt":attempt,"payment_authorized":False}

def export(c):
    # The caller holds a consistent SQLite read transaction.
    ids=[r[0] for r in c.execute("SELECT transaction_id FROM pilot_transactions ORDER BY created_at,transaction_id LIMIT ?",(MAX_TRANSACTIONS+1,))]
    if len(ids)>MAX_TRANSACTIONS:
        raise HTTPException(409,"Pilot export limit exceeded; no truncated export")
    has_attempts=c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='stripe_test_attempts'").fetchone()
    records=[]
    previous="0"*64
    for tid in ids:
        tx=get(c,tid)
        p=c.execute("SELECT source,status,total,result FROM passes WHERE pass_id=?",(tx["pass_id"],)).fetchone()
        if p is None: raise HTTPException(409,"Missing originating pass")
        attempt=None
        if has_attempts:
            a=c.execute("SELECT reserved_at,provider_id,provider_status FROM stripe_test_attempts WHERE transaction_id=?",(tid,)).fetchone()
            if a: attempt=dict(zip(("reserved_at","provider_id","provider_status"),a))
        item=validate_transaction(tx,p,attempt)
        entry={"index":len(records)+1,"previous_sha256":previous,"record":item}
        entry["entry_sha256"]=digest(entry)
        previous=entry["entry_sha256"]
        records.append(entry)
    payload={"schema_version":1,"disclaimer":DISCLAIMER,"scope":"all_stored_pilot_transactions",
        "transaction_count":len(records),"chain_head_sha256":previous,"entries":records,
        "tse_status":"NOT_CONFIGURED","dsfinv_k":False,"fiscal_receipt":False,
        "payment_authorized":False,"gate_open":False,"actual_revenue_cents":None}
    result={"payload":payload,"export_sha256":digest(payload)}
    if len(canonical(result))>MAX_BYTES: raise HTTPException(409,"Pilot export byte limit exceeded")
    return result

def verify(bundle,expected_sha256):
    if not re.fullmatch(r"[a-f0-9]{64}",expected_sha256):
        raise ValueError("Externally retained SHA-256 required")
    if set(bundle)!={"payload","export_sha256"}:
        raise ValueError("Unexpected export schema")
    p=bundle["payload"]
    actual=digest(p)
    if not hmac.compare_digest(actual,expected_sha256) or not hmac.compare_digest(actual,bundle["export_sha256"]):
        raise ValueError("Export checksum mismatch")
    if p.get("schema_version")!=1 or p.get("disclaimer")!=DISCLAIMER or p.get("tse_status")!="NOT_CONFIGURED" or any(p.get(k) is not False for k in ("dsfinv_k","fiscal_receipt","payment_authorized","gate_open")) or p.get("actual_revenue_cents") is not None:
        raise ValueError("Invalid pilot export flags")
    rows=p["entries"]
    if len(rows)!=p["transaction_count"] or len(rows)>MAX_TRANSACTIONS:
        raise ValueError("Export count mismatch")
    previous="0"*64
    for i,entry in enumerate(rows,1):
        if entry["index"]!=i or entry["previous_sha256"]!=previous or digest({k:v for k,v in entry.items() if k!="entry_sha256"})!=entry["entry_sha256"]:
            raise ValueError("Export hash chain mismatch")
        doc=entry["record"]["receipt"]
        if fingerprint({k:v for k,v in doc.items() if k!="document_sha256"})!=doc["document_sha256"]:
            raise ValueError("Receipt checksum mismatch")
        previous=entry["entry_sha256"]
    if p["chain_head_sha256"]!=previous: raise ValueError("Export chain head mismatch")
    return {"integrity_matches_external_digest":True,"transaction_count":len(rows),
        "export_sha256":actual,"fiscal_certified":False,"payment_authorized":False}

def build_fiscal_audit_router(connection):
    router=APIRouter(prefix="/api/pilot-audit",tags=["non-fiscal pilot audit"])
    @router.get("/export")
    def download(x_operator_token:str|None=Header(default=None)):
        authorize(x_operator_token)
        with closing(connection()) as c,c:
            schema(c)
            c.execute("BEGIN")
            return export(c)
    return router

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("export",type=Path)
    parser.add_argument("--expected-sha256",required=True)
    args=parser.parse_args()
    try:
        if args.export.stat().st_size>MAX_BYTES: raise ValueError("Export too large")
        print(json.dumps(verify(json.loads(args.export.read_text(encoding="utf-8")),args.expected_sha256),indent=2))
    except (ValueError,TypeError,KeyError,OSError) as exc:
        parser.exit(2,"Verification rejected: "+str(exc)+"\n")

if __name__=="__main__":
    main()

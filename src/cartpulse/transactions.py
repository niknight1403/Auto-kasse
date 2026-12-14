"""Local pilot transaction lifecycle. No payment or fiscal authorization."""
from contextlib import closing
from datetime import datetime, timezone
from hmac import compare_digest
import json
import os
from uuid import uuid4
from fastapi import APIRouter, Header, HTTPException
from pydantic import Field
from .models import Strict

class OpenTransaction(Strict):
    pass_id: str = Field(min_length=1,max_length=80)

class CancelTransaction(Strict):
    reason: str = Field(min_length=1,max_length=500)

def now():
    return datetime.now(timezone.utc).isoformat()

def authorize(token):
    expected=os.getenv("CARTPULSE_OPERATOR_TOKEN","")
    if len(expected)<32:
        raise HTTPException(503,"Operator mode not configured")
    if not token or not compare_digest(token.encode(),expected.encode()):
        raise HTTPException(401,"Operator authorization required")

def schema(c):
    c.execute("""CREATE TABLE IF NOT EXISTS pilot_transactions(
        transaction_id TEXT PRIMARY KEY, pass_id TEXT NOT NULL UNIQUE,
        source TEXT NOT NULL, state TEXT NOT NULL CHECK(state IN ('PAYMENT_UNAVAILABLE','CANCELLED')),
        total_cents INTEGER NOT NULL CHECK(total_cents>=0), snapshot TEXT NOT NULL,
        created_at TEXT NOT NULL, cancel_reason TEXT,
        FOREIGN KEY(pass_id) REFERENCES passes(pass_id))""")
    c.execute("""CREATE TABLE IF NOT EXISTS pilot_transaction_events(
        seq INTEGER PRIMARY KEY AUTOINCREMENT, transaction_id TEXT NOT NULL,
        event_type TEXT NOT NULL, created_at TEXT NOT NULL, details TEXT NOT NULL,
        FOREIGN KEY(transaction_id) REFERENCES pilot_transactions(transaction_id))""")

def event(c,tid,kind,details):
    c.execute("INSERT INTO pilot_transaction_events(transaction_id,event_type,created_at,details) VALUES(?,?,?,?)",(tid,kind,now(),json.dumps(details)))

def get(c,tid):
    r=c.execute("SELECT transaction_id,pass_id,source,state,total_cents,snapshot,created_at,cancel_reason FROM pilot_transactions WHERE transaction_id=?",(tid,)).fetchone()
    if r is None: raise HTTPException(404,"Transaction not found")
    t=dict(zip(("transaction_id","pass_id","source","state","total_cents","snapshot","created_at","cancel_reason"),r))
    t["snapshot"]=json.loads(t["snapshot"])
    t["events"]=[dict(seq=s,event_type=k,created_at=a,details=json.loads(d)) for s,k,a,d in c.execute("SELECT seq,event_type,created_at,details FROM pilot_transaction_events WHERE transaction_id=? ORDER BY seq",(tid,))]
    t.update(pilot_only=True,payment_authorized=False,gate_open=False,fiscal_receipt=False)
    return t

def build_transaction_router(connection):
    router=APIRouter(prefix="/api/transactions",tags=["pilot transactions"])

    @router.post("")
    def open_transaction(body:OpenTransaction,x_operator_token:str|None=Header(default=None)):
        authorize(x_operator_token)
        with closing(connection()) as c, c:
            schema(c)
            c.execute("BEGIN IMMEDIATE")
            existing=c.execute("SELECT transaction_id FROM pilot_transactions WHERE pass_id=?",(body.pass_id,)).fetchone()
            if existing: return get(c,existing[0])
            p=c.execute("SELECT source,status,total,result FROM passes WHERE pass_id=?",(body.pass_id,)).fetchone()
            if p is None: raise HTTPException(404,"Pass not found")
            source,status,total,result=p
            if status!="INSTANT_APPROVED" or total<0:
                raise HTTPException(409,"Pass requires correction or review; no transaction may be opened")
            snapshot=json.loads(result)
            if snapshot.get("grand_total_cents")!=total or not snapshot.get("line_items") or not snapshot.get("catalog_sha256"):
                raise HTTPException(409,"Missing or inconsistent versioned pricing snapshot")
            tid=str(uuid4())
            c.execute("INSERT INTO pilot_transactions VALUES(?,?,?,?,?,?,?,NULL)",(tid,body.pass_id,source,"PAYMENT_UNAVAILABLE",total,result,now()))
            event(c,tid,"TRANSACTION_OPENED",{"total_cents":total,"source":source})
            return get(c,tid)

    @router.get("/{tid}")
    def detail(tid:str,x_operator_token:str|None=Header(default=None)):
        authorize(x_operator_token)
        with closing(connection()) as c, c:
            schema(c)
            return get(c,tid)

    @router.post("/{tid}/cancel")
    def cancel(tid:str,body:CancelTransaction,x_operator_token:str|None=Header(default=None)):
        authorize(x_operator_token)
        reason=body.reason.strip()
        if not reason: raise HTTPException(422,"Cancellation reason required")
        with closing(connection()) as c, c:
            schema(c)
            c.execute("BEGIN IMMEDIATE")
            old=get(c,tid)
            if old["state"]=="CANCELLED":
                if old["cancel_reason"]!=reason: raise HTTPException(409,"Cancellation already recorded")
                return old
            if c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='stripe_test_attempts'").fetchone():
                if c.execute("SELECT 1 FROM stripe_test_attempts WHERE transaction_id=?",(tid,)).fetchone():
                    raise HTTPException(409,"Stripe test attempt exists; provider reconciliation required")
            c.execute("UPDATE pilot_transactions SET state='CANCELLED',cancel_reason=? WHERE transaction_id=?",(reason,tid))
            event(c,tid,"TRANSACTION_CANCELLED",{"reason":reason})
            return get(c,tid)

    return router

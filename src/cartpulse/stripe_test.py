"""Opt-in Stripe test PaymentIntents. No terminal processing, live charge or gate authority."""
from contextlib import closing
from datetime import datetime, timezone
import hashlib
import os
import re
import httpx
from fastapi import APIRouter, Header, HTTPException
from .transactions import authorize, schema as transaction_schema, get, now, event

BASE="https://api.stripe.com/v1"
VERSION="2026-11-18.endive"
STATES={"requires_payment_method","requires_confirmation","requires_action","processing","requires_capture","canceled","succeeded"}

def test_key():
    key=os.getenv("CARTPULSE_STRIPE_TEST_KEY","")
    if os.getenv("CARTPULSE_ENABLE_STRIPE_TEST")!="1" or not key.startswith(("sk_test_","rk_test_")):
        raise HTTPException(503,"Stripe test mode disabled or missing test key")
    return key

def request_stripe(key,method,path,**kwargs):
    if not key.startswith(("sk_test_","rk_test_")):
        raise HTTPException(503,"Test key required")
    try:
        with httpx.Client(timeout=10,follow_redirects=False,trust_env=False) as client:
            response=client.request(method,BASE+path,auth=(key,""),headers={"Stripe-Version":VERSION,**kwargs.pop("headers",{})},**kwargs)
            response.raise_for_status()
            return response.json()
    except (httpx.HTTPError,ValueError):
        # Never disclose provider error bodies or secrets.
        raise HTTPException(502,"Stripe test request failed; reconcile or retry safely")

def validate(data,tid,amount,expected_id=None):
    if not isinstance(data,dict):
        raise HTTPException(502,"Invalid provider response")
    pid=data.get("id")
    meta=data.get("metadata")
    status=data.get("status")
    if (data.get("object")!="payment_intent" or data.get("livemode") is not False
        or not isinstance(pid,str) or not re.fullmatch(r"pi_[A-Za-z0-9]+",pid)
        or (expected_id is not None and pid!=expected_id)
        or data.get("amount")!=amount or data.get("currency")!="eur"
        or not isinstance(meta,dict) or meta.get("cartpulse_transaction_id")!=tid
        or not isinstance(status,str) or status not in STATES
        or (status=="succeeded" and data.get("amount_received")!=amount)):
        raise HTTPException(502,"Stripe test response mismatch")
    return pid,status

def schema(c):
    transaction_schema(c)
    c.execute("""CREATE TABLE IF NOT EXISTS stripe_test_attempts(
        transaction_id TEXT PRIMARY KEY, key_fingerprint TEXT NOT NULL,
        reserved_at TEXT NOT NULL, provider_id TEXT UNIQUE,
        provider_status TEXT,
        FOREIGN KEY(transaction_id) REFERENCES pilot_transactions(transaction_id))""")

def public(tid,pid,status):
    return {"transaction_id":tid,"provider":"stripe","test_mode":True,"provider_id":pid,
            "provider_status":status,"test_payment_succeeded":status=="succeeded",
            "payment_authorized":False,"gate_open":False,"fiscal_receipt":False}

def build_stripe_router(connection):
    router=APIRouter(prefix="/api/transactions",tags=["Stripe test only"])

    @router.post("/{tid}/stripe-test")
    def create(tid:str,x_operator_token:str|None=Header(default=None)):
        authorize(x_operator_token)
        key=test_key()
        fingerprint=hashlib.sha256(key.encode()).hexdigest()
        with closing(connection()) as c,c:
            schema(c)
            c.execute("BEGIN IMMEDIATE")
            tx=get(c,tid)
            if tx["state"]!="PAYMENT_UNAVAILABLE" or tx["source"]!="synthetic":
                raise HTTPException(409,"Only open synthetic transactions permitted")
            amount=tx["total_cents"]
            if not 50<=amount<=99999999:
                raise HTTPException(409,"Amount outside pilot test bounds")
            row=c.execute("SELECT key_fingerprint,reserved_at,provider_id,provider_status FROM stripe_test_attempts WHERE transaction_id=?",(tid,)).fetchone()
            if row:
                if row[0]!=fingerprint:
                    raise HTTPException(409,"Test key changed; manual reconciliation required")
                if row[2]:
                    return public(tid,row[2],row[3])
                age=(datetime.now(timezone.utc)-datetime.fromisoformat(row[1])).total_seconds()
                if not 0<=age<20*3600:
                    raise HTTPException(409,"Retry window expired; manual reconciliation required")
            else:
                c.execute("INSERT INTO stripe_test_attempts VALUES(?,?,?,NULL,NULL)",(tid,fingerprint,now()))
                event(c,tid,"STRIPE_TEST_RESERVED",{})
        # Reservation is committed before the provider call. Retries reuse one key.
        data=request_stripe(key,"POST","/payment_intents",
            data={"amount":str(amount),"currency":"eur","payment_method_types[]":"card_present",
                  "capture_method":"automatic","metadata[cartpulse_transaction_id]":tid},
            headers={"Idempotency-Key":"cartpulse-test-"+tid})
        pid,status=validate(data,tid,amount)
        with closing(connection()) as c,c:
            schema(c)
            c.execute("BEGIN IMMEDIATE")
            old=c.execute("SELECT provider_id,provider_status FROM stripe_test_attempts WHERE transaction_id=?",(tid,)).fetchone()
            if old[0]:
                if old[0]!=pid: raise HTTPException(409,"Provider ID conflict")
                return public(tid,old[0],old[1])
            c.execute("UPDATE stripe_test_attempts SET provider_id=?,provider_status=? WHERE transaction_id=?",(pid,status,tid))
            event(c,tid,"STRIPE_TEST_CREATED",{"provider_id":pid,"status":status})
        return public(tid,pid,status)

    @router.get("/{tid}/stripe-test")
    def refresh(tid:str,x_operator_token:str|None=Header(default=None)):
        authorize(x_operator_token)
        key=test_key()
        with closing(connection()) as c,c:
            schema(c)
            tx=get(c,tid)
            row=c.execute("SELECT key_fingerprint,provider_id FROM stripe_test_attempts WHERE transaction_id=?",(tid,)).fetchone()
            if not row or not row[1]:
                raise HTTPException(409,"No resolved test intent")
            if row[0]!=hashlib.sha256(key.encode()).hexdigest():
                raise HTTPException(409,"Test key changed; manual reconciliation required")
        data=request_stripe(key,"GET","/payment_intents/"+row[1])
        pid,status=validate(data,tid,tx["total_cents"],row[1])
        # Return a fresh observation, without changing financial transaction state.
        return public(tid,pid,status)
    return router

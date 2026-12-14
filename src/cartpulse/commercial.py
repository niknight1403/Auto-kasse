"""Local pilot enrollment only; no subscriptions, charges or production authorization."""
from contextlib import closing
from datetime import datetime, timezone, timedelta
from hmac import compare_digest
import json
import os
from typing import Literal
from fastapi import APIRouter, Header, HTTPException
from pydantic import Field
from .models import Strict
from .enterprise import Identifier, authorize_store

PLANS={
    "STARTER":{"monthly_price_cents":4900,"features":["pilot_checkout","test_receipts"]},
    "PROFESSIONAL":{"monthly_price_cents":12900,"features":["pilot_checkout","test_receipts","retail_planning"]},
    "ENTERPRISE":{"monthly_price_cents":29900,"features":["pilot_checkout","test_receipts","retail_planning","erp_snapshots"]}
}

class Enrollment(Strict):
    request_id: Identifier
    plan: Literal["STARTER","PROFESSIONAL","ENTERPRISE"]
    pilot_days: int=Field(default=30,strict=True,ge=1,le=90)

def admin_auth(token):
    expected=os.getenv("CARTPULSE_COMMERCIAL_ADMIN_TOKEN","")
    if len(expected)<32:
        raise HTTPException(503,"Commercial admin not configured")
    if not token or not compare_digest(token.encode(),expected.encode()):
        raise HTTPException(401,"Commercial admin required")

def schema(c):
    c.execute("""CREATE TABLE IF NOT EXISTS pilot_enrollments(
        store_id TEXT PRIMARY KEY, request_id TEXT UNIQUE NOT NULL,
        plan TEXT NOT NULL, pilot_days INTEGER NOT NULL,
        created_at TEXT NOT NULL, expires_at TEXT NOT NULL,
        revoked_at TEXT)""")

def public(row):
    store,request,plan,days,created,expires,revoked=row
    status="REVOKED" if revoked else "EXPIRED" if datetime.now(timezone.utc)>=datetime.fromisoformat(expires) else "ACTIVE_PILOT"
    return dict(store_id=store,request_id=request,plan=plan,pilot_days=days,
        created_at=created,expires_at=expires,revoked_at=revoked,status=status,
        planned_features=PLANS[plan]["features"],pilot_only=True,
        subscription_active=False,billed_cents=0,production_authorized=False,
        entitlement_enforced_systemwide=False)

def lookup(c,store):
    return c.execute("SELECT store_id,request_id,plan,pilot_days,created_at,expires_at,revoked_at FROM pilot_enrollments WHERE store_id=?",(store,)).fetchone()

def build_commercial_router(connection):
    router=APIRouter(prefix="/api/commercial",tags=["commercial pilot"])
    @router.get("/plans")
    def plans():
        return {"currency":"EUR","price_hypotheses_only":True,"purchasable":False,"plans":[{"id":key,**value} for key,value in PLANS.items()]}
    @router.post("/admin/stores/{store_id}/enrollment")
    def enroll(store_id:Identifier,body:Enrollment,x_commercial_admin_token:str|None=Header(default=None)):
        admin_auth(x_commercial_admin_token)
        try:
            stores=json.loads(os.getenv("CARTPULSE_STORE_TOKENS","{}"))
        except ValueError:
            raise HTTPException(503,"Store credentials not configured")
        if not isinstance(stores,dict) or any(not isinstance(v,str) or len(v)<32 for v in stores.values()) or len(set(stores.values()))!=len(stores):
            raise HTTPException(503,"Invalid store configuration")
        if store_id not in stores:
            raise HTTPException(409,"Provision store credential first")
        if any(compare_digest(v.encode(),x_commercial_admin_token.encode()) for v in stores.values()):
            raise HTTPException(503,"Admin and store credentials must differ")
        with closing(connection()) as c,c:
            schema(c)
            c.execute("BEGIN IMMEDIATE")
            old=lookup(c,store_id)
            if old:
                if old[1:4]!=(body.request_id,body.plan,body.pilot_days):
                    raise HTTPException(409,"Existing enrollment; renewal not implemented")
                return public(old)
            if c.execute("SELECT 1 FROM pilot_enrollments WHERE request_id=?",(body.request_id,)).fetchone():
                raise HTTPException(409,"Request ID already used")
            created=datetime.now(timezone.utc)
            c.execute("INSERT INTO pilot_enrollments VALUES(?,?,?,?,?,?,NULL)",(store_id,body.request_id,body.plan,body.pilot_days,created.isoformat(),(created+timedelta(days=body.pilot_days)).isoformat()))
            return public(lookup(c,store_id))
    @router.get("/stores/{store_id}/enrollment")
    def status(store_id:Identifier,x_store_token:str|None=Header(default=None)):
        authorize_store(store_id,x_store_token)
        with closing(connection()) as c,c:
            schema(c)
            row=lookup(c,store_id)
        if row is None: raise HTTPException(404,"Enrollment not found")
        return public(row)
    @router.post("/admin/stores/{store_id}/revoke")
    def revoke(store_id:Identifier,x_commercial_admin_token:str|None=Header(default=None)):
        admin_auth(x_commercial_admin_token)
        with closing(connection()) as c,c:
            schema(c)
            c.execute("BEGIN IMMEDIATE")
            row=lookup(c,store_id)
            if row is None: raise HTTPException(404,"Enrollment not found")
            if row[6] is None:
                c.execute("UPDATE pilot_enrollments SET revoked_at=? WHERE store_id=?",(datetime.now(timezone.utc).isoformat(),store_id))
            return public(lookup(c,store_id))
    return router

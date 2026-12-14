"""Local ERP interchange, isolated by store credential. No external orders."""
from contextlib import closing
from datetime import date
from hmac import compare_digest
import hashlib
import json
import os
from typing import Annotated, Literal
from fastapi import APIRouter, Header, HTTPException
from pydantic import Field, model_validator
from .models import Strict
from .intelligence import DailyDemand, InventoryPlan, calculate
from .transactions import now

Identifier=Annotated[str,Field(min_length=1,max_length=80,pattern=r"^[A-Za-z0-9_.-]+$")]
Units=Annotated[int,Field(strict=True,ge=0,le=10_000_000)]

class Supplier(Strict):
    supplier_id: Identifier
    name: str=Field(min_length=1,max_length=160)
    lead_days: int=Field(strict=True,ge=1,le=90)

class StockItem(Strict):
    sku_id: Identifier
    supplier_id: Identifier
    on_hand: Units
    reserved: Units
    incoming_within_lead_time: Units
    pack_size: int=Field(strict=True,ge=1,le=10000)
    history: list[DailyDemand]=Field(min_length=14,max_length=180)

class Snapshot(Strict):
    revision: int=Field(strict=True,ge=1,le=2147483647)
    as_of: date
    source: Literal["merchant_supplied_unverified","scenario"]
    suppliers: list[Supplier]=Field(min_length=1,max_length=500)
    items: list[StockItem]=Field(min_length=1,max_length=500)

    @model_validator(mode="after")
    def validate_references(self):
        suppliers={s.supplier_id:s for s in self.suppliers}
        if len(suppliers)!=len(self.suppliers) or len({i.sku_id for i in self.items})!=len(self.items):
            raise ValueError("Duplicate supplier or SKU")
        for item in self.items:
            if item.supplier_id not in suppliers:
                raise ValueError("Unknown supplier reference")
            to_plan(self,item,suppliers[item.supplier_id],2,1)
        return self

class PlanningOptions(Strict):
    review_days: int=Field(default=2,strict=True,ge=1,le=30)
    safety_days: int=Field(default=1,strict=True,ge=0,le=30)

def to_plan(snapshot,item,supplier,review,safety):
    return InventoryPlan(request_id="erp-planning",sku_id=item.sku_id,source=snapshot.source,as_of=snapshot.as_of,on_hand=item.on_hand,reserved=item.reserved,incoming_within_lead_time=item.incoming_within_lead_time,lead_days=supplier.lead_days,review_days=review,safety_days=safety,pack_size=item.pack_size,history=item.history)

def authorize_store(store_id,token):
    try:
        keys=json.loads(os.getenv("CARTPULSE_STORE_TOKENS","{}"))
        if not isinstance(keys,dict) or any(not isinstance(k,str) or not isinstance(v,str) or len(v)<32 for k,v in keys.items()) or len(set(keys.values()))!=len(keys):
            raise ValueError("Invalid store configuration")
    except (ValueError,TypeError):
        raise HTTPException(503,"Store access not configured")
    if not keys:
        raise HTTPException(503,"Store access not configured")
    expected=keys.get(store_id)
    if not expected or not token or not compare_digest(token.encode(),expected.encode()):
        raise HTTPException(401,"Store authorization required")

def schema(c):
    c.execute("""CREATE TABLE IF NOT EXISTS erp_snapshots(
        store_id TEXT NOT NULL, revision INTEGER NOT NULL,
        as_of TEXT NOT NULL, digest TEXT NOT NULL,
        created_at TEXT NOT NULL, payload TEXT NOT NULL,
        PRIMARY KEY(store_id,revision))""")

def public(store_id,row):
    return {"store_id":store_id,"revision":row[0],"input_sha256":row[1],
            "imported_at":row[2],"snapshot":json.loads(row[3]),
            "input_verified":False,"pilot_only":True,"order_placed":False}

def latest(c,store_id):
    return c.execute("SELECT revision,digest,created_at,payload FROM erp_snapshots WHERE store_id=? ORDER BY revision DESC LIMIT 1",(store_id,)).fetchone()

def build_enterprise_router(connection):
    router=APIRouter(prefix="/api/enterprise/stores",tags=["local ERP interchange"])

    @router.put("/{store_id}/snapshot")
    def ingest(store_id:Identifier,body:Snapshot,x_store_token:str|None=Header(default=None)):
        authorize_store(store_id,x_store_token)
        if body.as_of>date.today(): raise HTTPException(422,"Future snapshot date")
        canonical=json.dumps(body.model_dump(mode="json"),sort_keys=True,separators=(",",":"),ensure_ascii=False)
        digest=hashlib.sha256(canonical.encode()).hexdigest()
        with closing(connection()) as c,c:
            schema(c)
            c.execute("BEGIN IMMEDIATE")
            existing=c.execute("SELECT revision,digest,created_at,payload FROM erp_snapshots WHERE store_id=? AND revision=?",(store_id,body.revision)).fetchone()
            if existing:
                if existing[1]!=digest: raise HTTPException(409,"Revision already used with different data")
                return public(store_id,existing)
            old=latest(c,store_id)
            if body.revision!=(old[0]+1 if old else 1):
                raise HTTPException(409,"Revision must be consecutive")
            if old and body.as_of.isoformat()<json.loads(old[3])["as_of"]:
                raise HTTPException(409,"Snapshot date cannot regress")
            stamp=now()
            c.execute("INSERT INTO erp_snapshots VALUES(?,?,?,?,?,?)",(store_id,body.revision,body.as_of.isoformat(),digest,stamp,canonical))
            return public(store_id,(body.revision,digest,stamp,canonical))

    @router.get("/{store_id}/snapshot")
    def export_latest(store_id:Identifier,x_store_token:str|None=Header(default=None)):
        authorize_store(store_id,x_store_token)
        with closing(connection()) as c,c:
            schema(c)
            row=latest(c,store_id)
        if row is None: raise HTTPException(404,"No snapshot")
        return public(store_id,row)

    @router.get("/{store_id}/snapshot/{revision}")
    def export_revision(store_id:Identifier,revision:int,x_store_token:str|None=Header(default=None)):
        authorize_store(store_id,x_store_token)
        with closing(connection()) as c,c:
            schema(c)
            row=c.execute("SELECT revision,digest,created_at,payload FROM erp_snapshots WHERE store_id=? AND revision=?",(store_id,revision)).fetchone()
        if row is None: raise HTTPException(404,"Snapshot not found")
        return public(store_id,row)

    @router.post("/{store_id}/planning/{sku_id}")
    def plan(store_id:Identifier,sku_id:Identifier,body:PlanningOptions,x_store_token:str|None=Header(default=None)):
        data=export_latest(store_id,x_store_token)
        snapshot=Snapshot.model_validate(data["snapshot"])
        item=next((i for i in snapshot.items if i.sku_id==sku_id),None)
        if item is None: raise HTTPException(404,"SKU not found in store snapshot")
        supplier=next(s for s in snapshot.suppliers if s.supplier_id==item.supplier_id)
        result=calculate(to_plan(snapshot,item,supplier,body.review_days,body.safety_days))
        return {**result,"store_id":store_id,"revision":snapshot.revision,"snapshot_sha256":data["input_sha256"],"supplier_id":supplier.supplier_id}
    return router

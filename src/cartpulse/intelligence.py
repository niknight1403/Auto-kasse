"""Retail planning based only on explicitly supplied daily demand and stock data.

No pilot pass is treated as a sale. No automatic purchase or inventory mutation.
"""
from contextlib import closing
from datetime import date, timedelta
from decimal import Decimal, ROUND_CEILING
import hashlib
import json
from typing import Annotated, Literal
from uuid import uuid4
from fastapi import APIRouter, Header, HTTPException
from pydantic import Field, model_validator
from .models import Strict
from .transactions import authorize, now

class DailyDemand(Strict):
    day: date
    units: int = Field(strict=True,ge=0,le=1_000_000)

class InventoryPlan(Strict):
    request_id: str = Field(min_length=1,max_length=80,pattern=r"^[A-Za-z0-9_.-]+$")
    sku_id: str = Field(min_length=1,max_length=80,pattern=r"^[A-Za-z0-9_.-]+$")
    source: Literal["merchant_supplied_unverified","scenario"]
    as_of: date
    on_hand: int = Field(strict=True,ge=0,le=10_000_000)
    reserved: int = Field(strict=True,ge=0,le=10_000_000)
    incoming_within_lead_time: int = Field(strict=True,ge=0,le=10_000_000)
    lead_days: int = Field(strict=True,ge=1,le=90)
    review_days: int = Field(strict=True,ge=1,le=30)
    safety_days: int = Field(strict=True,ge=0,le=30)
    pack_size: int = Field(strict=True,ge=1,le=10000)
    history: list[DailyDemand] = Field(min_length=14,max_length=180)

    @model_validator(mode="after")
    def contiguous(self):
        if self.history[-1].day!=self.as_of:
            raise ValueError("History must end at inventory snapshot date")
        for a,b in zip(self.history,self.history[1:]):
            if b.day-a.day!=timedelta(days=1):
                raise ValueError("History must have exactly one record per consecutive calendar day")
        return self

def ceil(value):
    return int(value.to_integral_value(rounding=ROUND_CEILING))

def mean(values):
    return Decimal(sum(values))/len(values)

def calculate(plan:InventoryPlan):
    values=[x.units for x in plan.history]
    # Holdout is the final seven days, unseen by the historical baseline.
    training=values[:-7]
    holdout=values[-7:]
    baseline=mean(training[-28:])
    mae=sum(abs(Decimal(v)-baseline) for v in holdout)/7
    forecast=mean(values[-28:])
    lead_need=ceil(forecast*plan.lead_days)
    target=ceil(forecast*(plan.lead_days+plan.review_days+plan.safety_days))
    position=plan.on_hand-plan.reserved+plan.incoming_within_lead_time
    shortage=max(0,target-position)
    recommended=((shortage+plan.pack_size-1)//plan.pack_size)*plan.pack_size
    return dict(sku_id=plan.sku_id,source=plan.source,as_of=plan.as_of.isoformat(),
        method="trailing_mean_max_28_days",history_days=len(values),holdout_days=7,
        holdout_mae_units=float(round(mae,4)),forecast_daily_units=float(round(forecast,4)),
        forecast_next_7_days_units=ceil(forecast*7),lead_time_demand_units=lead_need,
        inventory_position_units=position,target_stock_units=target,
        projected_lead_time_shortfall_units=max(0,lead_need-position),
        recommended_order_units=recommended,pack_size=plan.pack_size,
        stale_at_calculation=(date.today()-plan.as_of).days>1,
        requires_merchant_review=True,order_placed=False,actual_revenue=None,
        input_verified=False,pilot_only=True)

def schema(c):
    c.execute("""CREATE TABLE IF NOT EXISTS retail_plans(
        plan_id TEXT PRIMARY KEY, request_id TEXT NOT NULL UNIQUE,
        sku_id TEXT NOT NULL, digest TEXT NOT NULL,
        created_at TEXT NOT NULL, input_json TEXT NOT NULL,
        result_json TEXT NOT NULL)""")

def build_intelligence_router(connection):
    router=APIRouter(prefix="/api/intelligence",tags=["retail planning"])
    @router.post("/plans")
    def create(body:InventoryPlan,x_operator_token:str|None=Header(default=None)):
        authorize(x_operator_token)
        if body.as_of>date.today(): raise HTTPException(422,"Future snapshot date")
        canonical=json.dumps(body.model_dump(mode="json"),sort_keys=True,separators=(",",":"))
        digest=hashlib.sha256(canonical.encode()).hexdigest()
        with closing(connection()) as c,c:
            schema(c)
            c.execute("BEGIN IMMEDIATE")
            old=c.execute("SELECT digest,result_json FROM retail_plans WHERE request_id=?",(body.request_id,)).fetchone()
            if old:
                if old[0]!=digest: raise HTTPException(409,"Request ID reused with different input")
                return json.loads(old[1])
            result=calculate(body)
            result.update(plan_id=str(uuid4()),created_at=now(),input_sha256=digest)
            c.execute("INSERT INTO retail_plans VALUES(?,?,?,?,?,?,?)",(result["plan_id"],body.request_id,body.sku_id,digest,result["created_at"],canonical,json.dumps(result)))
            return result
    @router.get("/plans/{plan_id}")
    def detail(plan_id:str,x_operator_token:str|None=Header(default=None)):
        authorize(x_operator_token)
        with closing(connection()) as c,c:
            schema(c)
            row=c.execute("SELECT input_json,result_json FROM retail_plans WHERE plan_id=?",(plan_id,)).fetchone()
        if row is None: raise HTTPException(404,"Plan not found")
        return {"input":json.loads(row[0]),"result":json.loads(row[1])}
    @router.get("/plans")
    def recent(x_operator_token:str|None=Header(default=None)):
        authorize(x_operator_token)
        with closing(connection()) as c,c:
            schema(c)
            rows=c.execute("SELECT result_json FROM retail_plans ORDER BY rowid DESC LIMIT 100").fetchall()
        return {"plans":[json.loads(r[0]) for r in rows],"pilot_only":True}
    return router

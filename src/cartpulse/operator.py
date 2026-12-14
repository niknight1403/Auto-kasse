"""Local pilot operator review; never payment or physical gate authority."""
from contextlib import closing
from datetime import datetime, timezone
from hmac import compare_digest
import os
from typing import Literal
from fastapi import APIRouter, Header, HTTPException
from pydantic import Field
from .models import Strict

class Review(Strict):
    decision: Literal["REVIEWED", "REJECTED"]
    note: str = Field(min_length=1,max_length=500)

def build_router(connection):
    router=APIRouter(prefix="/api/operator",tags=["pilot operator"])
    def authorize(token):
        expected=os.getenv("CARTPULSE_OPERATOR_TOKEN","")
        if len(expected)<32:
            raise HTTPException(503,"Operator mode not configured")
        if not token or not compare_digest(token.encode(),expected.encode()):
            raise HTTPException(401,"Operator authorization required")
    def schema(c):
        c.execute("""CREATE TABLE IF NOT EXISTS operator_reviews (
            pass_id TEXT PRIMARY KEY, decision TEXT NOT NULL,
            note TEXT NOT NULL, reviewed_at TEXT NOT NULL,
            FOREIGN KEY(pass_id) REFERENCES passes(pass_id))""")
    @router.get("/queue")
    def queue(x_operator_token:str|None=Header(default=None)):
        authorize(x_operator_token)
        with closing(connection()) as c, c:
            schema(c)
            rows=c.execute("""SELECT p.pass_id,p.source,p.status,p.total
                FROM passes p LEFT JOIN operator_reviews r ON p.pass_id=r.pass_id
                WHERE p.status IN ('TARGETED_ITEM_CHECK','OPERATOR_ASSIST')
                AND r.pass_id IS NULL ORDER BY p.rowid DESC LIMIT 100""").fetchall()
        return {"pilot_only":True,"queue":[dict(pass_id=i,source=s,status=t,illustrative_total_cents=v) for i,s,t,v in rows]}
    @router.post("/review/{pass_id}")
    def review(pass_id:str,body:Review,x_operator_token:str|None=Header(default=None)):
        authorize(x_operator_token)
        note=body.note.strip()
        if not note: raise HTTPException(422,"Review note required")
        with closing(connection()) as c, c:
            schema(c)
            c.execute("BEGIN IMMEDIATE")
            row=c.execute("SELECT status FROM passes WHERE pass_id=?",(pass_id,)).fetchone()
            if row is None: raise HTTPException(404,"Pass not found")
            if row[0] not in ("TARGETED_ITEM_CHECK","OPERATOR_ASSIST"): raise HTTPException(409,"Pass has no review requirement")
            old=c.execute("SELECT decision,note,reviewed_at FROM operator_reviews WHERE pass_id=?",(pass_id,)).fetchone()
            if old:
                if old[:2]!=(body.decision,note): raise HTTPException(409,"Review already recorded")
                at=old[2]
            else:
                at=datetime.now(timezone.utc).isoformat()
                c.execute("INSERT INTO operator_reviews VALUES (?,?,?,?)",(pass_id,body.decision,note,at))
        return dict(pass_id=pass_id,decision=body.decision,note=note,reviewed_at=at,pilot_only=True,payment_authorized=False,gate_open=False)
    return router

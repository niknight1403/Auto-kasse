"""Local development control plane. No code execution inside the checkout API."""
from contextlib import closing
from datetime import datetime,timezone
import json
import os
import secrets
import time
from hmac import compare_digest
from uuid import uuid4
from fastapi import APIRouter,Header,HTTPException
from pydantic import Field
from typing import Literal
from .models import Strict
from .swarm_memory import objective,recall
from . import swarm_runtime as runtime

ROLES=("MasterAgent","Architect","VisionAI","Hardware","Android","Backend","Payment","Security","Quality","Release")
LEASE_SECONDS=240
MAX_ATTEMPTS=3

def auth(token):
    expected=os.getenv("CARTPULSE_SWARM_TOKEN","")
    if len(expected)<32 or expected==os.getenv("CARTPULSE_OPERATOR_TOKEN",""):
        raise HTTPException(503,"Separate development token required")
    if not token or not compare_digest(token.encode(),expected.encode()):
        raise HTTPException(401,"Development authorization required")

def worker_auth(token):
    expected=os.getenv("CARTPULSE_SWARM_WORKER_TOKEN","")
    if len(expected)<32 or expected in (os.getenv("CARTPULSE_SWARM_TOKEN",""),os.getenv("CARTPULSE_OPERATOR_TOKEN","")):
        raise HTTPException(503,"Separate worker token required")
    if not token or not compare_digest(token.encode(),expected.encode()):
        raise HTTPException(401,"Worker authorization required")

class Start(Strict):
    goal:str=Field(min_length=10,max_length=4000)
    sprint_limit:int=Field(default=100,ge=1,le=100)
    repair:bool=True
    auto_merge:bool=True
    pilot_release:bool=True

class Lease(Strict):
    run_id:str=Field(min_length=36,max_length=36)
    sprint:int=Field(ge=1,le=100)
    lease:str=Field(min_length=32,max_length=128)

class Result(Lease):
    outcome:Literal["PROPOSAL_READY","MERGED","BLOCKED"]
    evidence:dict
    message:str=Field(min_length=1,max_length=1000)

class Progress(Lease):
    evidence:dict

def schema(c):
    runtime.schema(c)
    c.execute("""CREATE TABLE IF NOT EXISTS swarm_runs(
      id TEXT PRIMARY KEY,goal TEXT NOT NULL,settings TEXT NOT NULL,state TEXT NOT NULL,
      created_at TEXT NOT NULL)""")
    c.execute("""CREATE TABLE IF NOT EXISTS swarm_sprints(
      run_id TEXT NOT NULL,number INTEGER NOT NULL,role TEXT NOT NULL,state TEXT NOT NULL,
      attempts INTEGER NOT NULL DEFAULT 0,lease TEXT,expires REAL,evidence TEXT,message TEXT,
      PRIMARY KEY(run_id,number),FOREIGN KEY(run_id) REFERENCES swarm_runs(id))""")

def detail(c,rid):
    row=c.execute("SELECT id,goal,settings,state,created_at FROM swarm_runs WHERE id=?",(rid,)).fetchone()
    if row is None: raise HTTPException(404,"Development run not found")
    tasks=[dict(number=n,role=r,state=s,attempts=a,evidence=json.loads(e) if e else None,message=m,objective=objective(n,r))
        for n,r,s,a,e,m in c.execute("SELECT number,role,state,attempts,evidence,message FROM swarm_sprints WHERE run_id=? ORDER BY number",(rid,))]
    return dict(id=row[0],goal=row[1],settings=json.loads(row[2]),state=row[3],created_at=row[4],roles=list(ROLES),
        sprints=tasks,proposals_ready=sum(t["state"]=="PROPOSAL_READY" for t in tasks),
        verified_sprints=sum(t["state"]=="MERGED" for t in tasks),
        auto_merge_available=bool(os.getenv("CARTPULSE_SWARM_PUBLISH_ENABLED")=="1"),
        safe_code_publish_configured=os.getenv("CARTPULSE_SWARM_PUBLISH_ENABLED")=="1" and os.getenv("CARTPULSE_SWARM_CODE_PUBLISH_ENABLED")=="1",
        pilot_release_available=False,mode="local_worker_with_scoped_reviewed_publication")

def expire(c):
    # Interrupted workers must not silently resume or report success after losing a lease.
    expired=c.execute("SELECT DISTINCT run_id FROM swarm_sprints WHERE state='RUNNING' AND expires<=?",(time.time(),)).fetchall()
    for (rid,) in expired:
        c.execute("UPDATE swarm_sprints SET state='BLOCKED',lease=NULL,expires=NULL,message='Worker lease expired' WHERE run_id=? AND state='RUNNING'",(rid,))
        c.execute("UPDATE swarm_runs SET state='PAUSED' WHERE id=? AND state='RUNNING'",(rid,))

def current(c,body):
    expire(c)
    row=c.execute("""SELECT r.state,s.state,s.lease FROM swarm_runs r JOIN swarm_sprints s ON r.id=s.run_id
        WHERE r.id=? AND s.number=?""",(body.run_id,body.sprint)).fetchone()
    if not row or row[0]!="RUNNING" or row[1]!="RUNNING" or row[2]!=body.lease:
        raise HTTPException(409,"Worker lease revoked or expired")

def build_swarm_router(connection):
    router=APIRouter(prefix="/api/swarm",tags=["local development swarm"])
    @router.get("/runtime")
    def runtime_status(x_swarm_token:str|None=Header(default=None)):
        auth(x_swarm_token)
        with closing(connection()) as c,c:
            schema(c)
            return runtime.status(c)

    @router.post("/worker/heartbeat")
    def heartbeat(body:runtime.RuntimeReport,x_swarm_worker_token:str|None=Header(default=None)):
        worker_auth(x_swarm_worker_token)
        ready=body.model_installed and body.sandbox_image_id is not None
        if (body.phase=="BLOCKED")!= (not ready) or body.reason!=("NONE" if ready else "MODEL_UNAVAILABLE" if not body.model_installed else "SANDBOX_UNAVAILABLE"):
            raise HTTPException(422,"Inconsistent runtime readiness")
        with closing(connection()) as c,c:
            schema(c);c.execute("BEGIN IMMEDIATE");runtime.record(c,body)
            return {"accepted":True}

    @router.post("/runs")
    def start(body:Start,x_swarm_token:str|None=Header(default=None)):
        auth(x_swarm_token)
        if not body.goal.strip(): raise HTTPException(422,"Goal required")
        with closing(connection()) as c,c:
            schema(c);c.execute("BEGIN IMMEDIATE");expire(c)
            if c.execute("SELECT 1 FROM swarm_runs WHERE state IN ('RUNNING','PAUSED')").fetchone():
                raise HTTPException(409,"Stop or finish existing development run first")
            rid=str(uuid4())
            c.execute("INSERT INTO swarm_runs VALUES(?,?,?,?,?)",(rid,body.goal.strip(),json.dumps(body.model_dump(exclude={"goal"})),"RUNNING",datetime.now(timezone.utc).isoformat()))
            c.executemany("INSERT INTO swarm_sprints(run_id,number,role,state) VALUES(?,?,?,'QUEUED')",
                [(rid,n,ROLES[(n-1)%len(ROLES)]) for n in range(1,body.sprint_limit+1)])
            return detail(c,rid)

    @router.get("/runs/latest")
    def latest(x_swarm_token:str|None=Header(default=None)):
        auth(x_swarm_token)
        with closing(connection()) as c,c:
            schema(c);c.execute("BEGIN IMMEDIATE");expire(c)
            row=c.execute("SELECT id FROM swarm_runs ORDER BY created_at DESC LIMIT 1").fetchone()
            return detail(c,row[0]) if row else None

    @router.get("/runs/{rid}/memory")
    def memory(rid:str,x_swarm_token:str|None=Header(default=None)):
        auth(x_swarm_token)
        with closing(connection()) as c,c:
            schema(c)
            if not c.execute("SELECT 1 FROM swarm_runs WHERE id=?",(rid,)).fetchone():
                raise HTTPException(404,"Development run not found")
            return {"repository":"niknight1403/Auto-kasse","entries":recall(c,rid,101),
                "scope":"local_recorded_evidence","cross_repository":False}

    @router.post("/runs/{rid}/{action}")
    def control(rid:str,action:Literal["pause","resume","stop"],x_swarm_token:str|None=Header(default=None)):
        auth(x_swarm_token)
        with closing(connection()) as c,c:
            schema(c);c.execute("BEGIN IMMEDIATE");expire(c)
            old=detail(c,rid)
            if action=="stop" and old["state"] in ("RUNNING","PAUSED"):
                c.execute("UPDATE swarm_runs SET state='STOPPED' WHERE id=?",(rid,))
                c.execute("UPDATE swarm_sprints SET state='CANCELLED',lease=NULL,expires=NULL WHERE run_id=? AND state IN ('QUEUED','RUNNING','BLOCKED')",(rid,))
            elif action=="pause" and old["state"]=="RUNNING":
                c.execute("UPDATE swarm_runs SET state='PAUSED' WHERE id=?",(rid,))
                c.execute("UPDATE swarm_sprints SET state='BLOCKED',lease=NULL,expires=NULL,message='Paused by operator' WHERE run_id=? AND state='RUNNING'",(rid,))
            elif action=="resume" and old["state"]=="PAUSED":
                if c.execute("SELECT 1 FROM swarm_sprints WHERE run_id=? AND state='BLOCKED' AND attempts>=?",(rid,MAX_ATTEMPTS)).fetchone():
                    raise HTTPException(409,"Retry budget exhausted; stop and inspect evidence")
                for (raw,) in c.execute("SELECT evidence FROM swarm_sprints WHERE run_id=? AND state='BLOCKED'",(rid,)):
                    if raw and json.loads(raw).get("publication"):
                        raise HTTPException(409,"Pending publication requires independent reconciliation; stop and inspect PR")
                c.execute("UPDATE swarm_sprints SET state='QUEUED' WHERE run_id=? AND state='BLOCKED'",(rid,))
                c.execute("UPDATE swarm_runs SET state='RUNNING' WHERE id=?",(rid,))
            else: raise HTTPException(409,"Invalid state transition")
            return detail(c,rid)

    @router.post("/worker/claim")
    def claim(x_swarm_worker_token:str|None=Header(default=None)):
        worker_auth(x_swarm_worker_token)
        with closing(connection()) as c,c:
            schema(c);c.execute("BEGIN IMMEDIATE");expire(c)
            row=c.execute("SELECT id,goal,settings FROM swarm_runs WHERE state='RUNNING'").fetchone()
            if not row: return None
            rid,goal,settings=row
            if c.execute("SELECT 1 FROM swarm_sprints WHERE run_id=? AND state='RUNNING'",(rid,)).fetchone(): return None
            task=c.execute("SELECT number,role,attempts FROM swarm_sprints WHERE run_id=? AND state='QUEUED' ORDER BY number LIMIT 1",(rid,)).fetchone()
            if not task: return None
            n,role,attempts=task
            lease=secrets.token_urlsafe(32)
            c.execute("UPDATE swarm_sprints SET state='RUNNING',attempts=?,lease=?,expires=? WHERE run_id=? AND number=?",(attempts+1,lease,time.time()+LEASE_SECONDS,rid,n))
            return {"run_id":rid,"sprint":n,"role":role,"lease":lease,"goal":goal,"settings":json.loads(settings),"lease_seconds":LEASE_SECONDS,"objective":objective(n,role),"memory":recall(c,rid,n)}

    @router.post("/worker/checkpoint")
    def checkpoint(body:Lease,x_swarm_worker_token:str|None=Header(default=None)):
        worker_auth(x_swarm_worker_token)
        with closing(connection()) as c,c:
            schema(c);c.execute("BEGIN IMMEDIATE");current(c,body)
            c.execute("UPDATE swarm_sprints SET expires=? WHERE run_id=? AND number=?",(time.time()+LEASE_SECONDS,body.run_id,body.sprint))
            return {"active":True}

    @router.post("/worker/progress")
    def progress(body:Progress,x_swarm_worker_token:str|None=Header(default=None)):
        worker_auth(x_swarm_worker_token)
        encoded=json.dumps(body.evidence,allow_nan=False)
        if len(encoded)>16000: raise HTTPException(422,"Evidence limit exceeded")
        with closing(connection()) as c,c:
            schema(c);c.execute("BEGIN IMMEDIATE");current(c,body)
            c.execute("UPDATE swarm_sprints SET evidence=? WHERE run_id=? AND number=?",(encoded,body.run_id,body.sprint))
            return {"accepted":True}

    @router.post("/worker/result")
    def result(body:Result,x_swarm_worker_token:str|None=Header(default=None)):
        worker_auth(x_swarm_worker_token)
        encoded=json.dumps(body.evidence,allow_nan=False)
        if len(encoded)>16000: raise HTTPException(422,"Evidence limit exceeded")
        if body.outcome in ("PROPOSAL_READY","MERGED"):
            import re
            if not re.fullmatch(r"[a-f0-9]{64}",str(body.evidence.get("proposal_sha256",""))) or not re.fullmatch(r"[a-f0-9]{40}",str(body.evidence.get("base_commit",""))):
                raise HTTPException(422,"Proposal digest and source revision required")
        if body.outcome in ("PROPOSAL_READY","MERGED"):
            local=body.evidence.get("local_checks") or {}
            runs=local.get("runs") or []
            if local.get("passed") is not True or len(runs)!=2 or [r.get("run") for r in runs]!=[1,2] or any(type(r.get("exit_code")) is not int or r["exit_code"]!=0 for r in runs):
                raise HTTPException(422,"Two successful isolated test runs required")
        if body.outcome=="MERGED":
            if "paths" in body.evidence and (not isinstance(body.evidence["paths"],list) or body.evidence["paths"]!=[body.evidence.get("path")]):
                raise HTTPException(422,"Multi-file bundles require independent review")
            p=body.evidence.get("publication") or {}
            checks=p.get("checks") or {}
            if p.get("publication_scope") not in ("documentation","reviewed_roi_refactor"):
                raise HTTPException(422,"Publication scope required")
            if p.get("publication_scope")=="reviewed_roi_refactor":
                proof=body.evidence.get("code_review") or {}
                if proof.get("policy")!="roi-integer-refactor-v1" or proof.get("symbolic_equivalence") is not True or proof.get("path")!="src/cartpulse/economics.py" or body.evidence.get("path")!=proof.get("path"):
                    raise HTTPException(422,"Independent code review evidence required")
            if p.get("merged") is not True or not re.fullmatch(r"[a-f0-9]{40}",str(p.get("merge_sha",""))) or set(checks)!={"android.yml:push","android.yml:pull_request","pilot.yml:push","pilot.yml:pull_request"} or any(type(v) is not int or v<1 for v in checks.values()) or not body.evidence.get("local_checks",{}).get("passed"):
                raise HTTPException(422,"Complete local and GitHub merge evidence required")
        with closing(connection()) as c,c:
            schema(c);c.execute("BEGIN IMMEDIATE");current(c,body)
            c.execute("UPDATE swarm_sprints SET state=?,evidence=?,message=?,lease=NULL,expires=NULL WHERE run_id=? AND number=?",
                (body.outcome,encoded,body.message,body.run_id,body.sprint))
            if body.outcome=="BLOCKED":
                c.execute("UPDATE swarm_runs SET state='PAUSED' WHERE id=?",(body.run_id,))
            elif not c.execute("SELECT 1 FROM swarm_sprints WHERE run_id=? AND state NOT IN ('PROPOSAL_READY','MERGED')",(body.run_id,)).fetchone():
                state="REVIEW_REQUIRED" if c.execute("SELECT 1 FROM swarm_sprints WHERE run_id=? AND state='PROPOSAL_READY'",(body.run_id,)).fetchone() else "MERGED"
                c.execute("UPDATE swarm_runs SET state=? WHERE id=?",(state,body.run_id))
            return {"accepted":True,"verified_sprint":body.outcome=="MERGED"}
    return router

from pathlib import Path
import hashlib
import json
import os
import sqlite3
from contextlib import closing
from typing import Literal
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse
from . import __version__
from .engine import CartPulseGateEngine
from .models import GatePassInput
from .simulator import sample
from .economics import RoiScenario, calculate_roi
from .operator import build_router
from .transactions import build_transaction_router
from .stripe_test import build_stripe_router
from .receipts import build_receipt_router
from .fiscal_audit import build_fiscal_audit_router
from .swarm import build_swarm_router
from .intelligence import build_intelligence_router
from .enterprise import build_enterprise_router
from .commercial import build_commercial_router
from .catalog_import import configured_catalog, fingerprint
from starlette.middleware.trustedhost import TrustedHostMiddleware

app=FastAPI(title="CartPulse Gate – local pilot",version=__version__)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", "[::1]"])
engine=CartPulseGateEngine(configured_catalog())
demo_engine=CartPulseGateEngine()
def connection():
    path=Path(os.getenv("CARTPULSE_DB","pilot-data/pilot.sqlite3"))
    path.parent.mkdir(parents=True,exist_ok=True)
    conn=sqlite3.connect(path,timeout=10)
    conn.execute("PRAGMA foreign_keys=ON")
    conn.execute("CREATE TABLE IF NOT EXISTS passes (pass_id TEXT PRIMARY KEY, source TEXT NOT NULL, digest TEXT NOT NULL, status TEXT NOT NULL, latency REAL NOT NULL, total INTEGER NOT NULL, result TEXT NOT NULL)")
    return conn

app.include_router(build_router(connection))
app.include_router(build_transaction_router(connection))
app.include_router(build_stripe_router(connection))
app.include_router(build_receipt_router(connection))
app.include_router(build_fiscal_audit_router(connection))
app.include_router(build_swarm_router(connection))
app.include_router(build_intelligence_router(connection))
app.include_router(build_enterprise_router(connection))
app.include_router(build_commercial_router(connection))

@app.middleware("http")
async def local_only(request:Request,call_next):
    # This pilot has no auth; bind to loopback or use the provided loopback Docker port.
    if request.headers.get("origin") not in (None,"http://localhost:8000","http://127.0.0.1:8000"):
        return JSONResponse({"detail":"Origin rejected"},status_code=403)
    response=await call_next(request)
    response.headers["Cache-Control"]="no-store"
    response.headers["X-Content-Type-Options"]="nosniff"
    response.headers["X-Frame-Options"]="DENY"
    response.headers["Referrer-Policy"]="no-referrer"
    response.headers["Permissions-Policy"]="camera=(), microphone=(), geolocation=()"
    response.headers["Content-Security-Policy"]="default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; connect-src 'self'; img-src 'self' data:; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'"
    return response

def evaluate(g,source):
    digest=hashlib.sha256(g.model_dump_json().encode()).hexdigest()
    selected=demo_engine if source=="synthetic" else engine
    result=selected.process_gate_pass(g)
    result["catalog_sha256"]=fingerprint(selected.catalog.list_all())
    result["catalog_source"]=selected.catalog.source
    with closing(connection()) as c, c:
        c.execute("INSERT OR IGNORE INTO passes VALUES (?,?,?,?,?,?,?)",(g.pass_id,source,digest,result["status"],result["processing_latency_ms"],result["grand_total_cents"],json.dumps(result)))
        row=c.execute("SELECT source,digest,result FROM passes WHERE pass_id=?",(g.pass_id,)).fetchone()
        if row[:2]!=(source,digest): raise HTTPException(409,"Pass ID already used for different input")
        return json.loads(row[2])

@app.get("/api/health")
def health():
    return {"status":"ok","mode":"local_pilot","payments":False,"physical_gate":False}
@app.get("/api/catalog")
def catalog():
    return engine.catalog.list_all()
@app.get("/api/catalog/info")
def catalog_info():
    return {"sha256":fingerprint(engine.catalog.list_all()),"items":len(engine.catalog.list_all()),"source":engine.catalog.source,"pilot_only":True}

@app.post("/api/gate-pass")
def gate(g:GatePassInput):
    return evaluate(g,"submitted_unverified")
@app.post("/api/simulate/{scenario}")
def simulate(scenario:Literal["normal","weight","confidence","unknown"]):
    return evaluate(sample(scenario),"synthetic")
@app.get("/api/roi")
def roi():
    with closing(connection()) as c:
        rows=c.execute("SELECT source,status,COUNT(*),AVG(latency),SUM(total) FROM passes GROUP BY source,status").fetchall()
    return {"pilot_only":True,"actual_revenue":None,"actual_roi":None,"groups":[dict(source=s,status=t,passes=n,mean_processing_ms=round(l,3),illustrative_cart_total_cents=v) for s,t,n,l,v in rows]}
@app.post("/api/roi/scenario")
def roi_scenario(scenario:RoiScenario):
    return calculate_roi(scenario)

@app.get("/",response_class=HTMLResponse)
def home():
    return (Path(__file__).parent/"index.html").read_text(encoding="utf-8")

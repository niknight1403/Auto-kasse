"""Worker-side preflight and controller-side last-contact evidence.

Readiness is a trusted worker report, not independent hardware attestation or
a successful model generation. A missing runtime must not claim work.
"""
import re
import time
import subprocess
import httpx
from .models import Strict
from .swarm_sandbox import command, IMAGE
from typing import Literal
from pydantic import Field

OLLAMA="http://127.0.0.1:11434"
IDLE_TTL=30
BUSY_TTL=240

class RuntimeReport(Strict):
    model:str=Field(min_length=1,max_length=100,pattern=r"^[A-Za-z0-9_.:-]+$")
    model_installed:bool
    sandbox_image_id:str|None=Field(default=None,pattern=r"^sha256:[a-f0-9]{64}$")
    phase:Literal["IDLE","WORKING","BLOCKED"]
    reason:Literal["NONE","MODEL_UNAVAILABLE","SANDBOX_UNAVAILABLE"]

def probe_runtime(client,model):
    installed=False
    try:
        r=client.get(OLLAMA+"/api/tags",timeout=8)
        r.raise_for_status()
        data=r.json()
        rows=data.get("models",[]) if isinstance(data,dict) else []
        installed=any(isinstance(m,dict) and m.get("name")==model and not m.get("remote_model") and
            type(m.get("size")) is int and m["size"]>1000000 for m in rows)
    except (httpx.HTTPError,ValueError,TypeError):
        pass
    image_id=None
    try:
        result=command(["image","inspect","--format","{{.Id}}",IMAGE],10)
        value=result.stdout.decode().strip()
        if result.returncode==0 and re.fullmatch(r"sha256:[a-f0-9]{64}",value):image_id=value
    except (OSError,ValueError,subprocess.SubprocessError):
        pass
    ready=installed and image_id is not None
    return {"model":model,"model_installed":installed,"sandbox_image_id":image_id,
        "phase":"IDLE" if ready else "BLOCKED",
        "reason":"NONE" if ready else "MODEL_UNAVAILABLE" if not installed else "SANDBOX_UNAVAILABLE"}

def schema(c):
    c.execute("""CREATE TABLE IF NOT EXISTS swarm_runtime(
       singleton INTEGER PRIMARY KEY CHECK(singleton=1),model TEXT NOT NULL,
       installed INTEGER NOT NULL,image_id TEXT,phase TEXT NOT NULL,
       reason TEXT NOT NULL,received_at REAL NOT NULL)""")

def record(c,body):
    c.execute("""INSERT INTO swarm_runtime VALUES(1,?,?,?,?,?,?)
       ON CONFLICT(singleton) DO UPDATE SET model=excluded.model,installed=excluded.installed,
       image_id=excluded.image_id,phase=excluded.phase,reason=excluded.reason,
       received_at=excluded.received_at""",
       (body.model,int(body.model_installed),body.sandbox_image_id,body.phase,body.reason,time.time()))

def status(c):
    row=c.execute("SELECT model,installed,image_id,phase,reason,received_at FROM swarm_runtime WHERE singleton=1").fetchone()
    if not row:
        return {"contact":"NEVER_REPORTED","ready":False,"phase":None,"model":None,"model_installed":False,
            "sandbox_image_id":None,"reason":None,"age_seconds":None,"inference_verified":False}
    model,installed,image_id,phase,reason,stamp=row
    age=time.time()-stamp
    fresh=0<=age<=(BUSY_TTL if phase=="WORKING" else IDLE_TTL)
    return {"contact":"RECENT_REPORT" if fresh else "STALE_REPORT","ready":bool(fresh and installed and image_id and reason=="NONE" and phase!="BLOCKED"),
        "phase":phase,"model":model,"model_installed":bool(installed),"sandbox_image_id":image_id,"reason":reason,
        "age_seconds":int(age) if age>=0 else None,"inference_verified":False}

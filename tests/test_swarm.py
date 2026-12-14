import json
import os
import subprocess
from pathlib import Path
import httpx
import pytest
from fastapi.testclient import TestClient
from cartpulse.api import app
from cartpulse import swarm,swarm_worker as w

@pytest.fixture
def env(tmp_path,monkeypatch):
    monkeypatch.setenv("CARTPULSE_DB",str(tmp_path/"pilot.sqlite3"))
    monkeypatch.setenv("CARTPULSE_OPERATOR_TOKEN","o"*32)
    monkeypatch.setenv("CARTPULSE_SWARM_TOKEN","a"*32)
    monkeypatch.setenv("CARTPULSE_SWARM_WORKER_TOKEN","b"*32)
    return TestClient(app,base_url="http://localhost:8000"),{"X-Swarm-Token":"a"*32},{"X-Swarm-Worker-Token":"b"*32}

def start(c,h,limit=100):
    return c.post("/api/swarm/runs",headers=h,json={"goal":"Improve CartPulse safely","sprint_limit":limit}).json()

def claim(c,h):
    return c.post("/api/swarm/worker/claim",headers=h).json()

def lease(task): return {k:task[k] for k in ("run_id","sprint","lease")}

def finish(c,h,task,outcome="PROPOSAL_READY"):
    return c.post("/api/swarm/worker/result",headers=h,json={**lease(task),"outcome":outcome,
        "message":"Test evidence fixture","evidence":{"base_commit":"a"*40,"proposal_sha256":"b"*64,"local_checks":{"passed":True,"runs":[{"run":1,"exit_code":0},{"run":2,"exit_code":0}]}}})

def test_hundred_sprints_pause_stop_and_fencing(env):
    c,h,worker=env
    assert c.get("/api/swarm/runs/latest").status_code==401
    assert c.post("/api/swarm/worker/claim",headers=h).status_code==401
    run=start(c,h)
    assert len(run["sprints"])==100 and len(run["roles"])==10
    assert all(t["state"]=="QUEUED" for t in run["sprints"])
    assert run["verified_sprints"]==0 and not run["auto_merge_available"]
    assert c.post("/api/swarm/runs",headers=h,json={"goal":"Second development run"}).status_code==409
    task=claim(c,worker);assert task["role"]=="MasterAgent"
    assert claim(c,worker) is None
    base="/api/swarm/runs/"+run["id"]
    assert c.post(base+"/pause",headers=h).json()["state"]=="PAUSED"
    assert finish(c,worker,task).status_code==409
    assert claim(c,worker) is None
    assert c.post(base+"/resume",headers=h).json()["state"]=="RUNNING"
    again=claim(c,worker)
    assert again["sprint"]==task["sprint"] and again["lease"]!=task["lease"]
    assert finish(c,worker,again).status_code==200
    assert claim(c,worker)["role"]=="Architect"
    stopped=c.post(base+"/stop",headers=h).json()
    assert stopped["state"]=="STOPPED" and stopped["proposals_ready"]==1
    assert claim(c,worker) is None
    assert c.post(base+"/resume",headers=h).status_code==409

def test_expiration_retry_and_no_fake_completion(env,monkeypatch):
    c,h,worker=env
    now=[1000]
    monkeypatch.setattr(swarm.time,"time",lambda:now[0])
    run=start(c,h,1);task=claim(c,worker)
    now[0]+=swarm.LEASE_SECONDS+1
    assert c.get("/api/swarm/runs/latest",headers=h).json()["state"]=="PAUSED"
    assert finish(c,worker,task).status_code==409
    base="/api/swarm/runs/"+run["id"]
    assert c.post(base+"/resume",headers=h).status_code==200
    assert finish(c,worker,claim(c,worker)).status_code==200
    latest=c.get("/api/swarm/runs/latest",headers=h).json()
    assert latest["state"]=="REVIEW_REQUIRED" and latest["verified_sprints"]==0
    assert latest["proposals_ready"]==1 and not latest["pilot_release_available"]

def test_retry_budget(env):
    c,h,worker=env
    run=start(c,h,1);base="/api/swarm/runs/"+run["id"]
    for attempt in range(3):
        assert finish(c,worker,claim(c,worker),"BLOCKED").status_code==200
        assert c.post(base+"/resume",headers=h).status_code==(200 if attempt<2 else 409)

def test_worker_context_and_inference_contract(tmp_path):
    root=tmp_path/"repo";root.mkdir()
    def git(*args): return subprocess.run(["git","-C",str(root),*args],check=True,capture_output=True)
    git("init");git("config","user.email","pilot@example.invalid");git("config","user.name","Pilot Test")
    git("remote","add","origin",w.ORIGIN+".git")
    (root/"README.md").write_text("Old documentation\n")
    (root/"secret.txt").write_text("not in context")
    git("add",".");git("commit","-m","fixture")
    base=w.revision(root);files=w.context(root,base,"MasterAgent")
    assert files=={"README.md":"Old documentation\n"}
    assert not w.permitted("Quality","tests/../.github/workflows/test.yml")
    assert not w.permitted("Quality","tests/conftest.py")
    task={"role":"MasterAgent","sprint":1,"goal":"Improve documentation"}
    seen=[]
    def handler(req):
        seen.append(req)
        return httpx.Response(200,json={"done":True,"message":{"content":json.dumps({"path":"README.md","replacement":"New documentation\n","summary":"Update docs"})}})
    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        proposal=w.infer(client,"fixture:local",task,files)
    assert str(seen[0].url)==w.OLLAMA+"/api/chat"
    assert "secret.txt" not in seen[0].content.decode()
    out=tmp_path/"proposals";out.mkdir(mode=0o700)
    evidence=w.save(out,task,base,"fixture:local",proposal,files)
    payload=json.loads((out/(evidence["proposal_sha256"]+".json")).read_text())
    assert "+New documentation" in payload["diff"]
    assert not payload["tests_executed"] and not payload["merged"]
    assert (root/"README.md").read_text()=="Old documentation\n"
    with pytest.raises(ValueError): w.validate_proposal({"path":"secret.txt","replacement":"x","summary":"x"},files)

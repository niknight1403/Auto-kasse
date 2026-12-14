import os
import subprocess
import httpx
import pytest
from fastapi.testclient import TestClient
from cartpulse.api import app
from cartpulse import swarm_runtime as rt

MODEL="fixture:local"
IMAGE_ID="sha256:"+"a"*64
REPORT={"model":MODEL,"model_installed":True,"sandbox_image_id":IMAGE_ID,"phase":"IDLE","reason":"NONE"}

@pytest.fixture
def client(tmp_path,monkeypatch):
    monkeypatch.setenv("CARTPULSE_DB",str(tmp_path/"pilot.sqlite3"))
    monkeypatch.setenv("CARTPULSE_SWARM_TOKEN","a"*32)
    monkeypatch.setenv("CARTPULSE_SWARM_WORKER_TOKEN","b"*32)
    monkeypatch.setenv("CARTPULSE_OPERATOR_TOKEN","c"*32)
    return TestClient(app,base_url="http://localhost:8000"),{"X-Swarm-Token":"a"*32},{"X-Swarm-Worker-Token":"b"*32}

def test_worker_runtime_report_and_expiry(client,monkeypatch):
    c,h,w=client
    now=[1000]
    monkeypatch.setattr(rt.time,"time",lambda:now[0])
    path="/api/swarm/runtime";heartbeat="/api/swarm/worker/heartbeat"
    assert c.get(path).status_code==401
    assert c.get(path,headers=h).json()["contact"]=="NEVER_REPORTED"
    assert c.post(heartbeat,headers=h,json=REPORT).status_code==401
    assert c.post(heartbeat,headers=w,json={**REPORT,"phase":"BLOCKED"}).status_code==422
    assert c.post(heartbeat,headers=w,json=REPORT).status_code==200
    data=c.get(path,headers=h).json()
    assert data["ready"] and data["contact"]=="RECENT_REPORT" and not data["inference_verified"]
    now[0]+=31
    assert c.get(path,headers=h).json()["contact"]=="STALE_REPORT"
    assert not c.get(path,headers=h).json()["ready"]
    assert c.post(heartbeat,headers=w,json={**REPORT,"phase":"WORKING"}).status_code==200
    now[0]+=241
    assert not c.get(path,headers=h).json()["ready"]
    assert c.post(heartbeat,headers=w,json={**REPORT,"model_installed":False,"phase":"BLOCKED","reason":"MODEL_UNAVAILABLE"}).status_code==200
    data=c.get(path,headers=h).json()
    assert not data["ready"] and data["reason"]=="MODEL_UNAVAILABLE"

def tags_client(rows):
    def handler(req):
        assert str(req.url)==rt.OLLAMA+"/api/tags"
        return httpx.Response(200,json={"models":rows})
    return httpx.Client(transport=httpx.MockTransport(handler))

def test_probe_fails_closed(monkeypatch):
    monkeypatch.setattr(rt,"command",lambda args,timeout:subprocess.CompletedProcess(args,0,IMAGE_ID.encode(),b""))
    with tags_client([{"name":MODEL,"size":2000000,"remote_model":"remote"}]) as c:
        assert rt.probe_runtime(c,MODEL)["reason"]=="MODEL_UNAVAILABLE"
    with tags_client([{"name":MODEL,"size":2000000}]) as c:
        assert rt.probe_runtime(c,MODEL)==REPORT
    monkeypatch.setattr(rt,"command",lambda args,timeout:subprocess.CompletedProcess(args,1,b"",b""))
    with tags_client([{"name":MODEL,"size":2000000}]) as c:
        assert rt.probe_runtime(c,MODEL)["reason"]=="SANDBOX_UNAVAILABLE"

@pytest.mark.skipif(os.getenv("CARTPULSE_SWARM_SANDBOX_TEST")!="1",reason="Requires real prepared local Docker image")
def test_real_sandbox_image_probe_without_model():
    with tags_client([]) as c:
        report=rt.probe_runtime(c,MODEL)
    assert report["sandbox_image_id"].startswith("sha256:")
    assert not report["model_installed"] and report["phase"]=="BLOCKED"

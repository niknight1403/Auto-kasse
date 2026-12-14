import json
from pathlib import Path
import pytest
import httpx
from fastapi.testclient import TestClient
from cartpulse.api import app
from cartpulse.swarm_bundle import validate,replacements,unified_diff
from cartpulse.swarm_worker import save,infer
from cartpulse.swarm_memory import objective

FILES={"src/cartpulse/economics.py":"old economics\n","src/cartpulse/intelligence.py":"old planning\n"}
PROPOSAL={"changes":[{"path":p,"replacement":v.replace("old","new")} for p,v in reversed(list(FILES.items()))],"summary":"Coordinated private change"}

def test_bundle_canonical_validation_and_private_evidence(tmp_path):
    p=validate(PROPOSAL,FILES)
    assert [r["path"] for r in p["changes"]]==sorted(FILES)
    assert unified_diff(p,FILES).count("--- a/")==2
    task={"run_id":"12345678-1234-1234-1234-123456789abc","role":"Backend","sprint":6}
    evidence=save(tmp_path,task,"a"*40,"fixture:local",p,FILES)
    saved=json.loads((tmp_path/(evidence["proposal_sha256"]+".json")).read_text())
    assert saved["schema"]==2 and saved["run_id"]==task["run_id"]
    assert evidence["path"] is None and evidence["paths"]==sorted(FILES)
    assert not evidence["merged"] and not evidence["tests_executed"]

@pytest.mark.parametrize("changes",[
    [PROPOSAL["changes"][0]]*2,
    [{"path":"../outside.py","replacement":"x"},PROPOSAL["changes"][0]],
    [{"path":"src/cartpulse/swarm.py","replacement":"x"},PROPOSAL["changes"][0]],
    [{"path":"src/cartpulse/economics.py","replacement":"old economics\n"},PROPOSAL["changes"][0]],
    [{"path":"src/cartpulse/other.py","replacement":"x"},PROPOSAL["changes"][0]],
    PROPOSAL["changes"]*2,
])
def test_bad_bundles(changes):
    with pytest.raises(ValueError):validate({"changes":changes,"summary":"Bad"},FILES)

def test_inference_includes_objective_and_bounded_memory():
    task={"role":"Backend","sprint":6,"goal":"Improve retail planning","objective":objective(6,"Backend"),
        "memory":[{"state":"PROPOSAL_READY","recorded_integrated":False,"source_must_be_rechecked":True}]}
    def handler(req):
        body=json.loads(req.content)
        user=json.loads(body["messages"][1]["content"])
        assert user["objective"]==task["objective"]
        assert user["memory"]==task["memory"]
        assert "not necessarily applied" in user["instruction"]
        return httpx.Response(200,json={"done":True,"message":{"content":json.dumps(PROPOSAL)}})
    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        assert len(infer(client,"fixture:local",task,FILES)["changes"])==2

def test_persistent_project_memory(tmp_path,monkeypatch):
    monkeypatch.setenv("CARTPULSE_DB",str(tmp_path/"pilot.sqlite3"))
    monkeypatch.setenv("CARTPULSE_SWARM_TOKEN","a"*32)
    monkeypatch.setenv("CARTPULSE_SWARM_WORKER_TOKEN","b"*32)
    monkeypatch.setenv("CARTPULSE_OPERATOR_TOKEN","c"*32)
    c=TestClient(app,base_url="http://localhost:8000")
    h={"X-Swarm-Token":"a"*32};w={"X-Swarm-Worker-Token":"b"*32}
    first=c.post("/api/swarm/runs",headers=h,json={"goal":"Improve CartPulse safely","sprint_limit":1}).json()
    task=c.post("/api/swarm/worker/claim",headers=w).json()
    assert task["objective"]["wave"]==1 and task["memory"]==[]
    evidence={"base_commit":"a"*40,"proposal_sha256":"b"*64,"path":None,"paths":sorted(FILES),
        "local_checks":{"passed":True,"runs":[{"run":1,"exit_code":0},{"run":2,"exit_code":0}]}}
    lease={k:task[k] for k in ("run_id","sprint","lease")}
    body={**lease,"outcome":"PROPOSAL_READY","message":"Private source or token must not be replayed","evidence":evidence}
    assert c.post("/api/swarm/worker/result",headers=w,json={**body,"outcome":"MERGED"}).status_code==422
    assert c.post("/api/swarm/worker/result",headers=w,json=body).status_code==200
    second=c.post("/api/swarm/runs",headers=h,json={"goal":"Continue CartPulse safely","sprint_limit":100}).json()
    assert second["sprints"][-1]["objective"]["wave"]==10
    second_task=c.post("/api/swarm/worker/claim",headers=w).json()
    assert second_task["memory"][0]["run_id"]==first["id"]
    m=second_task["memory"][0]
    assert m["paths"]==sorted(FILES) and not m["recorded_integrated"] and m["merge_sha"] is None
    assert "message" not in m and "local_checks" not in m
    url="/api/swarm/runs/"+second["id"]+"/memory"
    assert c.get(url).status_code==401
    assert c.get(url,headers=h).json()["entries"]==second_task["memory"]
    assert c.get("/api/swarm/runs/latest",headers=h).json()["verified_sprints"]==0

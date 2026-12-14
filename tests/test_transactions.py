from concurrent.futures import ThreadPoolExecutor
from fastapi.testclient import TestClient
from cartpulse.api import app

def test_transaction_lifecycle(tmp_path,monkeypatch):
    monkeypatch.setenv("CARTPULSE_DB",str(tmp_path/"pilot.sqlite3"))
    monkeypatch.delenv("CARTPULSE_OPERATOR_TOKEN",raising=False)
    c=TestClient(app,base_url="http://localhost:8000")
    assert c.post("/api/transactions",json={"pass_id":"missing"}).status_code==503
    token="test-only-"+"x"*32
    monkeypatch.setenv("CARTPULSE_OPERATOR_TOKEN",token)
    headers={"X-Operator-Token":token}
    assert c.post("/api/transactions",json={"pass_id":"missing"}).status_code==401
    assert c.post("/api/transactions",json={"pass_id":"missing"},headers=headers).status_code==404
    flagged=c.post("/api/simulate/weight").json()
    assert c.post("/api/transactions",json={"pass_id":flagged["pass_id"]},headers=headers).status_code==409
    ready=c.post("/api/simulate/normal").json()
    payload={"pass_id":ready["pass_id"]}
    assert c.post("/api/transactions",json={**payload,"total_cents":1},headers=headers).status_code==422
    r=c.post("/api/transactions",json=payload,headers=headers)
    assert r.status_code==200
    d=r.json()
    assert d["total_cents"]==448 and d["snapshot"]==ready
    assert d["state"]=="PAYMENT_UNAVAILABLE"
    assert d["source"]=="synthetic"
    assert not d["payment_authorized"] and not d["gate_open"] and not d["fiscal_receipt"]
    assert c.post("/api/transactions",json=payload,headers=headers).json()==d
    url="/api/transactions/"+d["transaction_id"]
    assert c.get(url).status_code==401
    assert c.get(url,headers=headers).json()==d
    assert c.post(url+"/cancel",json={"reason":" "},headers=headers).status_code==422
    cancelled=c.post(url+"/cancel",json={"reason":"Pilot cancelled"},headers=headers).json()
    assert cancelled["state"]=="CANCELLED"
    assert cancelled["snapshot"]==ready
    assert [e["event_type"] for e in cancelled["events"]]==["TRANSACTION_OPENED","TRANSACTION_CANCELLED"]
    assert c.post(url+"/cancel",json={"reason":"Pilot cancelled"},headers=headers).json()==cancelled
    assert c.post(url+"/cancel",json={"reason":"Changed"},headers=headers).status_code==409
    assert c.post("/api/transactions",json=payload,headers=headers).json()==cancelled
    assert c.get("/api/roi").json()["actual_revenue"] is None

def test_concurrent_open(tmp_path,monkeypatch):
    monkeypatch.setenv("CARTPULSE_DB",str(tmp_path/"concurrent.sqlite3"))
    token="test-only-"+"x"*32
    monkeypatch.setenv("CARTPULSE_OPERATOR_TOKEN",token)
    headers={"X-Operator-Token":token}
    with TestClient(app,base_url="http://localhost:8000") as c:
        g=c.post("/api/simulate/normal").json()
        def open_one(_):
            with TestClient(app,base_url="http://localhost:8000") as other:
                r=other.post("/api/transactions",json={"pass_id":g["pass_id"]},headers=headers)
                assert r.status_code==200
                return r.json()
        with ThreadPoolExecutor(max_workers=4) as executor:
            results=list(executor.map(open_one,range(8)))
    assert len({r["transaction_id"] for r in results})==1
    assert all(len(r["events"])==1 for r in results)

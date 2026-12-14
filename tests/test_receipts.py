import json
import sqlite3
from fastapi.testclient import TestClient
from cartpulse.api import app
from cartpulse.receipts import fingerprint

def test_pilot_receipt(tmp_path,monkeypatch):
    db=tmp_path/"pilot.sqlite3"
    monkeypatch.setenv("CARTPULSE_DB",str(db))
    token="test-only-"+"x"*32
    monkeypatch.setenv("CARTPULSE_OPERATOR_TOKEN",token)
    h={"X-Operator-Token":token}
    c=TestClient(app,base_url="http://localhost:8000")
    p=c.post("/api/simulate/normal").json()
    tx=c.post("/api/transactions",headers=h,json={"pass_id":p["pass_id"]}).json()
    base="/api/transactions/"+tx["transaction_id"]
    url=base+"/pilot-receipt"
    assert c.get(url).status_code==401
    assert c.get("/api/transactions/missing/pilot-receipt",headers=h).status_code==404
    r=c.get(url,headers=h)
    assert r.status_code==200
    d=r.json()
    assert d["totals"]["total_cents"]==448
    assert d["catalog_sha256"]==p["catalog_sha256"]
    assert d["source"]=="synthetic"
    assert d["tse_status"]=="NOT_CONFIGURED"
    assert not d["fiscal_receipt"] and not d["payment_authorized"] and not d["gate_open"]
    assert d["document_sha256"]==fingerprint({k:v for k,v in d.items() if k!="document_sha256"})
    assert c.get(url,headers=h).json()==d
    t=c.get(url+".txt",headers=h)
    assert t.status_code==200
    assert "TESTBELEG - KEIN KASSENBON - KEIN ZAHLUNGSNACHWEIS" in t.text
    assert "4,48 EUR" in t.text and d["document_sha256"] in t.text
    assert c.post(base+"/cancel",headers=h,json={"reason":"Test cancelled"}).status_code==200
    after=c.get(url,headers=h).json()
    assert after["state"]=="CANCELLED" and after["totals"]==d["totals"]
    assert after["document_sha256"]!=d["document_sha256"]
    assert after["document_id"]==d["document_id"]
    with sqlite3.connect(db) as conn:
        snap=tx["snapshot"]
        snap["line_items"][0]["line_total_cents"]+=1
        conn.execute("UPDATE pilot_transactions SET snapshot=? WHERE transaction_id=?",(json.dumps(snap),tx["transaction_id"]))
    assert c.get(url,headers=h).status_code==409

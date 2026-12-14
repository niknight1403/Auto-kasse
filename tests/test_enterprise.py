from datetime import date,timedelta
import json
from fastapi.testclient import TestClient
from cartpulse.api import app

def payload():
    end=date.today()
    return dict(revision=1,as_of=end.isoformat(),source="scenario",
        suppliers=[dict(supplier_id="S-1",name="Test supplier",lead_days=3)],
        items=[dict(sku_id="SKU-MILK-01",supplier_id="S-1",on_hand=30,reserved=5,incoming_within_lead_time=10,pack_size=12,
            history=[dict(day=(end-timedelta(days=13-i)).isoformat(),units=10) for i in range(14)])])

def setup(tmp_path,monkeypatch):
    monkeypatch.setenv("CARTPULSE_DB",str(tmp_path/"enterprise.sqlite3"))
    a="test-a-"+"a"*32
    b="test-b-"+"b"*32
    monkeypatch.setenv("CARTPULSE_STORE_TOKENS",json.dumps({"A":a,"B":b}))
    return TestClient(app,base_url="http://localhost:8000"),{"X-Store-Token":a},{"X-Store-Token":b}

def test_revisions_and_isolation(tmp_path,monkeypatch):
    c,a,b=setup(tmp_path,monkeypatch)
    url="/api/enterprise/stores/A/snapshot"
    p=payload()
    assert c.get(url,headers=b).status_code==401
    assert c.put(url,json=p,headers=b).status_code==401
    assert c.get(url,headers=a).status_code==404
    r=c.put(url,json=p,headers=a)
    assert r.status_code==200,r.text
    d=r.json()
    assert d["snapshot"]==p and not d["input_verified"]
    assert c.put(url,json=p,headers=a).json()==d
    assert c.get(url,headers=a).json()==d
    assert c.get(url+"/1",headers=b).status_code==401
    assert c.get(url.replace("/A/","/B/"),headers=b).status_code==404
    p["items"][0]["on_hand"]=31
    assert c.put(url,json=p,headers=a).status_code==409
    p["revision"]=3
    assert c.put(url,json=p,headers=a).status_code==409
    p["revision"]=2
    assert c.put(url,json=p,headers=a).status_code==200
    assert c.get(url+"/1",headers=a).json()==d
    assert c.get(url,headers=a).json()["revision"]==2
    assert c.get(url+"/99",headers=a).status_code==404
    p["revision"]=1
    assert c.put(url.replace("/A/","/B/"),json=p,headers=b).status_code==200
    assert c.get(url.replace("/A/","/B/"),headers=b).json()["store_id"]=="B"

def test_supplier_plan_and_validation(tmp_path,monkeypatch):
    c,a,b=setup(tmp_path,monkeypatch)
    base="/api/enterprise/stores/A"
    p=payload()
    p["items"][0]["supplier_id"]="missing"
    assert c.put(base+"/snapshot",json=p,headers=a).status_code==422
    p=payload()
    p["items"].append(p["items"][0].copy())
    assert c.put(base+"/snapshot",json=p,headers=a).status_code==422
    p=payload()
    p["items"][0]["history"][1]["day"]=p["items"][0]["history"][0]["day"]
    assert c.put(base+"/snapshot",json=p,headers=a).status_code==422
    p=payload()
    r=c.put(base+"/snapshot",json=p,headers=a)
    assert r.status_code==200,r.text
    url=base+"/planning/SKU-MILK-01"
    assert c.post(url,json={},headers=b).status_code==401
    d=c.post(url,json={},headers=a).json()
    assert d["recommended_order_units"]==36
    assert d["revision"]==1 and d["supplier_id"]=="S-1"
    assert d["snapshot_sha256"]==r.json()["input_sha256"]
    assert d["order_placed"] is False
    assert c.post(base+"/planning/missing",json={},headers=a).status_code==404

def test_missing_or_duplicate_credentials(tmp_path,monkeypatch):
    c,a,b=setup(tmp_path,monkeypatch)
    url="/api/enterprise/stores/A/snapshot"
    monkeypatch.delenv("CARTPULSE_STORE_TOKENS",raising=False)
    assert c.get(url,headers=a).status_code==503
    token=a["X-Store-Token"]
    monkeypatch.setenv("CARTPULSE_STORE_TOKENS",json.dumps({"A":token,"B":token}))
    assert c.get(url,headers=a).status_code==503

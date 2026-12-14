import json
import sqlite3
from fastapi.testclient import TestClient
from cartpulse.api import app

def test_pilot_enrollment(tmp_path,monkeypatch):
    db=tmp_path/"commercial.sqlite3"
    monkeypatch.setenv("CARTPULSE_DB",str(db))
    admin="test-admin-"+"a"*32
    store="test-store-"+"b"*32
    other="test-other-"+"c"*32
    monkeypatch.setenv("CARTPULSE_COMMERCIAL_ADMIN_TOKEN",admin)
    monkeypatch.setenv("CARTPULSE_STORE_TOKENS",json.dumps({"A":store,"B":other}))
    c=TestClient(app,base_url="http://localhost:8000")
    h={"X-Commercial-Admin-Token":admin}
    a={"X-Store-Token":store}
    b={"X-Store-Token":other}
    root="/api/commercial"
    plans=c.get(root+"/plans").json()
    assert plans["price_hypotheses_only"] and not plans["purchasable"]
    assert [p["monthly_price_cents"] for p in plans["plans"]]==[4900,12900,29900]
    url=root+"/admin/stores/A/enrollment"
    status=root+"/stores/A/enrollment"
    body=dict(request_id="r1",plan="PROFESSIONAL",pilot_days=30)
    assert c.post(url,json=body).status_code==401
    assert c.post(url.replace("/A/","/C/"),json=body,headers=h).status_code==409
    assert c.get(status,headers=a).status_code==404
    r=c.post(url,json=body,headers=h)
    assert r.status_code==200,r.text
    d=r.json()
    assert d["status"]=="ACTIVE_PILOT"
    assert not d["subscription_active"] and d["billed_cents"]==0
    assert not d["production_authorized"] and not d["entitlement_enforced_systemwide"]
    assert c.get(status,headers=a).json()==d
    assert c.get(status,headers=b).status_code==401
    assert c.post(url,json=body,headers=h).json()==d
    assert c.post(url,json={**body,"plan":"STARTER"},headers=h).status_code==409
    assert c.post(url.replace("/A/","/B/"),json=body,headers=h).status_code==409
    with sqlite3.connect(db) as conn:
        conn.execute("UPDATE pilot_enrollments SET expires_at=? WHERE store_id='A'",("2000-01-01T00:00:00+00:00",))
    assert c.get(status,headers=a).json()["status"]=="EXPIRED"
    revoked=c.post(root+"/admin/stores/A/revoke",headers=h).json()
    assert revoked["status"]=="REVOKED"
    assert c.post(root+"/admin/stores/A/revoke",headers=h).json()==revoked
    assert c.get(status,headers=a).json()==revoked

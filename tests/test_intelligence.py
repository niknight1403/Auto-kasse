from datetime import date,timedelta
from fastapi.testclient import TestClient
from cartpulse.api import app

def payload():
    end=date.today()
    return dict(request_id="plan-1",sku_id="SKU-MILK-01",source="scenario",as_of=end.isoformat(),on_hand=30,reserved=5,incoming_within_lead_time=10,lead_days=3,review_days=2,safety_days=1,pack_size=12,history=[dict(day=(end-timedelta(days=13-i)).isoformat(),units=10) for i in range(14)])

def test_inventory_planning(tmp_path,monkeypatch):
    monkeypatch.setenv("CARTPULSE_DB",str(tmp_path/"pilot.sqlite3"))
    monkeypatch.delenv("CARTPULSE_OPERATOR_TOKEN",raising=False)
    c=TestClient(app,base_url="http://localhost:8000")
    url="/api/intelligence/plans"
    p=payload()
    assert c.post(url,json=p).status_code==503
    token="test-only-"+"x"*32
    monkeypatch.setenv("CARTPULSE_OPERATOR_TOKEN",token)
    h={"X-Operator-Token":token}
    assert c.post(url,json=p).status_code==401
    r=c.post(url,json=p,headers=h)
    assert r.status_code==200,r.text
    d=r.json()
    assert d["forecast_daily_units"]==10
    assert d["holdout_mae_units"]==0
    assert d["inventory_position_units"]==35
    assert d["target_stock_units"]==60
    assert d["recommended_order_units"]==36
    assert d["forecast_next_7_days_units"]==70
    assert not d["order_placed"] and d["actual_revenue"] is None
    assert not d["input_verified"] and d["requires_merchant_review"]
    assert c.post(url,json=p,headers=h).json()==d
    assert c.get(url+"/"+d["plan_id"],headers=h).json()=={"input":p,"result":d}
    assert c.get(url,headers=h).json()["plans"]==[d]
    p["on_hand"]=31
    assert c.post(url,json=p,headers=h).status_code==409
    assert c.get(url+"/missing",headers=h).status_code==404

def test_invalid_and_holdout(tmp_path,monkeypatch):
    monkeypatch.setenv("CARTPULSE_DB",str(tmp_path/"pilot.sqlite3"))
    token="test-only-"+"x"*32
    monkeypatch.setenv("CARTPULSE_OPERATOR_TOKEN",token)
    h={"X-Operator-Token":token}
    c=TestClient(app,base_url="http://localhost:8000")
    url="/api/intelligence/plans"
    p=payload()
    p["history"][1]["day"]=p["history"][0]["day"]
    assert c.post(url,json=p,headers=h).status_code==422
    p=payload()
    p["history"][0]["units"]=-1
    assert c.post(url,json=p,headers=h).status_code==422
    p=payload()
    p["on_hand"]=1000
    for d in p["history"][-7:]: d["units"]=20
    r=c.post(url,json=p,headers=h).json()
    assert r["holdout_mae_units"]==10
    assert r["forecast_daily_units"]==15
    assert r["recommended_order_units"]==0

def test_no_synthetic_revenue_as_demand(tmp_path,monkeypatch):
    monkeypatch.setenv("CARTPULSE_DB",str(tmp_path/"pilot.sqlite3"))
    token="test-only-"+"x"*32
    monkeypatch.setenv("CARTPULSE_OPERATOR_TOKEN",token)
    h={"X-Operator-Token":token}
    c=TestClient(app,base_url="http://localhost:8000")
    c.post("/api/simulate/normal")
    assert c.get("/api/intelligence/plans",headers=h).json()["plans"]==[]
    p=payload()
    for d in p["history"]: d["units"]=0
    d=c.post("/api/intelligence/plans",json=p,headers=h).json()
    assert d["forecast_daily_units"]==0 and d["recommended_order_units"]==0

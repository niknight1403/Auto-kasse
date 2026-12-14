from fastapi.testclient import TestClient
from cartpulse.api import app
from cartpulse.engine import CartPulseGateEngine, round_ratio
from cartpulse.simulator import sample

def test_engine_normal():
    d=CartPulseGateEngine().process_gate_pass(sample())
    assert d["status"]=="INSTANT_APPROVED"
    assert d["deduplicated_item_count"]==2
    assert d["grand_total_cents"]==448
    assert d["weight_delta_g"]==0
    assert d["gate_open"] is False and d["payment_authorized"] is False

def test_anomalies():
    e=CartPulseGateEngine()
    for scenario in ("weight","confidence","unknown"):
        assert e.process_gate_pass(sample(scenario))["status"]!="INSTANT_APPROVED"
    g=sample()
    g.weight_sample.stable=False
    assert e.process_gate_pass(g)["status"]=="OPERATOR_ASSIST"

def test_integer_money():
    assert round_ratio(5,2)==3
    assert round_ratio(1499*10,100)==150
    g=sample()
    from cartpulse.models import RawCameraDetection
    g.detections=[RawCameraDetection(camera_id=c,frame_idx=1,timestamp_ms=1000,sku_id="SKU-COLA-06",confidence=.96,position_3d=(x,0,.2)) for x in (-.2,0,.2) for c in ("A","B")]
    g.weight_sample.gross_weight_kg=26.135
    d=CartPulseGateEngine().process_gate_pass(g)
    assert d["total_discount_cents"]==179
    assert d["total_pfand_cents"]==75
    assert d["grand_total_cents"]==433

def test_api_idempotency(tmp_path,monkeypatch):
    monkeypatch.setenv("CARTPULSE_DB",str(tmp_path/"pilot.sqlite3"))
    c=TestClient(app,base_url="http://localhost:8000")
    assert c.get("/").status_code==200
    assert "Retail Executive Pilot" in c.get("/").text
    assert c.get("/api/health").json()["payments"] is False
    g=sample().model_dump(mode="json")
    a=c.post("/api/gate-pass",json=g)
    assert a.status_code==200
    assert c.post("/api/gate-pass",json=g).json()==a.json()
    g["weight_sample"]["stable"]=False
    assert c.post("/api/gate-pass",json=g).status_code==409
    assert c.post("/api/simulate/normal").status_code==200
    assert sum(x["passes"] for x in c.get("/api/roi").json()["groups"])==2
    assert c.get("/api/roi").json()["actual_roi"] is None
    assert c.post("/api/gate-pass",json={}).status_code==422
    assert c.get("/api/roi",headers={"origin":"https://evil.example"}).status_code==403

def test_local_host_guard():
    c=TestClient(app,base_url="http://localhost:8000")
    assert c.get("/api/health",headers={"host":"untrusted.example"}).status_code==400

def test_roi_scenario():
    c=TestClient(app,base_url="http://localhost:8000")
    p=dict(carts_per_day=300,operating_days_per_month=30,baseline_staff_seconds_per_cart=60,pilot_staff_seconds_per_cart=20,loaded_staff_cost_cents_per_hour=2400,realizable_savings_bps=5000,capex_cents=500000,monthly_incremental_cost_cents=20000,horizon_months=36)
    r=c.post("/api/roi/scenario",json=p)
    assert r.status_code==200
    d=r.json()
    assert d["monthly_labor_savings_cents"]==120000
    assert d["monthly_net_benefit_cents"]==100000
    assert d["payback_months"]==5
    assert d["horizon_net_cashflow_cents"]==3100000
    assert d["actual_roi"] is None
    p["pilot_staff_seconds_per_cart"]=80
    d=c.post("/api/roi/scenario",json=p).json()
    assert d["monthly_labor_savings_cents"]==-120000
    assert d["payback_months"] is None
    p["realizable_savings_bps"]=10001
    assert c.post("/api/roi/scenario",json=p).status_code==422

def test_operator_review(tmp_path,monkeypatch):
    monkeypatch.setenv("CARTPULSE_DB",str(tmp_path/"pilot.sqlite3"))
    monkeypatch.delenv("CARTPULSE_OPERATOR_TOKEN",raising=False)
    c=TestClient(app,base_url="http://localhost:8000")
    assert c.get("/api/operator/queue").status_code==503
    token="test-only-token-"+"x"*32
    monkeypatch.setenv("CARTPULSE_OPERATOR_TOKEN",token)
    headers={"X-Operator-Token":token}
    assert c.get("/api/operator/queue").status_code==401
    assert c.get("/api/operator/queue",headers={"X-Operator-Token":"wrong"}).status_code==401
    ready=c.post("/api/simulate/normal").json()
    flagged=c.post("/api/simulate/weight").json()
    queue=c.get("/api/operator/queue",headers=headers).json()["queue"]
    assert [row["pass_id"] for row in queue]==[flagged["pass_id"]]
    payload={"decision":"REVIEWED","note":"Pilot item check completed"}
    url="/api/operator/review/"+flagged["pass_id"]
    assert c.post(url,json=payload).status_code==401
    assert c.post(url,json={"decision":"REVIEWED","note":" "},headers=headers).status_code==422
    r=c.post(url,json=payload,headers=headers)
    assert r.status_code==200
    assert r.json()["gate_open"] is False
    assert r.json()["payment_authorized"] is False
    assert c.post(url,json=payload,headers=headers).json()==r.json()
    assert c.post(url,json={"decision":"REJECTED","note":"Changed"},headers=headers).status_code==409
    assert c.get("/api/operator/queue",headers=headers).json()["queue"]==[]
    assert c.post("/api/operator/review/"+ready["pass_id"],json=payload,headers=headers).status_code==409
    assert c.post("/api/operator/review/missing",json=payload,headers=headers).status_code==404

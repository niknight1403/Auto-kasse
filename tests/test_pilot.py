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
    c=TestClient(app)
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

import copy
import json
import sqlite3
import pytest
from fastapi.testclient import TestClient
from cartpulse.api import app
from cartpulse.fiscal_audit import verify,digest
from cartpulse import stripe_test

@pytest.fixture
def pilot(tmp_path,monkeypatch):
    db=tmp_path/"pilot.sqlite3"
    monkeypatch.setenv("CARTPULSE_DB",str(db))
    monkeypatch.setenv("CARTPULSE_OPERATOR_TOKEN","x"*32)
    c=TestClient(app,base_url="http://localhost:8000")
    h={"X-Operator-Token":"x"*32}
    return c,h,db

def open_tx(c,h):
    p=c.post("/api/simulate/normal").json()
    return c.post("/api/transactions",headers=h,json={"pass_id":p["pass_id"]}).json()

def test_export_and_verify(pilot):
    c,h,db=pilot
    url="/api/pilot-audit/export"
    assert c.get(url).status_code==401
    empty=c.get(url,headers=h).json()
    assert verify(empty,empty["export_sha256"])["transaction_count"]==0
    tx=open_tx(c,h)
    initial=c.get(url,headers=h).json()
    assert initial["payload"]["transaction_count"]==1
    assert initial["payload"]["actual_revenue_cents"] is None
    assert initial["payload"]["entries"][0]["record"]["receipt"]["totals"]["total_cents"]==448
    assert verify(initial,initial["export_sha256"])["integrity_matches_external_digest"]
    assert c.get(url,headers=h).json()==initial
    assert c.post("/api/transactions/"+tx["transaction_id"]+"/cancel",headers=h,json={"reason":"stop"}).status_code==200
    final=c.get(url,headers=h).json()
    assert final["export_sha256"]!=initial["export_sha256"]
    assert final["payload"]["entries"][0]["record"]["receipt"]["state"]=="CANCELLED"
    assert verify(final,final["export_sha256"])["transaction_count"]==1
    altered=copy.deepcopy(final)
    altered["payload"]["entries"][0]["record"]["events"][-1]["details"]["reason"]="modified"
    altered["export_sha256"]=digest(altered["payload"])
    with pytest.raises(ValueError,match="checksum"):
        verify(altered,final["export_sha256"])
    with pytest.raises(ValueError,match="chain"):
        verify(altered,altered["export_sha256"])
    with sqlite3.connect(db) as conn:
        conn.execute("DELETE FROM pilot_transaction_events WHERE event_type='TRANSACTION_OPENED'")
    assert c.get(url,headers=h).status_code==409

def test_stripe_cancel_export(pilot,monkeypatch):
    c,h,_=pilot
    monkeypatch.setenv("CARTPULSE_ENABLE_STRIPE_TEST","1")
    monkeypatch.setenv("CARTPULSE_STRIPE_TEST_KEY","sk_test_fixture")
    tx=open_tx(c,h)
    tid=tx["transaction_id"]
    def provider(key,method,path,**kwargs):
        return dict(id="pi_fixture",object="payment_intent",livemode=False,amount=448,currency="eur",
            metadata={"cartpulse_transaction_id":tid},status="canceled" if path.endswith("/cancel") else "requires_payment_method",amount_received=0)
    monkeypatch.setattr(stripe_test,"request_stripe",provider)
    base="/api/transactions/"+tid+"/stripe-test"
    assert c.post(base,headers=h).status_code==200
    assert c.post(base+"/cancel",headers=h).status_code==200
    result=c.get("/api/pilot-audit/export",headers=h)
    assert result.status_code==200,result.text
    data=result.json()
    record=data["payload"]["entries"][0]["record"]
    assert record["stripe_test_attempt"]["provider_status"]=="canceled"
    assert "key_fingerprint" not in record["stripe_test_attempt"]
    assert verify(data,data["export_sha256"])["transaction_count"]==1
    assert not data["payload"]["fiscal_receipt"]

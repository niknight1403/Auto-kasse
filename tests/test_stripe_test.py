from fastapi.testclient import TestClient
from cartpulse.api import app
from cartpulse import stripe_test
import pytest
import httpx

@pytest.fixture
def checkout(tmp_path,monkeypatch):
    monkeypatch.setenv("CARTPULSE_DB",str(tmp_path/"pilot.sqlite3"))
    monkeypatch.setenv("CARTPULSE_OPERATOR_TOKEN","test-only-"+"x"*32)
    monkeypatch.delenv("CARTPULSE_ENABLE_STRIPE_TEST",raising=False)
    monkeypatch.delenv("CARTPULSE_STRIPE_TEST_KEY",raising=False)
    c=TestClient(app,base_url="http://localhost:8000")
    h={"X-Operator-Token":"test-only-"+"x"*32}
    p=c.post("/api/simulate/normal").json()
    t=c.post("/api/transactions",headers=h,json={"pass_id":p["pass_id"]}).json()
    return c,h,t

def test_disabled_and_live_key(checkout,monkeypatch):
    c,h,t=checkout
    url="/api/transactions/"+t["transaction_id"]+"/stripe-test"
    assert c.post(url,headers=h).status_code==503
    monkeypatch.setenv("CARTPULSE_ENABLE_STRIPE_TEST","1")
    monkeypatch.setenv("CARTPULSE_STRIPE_TEST_KEY","sk_live_not_a_real_key")
    assert c.post(url,headers=h).status_code==503

def test_provider_contract(checkout,monkeypatch):
    c,h,t=checkout
    tid=t["transaction_id"]
    url="/api/transactions/"+tid+"/stripe-test"
    monkeypatch.setenv("CARTPULSE_ENABLE_STRIPE_TEST","1")
    monkeypatch.setenv("CARTPULSE_STRIPE_TEST_KEY","sk_test_fixture")
    calls=[]
    def provider(key,method,path,**kwargs):
        calls.append((method,path,kwargs))
        return dict(id="pi_fixture",object="payment_intent",livemode=False,amount=448,currency="eur",metadata={"cartpulse_transaction_id":tid},status="succeeded" if method=="GET" else "requires_payment_method",amount_received=448 if method=="GET" else 0,client_secret="not_exposed")
    monkeypatch.setattr(stripe_test,"request_stripe",provider)
    assert c.post(url).status_code==401
    first=c.post(url,headers=h)
    assert first.status_code==200
    d=first.json()
    assert d["provider_status"]=="requires_payment_method"
    assert "client_secret" not in d and not d["payment_authorized"]
    assert c.post(url,headers=h).json()==d and len(calls)==1
    assert calls[0][2]["headers"]["Idempotency-Key"]=="cartpulse-test-"+tid
    assert calls[0][2]["data"]["amount"]=="448"
    fresh=c.get(url,headers=h).json()
    assert fresh["test_payment_succeeded"] and not fresh["payment_authorized"] and not fresh["gate_open"]
    assert c.post("/api/transactions/"+tid+"/cancel",headers=h,json={"reason":"stop"}).status_code==409
    assert c.get("/api/transactions/"+tid,headers=h).json()["state"]=="PAYMENT_UNAVAILABLE"
    monkeypatch.setenv("CARTPULSE_STRIPE_TEST_KEY","sk_test_other_fixture")
    assert c.get(url,headers=h).status_code==409

def test_uncertain_retry_and_mismatch(checkout,monkeypatch):
    c,h,t=checkout
    tid=t["transaction_id"]
    url="/api/transactions/"+tid+"/stripe-test"
    monkeypatch.setenv("CARTPULSE_ENABLE_STRIPE_TEST","1")
    monkeypatch.setenv("CARTPULSE_STRIPE_TEST_KEY","sk_test_fixture")
    keys=[]
    def provider(key,method,path,**kwargs):
        keys.append(kwargs["headers"]["Idempotency-Key"])
        if len(keys)==1: raise stripe_test.HTTPException(502,"timeout")
        return dict(id="pi_fixture",object="payment_intent",livemode=len(keys)==2,amount=448,currency="eur",metadata={"cartpulse_transaction_id":tid},status="requires_payment_method",amount_received=0)
    monkeypatch.setattr(stripe_test,"request_stripe",provider)
    assert c.post(url,headers=h).status_code==502
    assert c.post(url,headers=h).status_code==502
    assert c.post(url,headers=h).status_code==200
    assert len(set(keys))==1

def test_http_transport_contract(monkeypatch):
    seen=[]
    def handler(request):
        seen.append(request)
        return httpx.Response(200,json={"object":"payment_intent"})
    original=httpx.Client
    monkeypatch.setattr(stripe_test.httpx,"Client",lambda **kwargs:original(transport=httpx.MockTransport(handler),**kwargs))
    assert stripe_test.request_stripe("sk_test_fixture","POST","/payment_intents",data={"amount":"448"})["object"]=="payment_intent"
    assert str(seen[0].url)=="https://api.stripe.com/v1/payment_intents"
    assert seen[0].headers["Stripe-Version"]==stripe_test.VERSION
    assert b"amount=448" in seen[0].content


def enabled(monkeypatch):
    monkeypatch.setenv("CARTPULSE_ENABLE_STRIPE_TEST","1")
    monkeypatch.setenv("CARTPULSE_STRIPE_TEST_KEY","sk_test_fixture")
    monkeypatch.setenv("CARTPULSE_STRIPE_TEST_READER_ID","tmr_fixture")

def intent(tid,status="requires_payment_method",received=0):
    return dict(id="pi_fixture",object="payment_intent",livemode=False,amount=448,currency="eur",
        metadata={"cartpulse_transaction_id":tid},status=status,amount_received=received)

def test_reader_diagnostics(checkout,monkeypatch):
    c,h,t=checkout
    enabled(monkeypatch)
    tid=t["transaction_id"]
    url="/api/transactions/"+tid+"/stripe-test"
    calls=[]
    reader=dict(id="tmr_fixture",object="terminal.reader",livemode=False,status="online",device_type="simulated_wisepos_e",action=None,serial_number="private")
    def provider(key,method,path,**kwargs):
        calls.append((method,path))
        return reader if path.startswith("/terminal/readers/") else intent(tid)
    monkeypatch.setattr(stripe_test,"request_stripe",provider)
    assert c.get(url+"/reader",headers=h).status_code==409
    assert c.post(url,headers=h).status_code==200
    assert c.get(url+"/reader").status_code==401
    result=c.get(url+"/reader",headers=h).json()
    assert result["reader_status_check_passed"] and not result["payment_authorized"]
    assert "serial_number" not in result
    assert calls[-1]==("GET","/terminal/readers/tmr_fixture")
    reader["action"]={"type":"process_payment_intent"}
    assert not c.get(url+"/reader",headers=h).json()["reader_status_check_passed"]
    reader["livemode"]=True
    assert c.get(url+"/reader",headers=h).status_code==502

def test_cancel_after_uncertain_response(checkout,monkeypatch):
    c,h,t=checkout
    enabled(monkeypatch)
    tid=t["transaction_id"]
    base="/api/transactions/"+tid
    url=base+"/stripe-test"
    calls=[]
    canceled=False
    def provider(key,method,path,**kwargs):
        nonlocal canceled
        calls.append((method,path,kwargs))
        if path.endswith("/cancel"):
            canceled=True
            assert kwargs["headers"]["Idempotency-Key"]=="cartpulse-cancel-"+tid
            raise stripe_test.HTTPException(502,"lost response")
        return intent(tid,"canceled" if canceled else "requires_payment_method")
    monkeypatch.setattr(stripe_test,"request_stripe",provider)
    assert c.post(url,headers=h).status_code==200
    assert c.post(url+"/cancel",headers=h).status_code==502
    assert c.get(base,headers=h).json()["state"]=="PAYMENT_UNAVAILABLE"
    result=c.post(url+"/cancel",headers=h).json()
    assert result["local_state"]=="CANCELLED" and result["provider_status"]=="canceled"
    assert not result["gate_open"] and not result["payment_authorized"]
    n=len(calls)
    assert c.post(url+"/cancel",headers=h).json()==result and len(calls)==n
    tx=c.get(base,headers=h).json()
    assert [e["event_type"] for e in tx["events"]].count("STRIPE_TEST_CANCELLED")==1
    assert [e["event_type"] for e in tx["events"]].count("TRANSACTION_CANCELLED")==1

@pytest.mark.parametrize("status,received",[("succeeded",448),("processing",0),("requires_capture",0),("canceled",1)])
def test_cancel_fail_closed(checkout,monkeypatch,status,received):
    c,h,t=checkout
    enabled(monkeypatch)
    tid=t["transaction_id"]
    base="/api/transactions/"+tid
    url=base+"/stripe-test"
    calls=[]
    def provider(key,method,path,**kwargs):
        calls.append((method,path))
        return intent(tid,status,received) if method=="GET" else intent(tid)
    monkeypatch.setattr(stripe_test,"request_stripe",provider)
    assert c.post(url,headers=h).status_code==200
    assert c.post(url+"/cancel",headers=h).status_code in (409,502)
    assert c.get(base,headers=h).json()["state"]=="PAYMENT_UNAVAILABLE"
    assert not any(path.endswith("/cancel") for _,path in calls)

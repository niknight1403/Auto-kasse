import csv
import json
import pytest
from fastapi.testclient import TestClient
from cartpulse.catalog_import import COLUMNS, from_csv, write_snapshot, load_snapshot, configured_catalog, gtin_valid
from cartpulse.engine import CartPulseGateEngine
from cartpulse.simulator import sample
from cartpulse import api

def row(**overrides):
    data=dict(sku_id="SKU-MILK-01",gtin_ean="4006381333931",name="Pilot milk",category="Food",unit_price_cents=259,vat_rate_bps=700,pfand_cents=0,nominal_weight_g=1035,weight_tolerance_g=18,promo_type="NONE",promo_value=0)
    data.update(overrides)
    return data

def csv_file(tmp_path,rows):
    path=tmp_path/"catalog.csv"
    with path.open("w",encoding="utf-8",newline="") as stream:
        writer=csv.DictWriter(stream,fieldnames=COLUMNS)
        writer.writeheader()
        writer.writerows(rows)
    return path

def test_round_trip(tmp_path,monkeypatch):
    items=from_csv(csv_file(tmp_path,[row(),row(sku_id="SKU-BREAD-01",gtin_ean="012345678905",name="Pilot bread",nominal_weight_g=750,unit_price_cents=399)]))
    path=tmp_path/"catalog.json"
    digest=write_snapshot(items,path)
    assert len(digest)==64
    assert gtin_valid("4006381333931") and gtin_valid("012345678905")
    assert not gtin_valid("4006381333932")
    monkeypatch.setenv("CARTPULSE_CATALOG_FILE",str(path))
    catalog=configured_catalog()
    assert catalog.get("SKU-MILK-01").unit_price_cents==259
    d=CartPulseGateEngine(catalog).process_gate_pass(sample())
    assert d["grand_total_cents"]==658 and not d["payment_authorized"]
    doc=json.loads(path.read_text())
    doc["items"][0]["unit_price_cents"]+=1
    path.write_text(json.dumps(doc))
    with pytest.raises(ValueError,match="checksum"): load_snapshot(path)

@pytest.mark.parametrize("bad",[{"gtin_ean":"4006381333932"},{"unit_price_cents":-1},{"vat_rate_bps":500},{"promo_type":"PERCENT_OFF","promo_value":0},{"sku_id":"bad sku"},{"name":" "}])
def test_bad_row(tmp_path,bad):
    with pytest.raises(ValueError): from_csv(csv_file(tmp_path,[row(**bad)]))

def test_duplicates(tmp_path):
    with pytest.raises(ValueError,match="Duplicate"): from_csv(csv_file(tmp_path,[row(),row(sku_id="OTHER",gtin_ean="04006381333931")]))
    with pytest.raises(ValueError,match="Duplicate"): from_csv(csv_file(tmp_path,[row(),row(gtin_ean="012345678905")]))

def test_configured_missing_fails_closed(tmp_path,monkeypatch):
    monkeypatch.setenv("CARTPULSE_CATALOG_FILE",str(tmp_path/"missing.json"))
    with pytest.raises(FileNotFoundError): configured_catalog()

def test_demo_isolation_and_stored_price(tmp_path,monkeypatch):
    items=from_csv(csv_file(tmp_path,[row(),row(sku_id="SKU-BREAD-01",gtin_ean="012345678905",nominal_weight_g=750,unit_price_cents=399)]))
    path=tmp_path/"catalog.json"
    digest=write_snapshot(items,path)
    monkeypatch.setenv("CARTPULSE_CATALOG_FILE",str(path))
    monkeypatch.setenv("CARTPULSE_DB",str(tmp_path/"pilot.sqlite3"))
    monkeypatch.setattr(api,"engine",CartPulseGateEngine(configured_catalog()))
    c=TestClient(api.app,base_url="http://localhost:8000")
    assert c.get("/api/catalog/info").json()["sha256"]==digest
    g=sample().model_dump(mode="json")
    r=c.post("/api/gate-pass",json=g)
    assert r.status_code==200
    d=r.json()
    assert d["grand_total_cents"]==658 and d["catalog_sha256"]==digest
    assert d["catalog_source"]=="merchant_snapshot"
    demo=c.post("/api/simulate/normal").json()
    assert demo["grand_total_cents"]==448 and demo["catalog_source"]=="sample"
    monkeypatch.setattr(api,"engine",api.demo_engine)
    assert c.post("/api/gate-pass",json=g).json()==d

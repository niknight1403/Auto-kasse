import sqlite3
from pathlib import Path
import pytest
from fastapi.testclient import TestClient
from cartpulse.api import app
from cartpulse.recovery import copy_database,sha256

def test_full_restore(tmp_path,monkeypatch):
    db=tmp_path/"active.sqlite3"
    monkeypatch.setenv("CARTPULSE_DB",str(db))
    token="test-only-"+"x"*32
    monkeypatch.setenv("CARTPULSE_OPERATOR_TOKEN",token)
    h={"X-Operator-Token":token}
    c=TestClient(app,base_url="http://localhost:8000")
    # Keep a WAL connection open throughout the online backup.
    conn=sqlite3.connect(db)
    try:
        conn.execute("PRAGMA journal_mode=WAL")
        p=c.post("/api/simulate/normal").json()
        tx=c.post("/api/transactions",headers=h,json={"pass_id":p["pass_id"]}).json()
        url="/api/transactions/"+tx["transaction_id"]
        before=c.get(url+"/pilot-receipt",headers=h).json()
        backup=tmp_path/"backup.sqlite3"
        info=copy_database(db,backup)
        assert info["integrity_checked"] and info["sha256"]==sha256(backup)
        assert backup.stat().st_mode & 0o077==0
        assert c.post(url+"/cancel",headers=h,json={"reason":"After backup"}).status_code==200
        restored=tmp_path/"restored.sqlite3"
        copy_database(backup,restored,info["sha256"])
        monkeypatch.setenv("CARTPULSE_DB",str(restored))
        assert c.get(url,headers=h).json()==tx
        assert c.get(url+"/pilot-receipt",headers=h).json()==before
        with pytest.raises(ValueError): copy_database(backup,restored,info["sha256"])
        with pytest.raises(ValueError): copy_database(db,db)
        with pytest.raises(ValueError,match="checksum"): copy_database(backup,tmp_path/"bad.sqlite3","0"*64)
        assert not (tmp_path/"bad.sqlite3").exists()
    finally: conn.close()

def test_corrupt_backup_rejected(tmp_path):
    source=tmp_path/"corrupt.sqlite3"
    source.write_bytes(b"not a database")
    target=tmp_path/"target.sqlite3"
    with pytest.raises(sqlite3.Error): copy_database(source,target)
    assert not target.exists()
    assert not list(tmp_path.glob(".cartpulse-recovery-*"))

def test_dashboard_headers():
    c=TestClient(app,base_url="http://localhost:8000")
    r=c.get("/")
    assert r.status_code==200
    assert r.headers["x-frame-options"]=="DENY"
    assert r.headers["referrer-policy"]=="no-referrer"
    assert "frame-ancestors 'none'" in r.headers["content-security-policy"]
    assert "connect-src 'self'" in r.headers["content-security-policy"]
    assert r.headers["cache-control"]=="no-store"

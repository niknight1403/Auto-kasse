"""Local operator backup utility. Never overwrites an existing database."""
import argparse
from contextlib import closing
import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3
import tempfile

def sha256(path):
    digest=hashlib.sha256()
    with Path(path).open("rb") as stream:
        for chunk in iter(lambda:stream.read(1024*1024),b""):
            digest.update(chunk)
    return digest.hexdigest()

def validate(conn):
    if conn.execute("PRAGMA integrity_check").fetchall()!=[("ok",)]:
        raise ValueError("Database integrity check failed")
    if conn.execute("PRAGMA foreign_key_check").fetchone():
        raise ValueError("Database foreign key check failed")
    tables={row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    if "passes" not in tables:
        raise ValueError("Not a CartPulse pilot database")

def readonly(path):
    return sqlite3.connect(Path(path).resolve(strict=True).as_uri()+"?mode=ro",uri=True,timeout=10)

def copy_database(source,destination,expected_sha256=None):
    source=Path(source).resolve(strict=True)
    destination=Path(destination).absolute()
    if not source.is_file() or source==destination.resolve() or destination.exists() or destination.is_symlink():
        raise ValueError("Source must exist and destination must be a new file")
    if not destination.parent.is_dir():
        raise ValueError("Destination directory must already exist")
    if expected_sha256 is not None:
        if not re.fullmatch(r"[a-f0-9]{64}",expected_sha256) or sha256(source)!=expected_sha256:
            raise ValueError("Backup checksum mismatch")
    fd,temporary=tempfile.mkstemp(prefix=".cartpulse-recovery-",dir=destination.parent)
    os.close(fd)
    tmp=Path(temporary)
    try:
        with closing(readonly(source)) as src,closing(sqlite3.connect(tmp,timeout=10)) as dst:
            # SQLite backup API captures a consistent snapshot including committed WAL data.
            src.backup(dst,pages=128,sleep=.05)
            validate(dst)
        if expected_sha256 is not None and sha256(source)!=expected_sha256:
            raise ValueError("Backup changed during recovery")
        with tmp.open("rb") as stream:
            os.fsync(stream.fileno())
        result={"sha256":sha256(tmp),"bytes":tmp.stat().st_size,"integrity_checked":True,"pilot_only":True}
        # Atomic publication without replacing an existing file.
        os.link(tmp,destination)
        return result
    finally:
        tmp.unlink(missing_ok=True)

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest="command",required=True)
    for name in ("backup","restore"):
        p=sub.add_parser(name)
        p.add_argument("source")
        p.add_argument("destination")
        if name=="restore": p.add_argument("--sha256",required=True)
    args=parser.parse_args()
    try:
        print(json.dumps(copy_database(args.source,args.destination,getattr(args,"sha256",None))))
    except (ValueError,OSError,sqlite3.Error) as exc:
        parser.exit(2,"Recovery operation rejected: "+str(exc)+"\n")

if __name__=="__main__":
    main()

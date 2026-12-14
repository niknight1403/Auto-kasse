import io
import os
from pathlib import Path
import subprocess
import tarfile
import pytest
from cartpulse.swarm_sandbox import materialize,check_candidate

def archive(name,kind=tarfile.REGTYPE):
    out=io.BytesIO()
    with tarfile.open(fileobj=out,mode="w") as t:
        entry=tarfile.TarInfo(name)
        entry.type=kind
        entry.size=3 if kind==tarfile.REGTYPE else 0
        if kind==tarfile.SYMTYPE:entry.linkname="/etc/passwd"
        t.addfile(entry,io.BytesIO(b"abc") if entry.size else None)
    return out.getvalue()

def test_archive_rejects_traversal_and_links(tmp_path):
    materialize(tmp_path,archive("docs/a.md"))
    assert (tmp_path/"docs/a.md").read_bytes()==b"abc"
    for name,kind in [("../escape",tarfile.REGTYPE),("/etc/passwd",tarfile.REGTYPE),("link",tarfile.SYMTYPE)]:
        with pytest.raises(ValueError):materialize(tmp_path,archive(name,kind))

@pytest.mark.skipif(os.getenv("CARTPULSE_SWARM_SANDBOX_TEST")!="1",reason="Requires explicitly prepared local Docker image")
def test_real_candidate_container():
    root=Path(__file__).resolve().parents[1]
    raw=subprocess.run(["git","-C",str(root),"archive","--format=tar","HEAD"],check=True,capture_output=True).stdout
    before=(root/"README.md").read_text()
    report=check_candidate(raw,{"path":"README.md","replacement":before+"\n<!-- isolated test candidate -->\n"},lambda:None)
    assert report["passed"] and len(report["runs"])==2 and not report["full_ci_verified"]
    assert (root/"README.md").read_text()==before


@pytest.mark.skipif(os.getenv("CARTPULSE_SWARM_SANDBOX_TEST")!="1",reason="Requires explicitly prepared local Docker image")
def test_real_reviewed_code_candidate_container():
    import ast
    from cartpulse.swarm_review import CODE_PATH,review
    root=Path(__file__).resolve().parents[1]
    raw=subprocess.run(["git","-C",str(root),"archive","--format=tar","HEAD"],check=True,capture_output=True).stdout
    before=(root/CODE_PATH).read_text()
    function=next(n for n in ast.parse(before).body if isinstance(n,ast.FunctionDef) and n.name=="calculate_roi")
    assignment=next(n for n in function.body if isinstance(n,ast.Assign) and isinstance(n.targets[0],ast.Name) and n.targets[0].id=="carts")
    expr=ast.get_source_segment(before,assignment.value)
    candidate=before.replace(expr,"("+expr+")+0",1)
    assert review(CODE_PATH,before,candidate)["symbolic_equivalence"]
    report=check_candidate(raw,{"path":CODE_PATH,"replacement":candidate},lambda:None)
    assert report["passed"] and len(report["runs"])==2 and not report["full_ci_verified"]
    assert (root/CODE_PATH).read_text()==before


@pytest.mark.skipif(os.getenv("CARTPULSE_SWARM_SANDBOX_TEST")!="1",reason="Requires explicitly prepared local Docker image")
def test_real_multi_file_workspace():
    root=Path(__file__).resolve().parents[1]
    raw=subprocess.run(["git","-C",str(root),"archive","--format=tar","HEAD"],check=True,capture_output=True).stdout
    paths=["src/cartpulse/economics.py","src/cartpulse/intelligence.py"]
    originals={p:(root/p).read_text() for p in paths}
    candidate={"changes":[{"path":p,"replacement":v+"\n# Private coordinated candidate fixture\n"} for p,v in originals.items()],"summary":"Two real file changes"}
    report=check_candidate(raw,candidate,lambda:None)
    assert report["passed"] and len(report["runs"])==2
    assert all((root/p).read_text()==v for p,v in originals.items())

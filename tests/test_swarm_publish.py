import httpx
import json
import pytest
from cartpulse.swarm_publish import Publisher,REPO,safe_document

BASE="a"*40
HEAD="b"*40
TREE="c"*40
BLOB="d"*40
NEW_TREE="e"*40
MERGE="f"*40
DIGEST="1"*64
TASK={"run_id":"12345678-1234-1234-1234-123456789abc","sprint":1,"settings":{"auto_merge":True,"pilot_release":True}}
BRANCH="swarm/"+TASK["run_id"]+"/1-"+DIGEST[:12]
PROPOSAL={"path":"README.md","replacement":"# New docs\n","summary":"Update"}
EVIDENCE={"proposal_sha256":DIGEST,"local_checks":{"passed":True,"runs":[{"run":1,"exit_code":0},{"run":2,"exit_code":0}]}}

def provider(*,ci="success",head=HEAD):
    calls=[]
    def handler(req):
        calls.append((req.method,req.url.path,str(req.url.query)))
        path=req.url.path.removeprefix("/repos/"+REPO)
        if path=="/git/ref/heads/main": value={"object":{"sha":BASE}}
        elif path=="/git/commits/"+BASE:value={"tree":{"sha":TREE}}
        elif path=="/git/blobs":value={"sha":BLOB}
        elif path=="/git/trees":value={"sha":NEW_TREE}
        elif path=="/git/commits":value={"sha":HEAD}
        elif path=="/git/refs":value={"ref":"refs/heads/"+BRANCH}
        elif path=="/pulls":value={"number":22}
        elif path.startswith("/actions/workflows/"):
            value={"workflow_runs":[{"id":42,"head_sha":HEAD,"event":req.url.params["event"],"head_branch":BRANCH,
                "head_repository":{"full_name":REPO},"status":"completed","conclusion":ci}]}
        elif path=="/pulls/22":
            value={"state":"open","draft":False,"mergeable":True,"head":{"sha":head,"ref":BRANCH},"base":{"sha":BASE,"ref":"main"}}
        elif path=="/pulls/22/files":value=[{"filename":"README.md","status":"modified"}]
        elif path=="/actions/runs/42/artifacts":value={"artifacts":[{"id":99,"name":"Auto-kasse-2.1.0-pilot.1-debug","expired":False}]}
        elif path=="/pulls/22/merge":
            assert json.loads(req.content)["sha"]==HEAD
            value={"merged":True,"sha":MERGE}
        else: return httpx.Response(404)
        return httpx.Response(200,json=value)
    return handler,calls

def test_scoped_publisher_contract():
    handler,calls=provider()
    records=[]
    with httpx.Client(transport=httpx.MockTransport(handler)) as c:
        result=Publisher(c).publish(TASK,BASE,PROPOSAL,EVIDENCE,lambda:None,records.append)
    assert result["merged"] and result["merge_sha"]==MERGE
    assert len(result["checks"])==4 and result["pilot_apk"]["artifact_id"]==99
    assert records[0]["ref_creation_pending"] and records[-1]["merged"]
    assert not safe_document("src/cartpulse/api.py")
    assert not safe_document("docs/../README.md")
    assert not safe_document(".github/workflows/pilot.yml")

@pytest.mark.parametrize("kwargs",[{"ci":"failure"},{"head":"0"*40}])
def test_never_merge_red_or_changed_head(kwargs):
    handler,calls=provider(**kwargs)
    with httpx.Client(transport=httpx.MockTransport(handler)) as c:
        with pytest.raises(ValueError):
            Publisher(c).publish(TASK,BASE,PROPOSAL,EVIDENCE,lambda:None,lambda r:None)
    assert not any(method=="PUT" for method,_,_ in calls)

def test_reject_executable_before_network():
    handler,calls=provider()
    with httpx.Client(transport=httpx.MockTransport(handler)) as c:
        with pytest.raises(ValueError):
            Publisher(c).publish(TASK,BASE,{"path":"src/cartpulse/api.py","replacement":"x"},EVIDENCE,lambda:None,lambda r:None)
    assert not calls

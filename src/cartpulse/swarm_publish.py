"""Trusted publisher for documentation-only changes.

Executable candidates remain private pending independent review. No workflow,
test, payment, fiscal or security code can be published by this adapter.
"""
import base64
import hashlib
import re
import time
import httpx

REPO="niknight1403/Auto-kasse"
API="https://api.github.com/repos/"+REPO
SHA=re.compile(r"[a-f0-9]{40}")

def safe_document(path):
    return isinstance(path,str) and (path=="README.md" or re.fullmatch(r"docs/[A-Za-z0-9_-]+\.md",path) is not None)

def get_sha(data):
    sha=data.get("sha")
    if not isinstance(sha,str) or not SHA.fullmatch(sha): raise ValueError("Invalid GitHub object SHA")
    return sha

class Publisher:
    def __init__(self,client): self.client=client

    def request(self,method,path,**kwargs):
        r=self.client.request(method,API+path,**kwargs)
        r.raise_for_status()
        return r.json()

    def main(self):
        return get_sha(self.request("GET","/git/ref/heads/main")["object"])

    def runs(self,head,branch,event,workflow):
        rows=self.request("GET","/actions/workflows/"+workflow+"/runs",
            params={"head_sha":head,"branch":branch,"event":event,"per_page":20})["workflow_runs"]
        matches=[r for r in rows if r.get("head_sha")==head and r.get("event")==event and r.get("head_branch")==branch
                 and (r.get("head_repository") or {}).get("full_name")==REPO]
        if not matches:return None
        row=max(matches,key=lambda r:r["id"])
        if row.get("status")!="completed":return None
        if row.get("conclusion")!="success":raise ValueError("Required CI workflow not green")
        return row["id"]

    def gates(self,head,branch):
        checks={}
        for workflow in ("android.yml","pilot.yml"):
            for event in ("push","pull_request"):
                run=self.runs(head,branch,event,workflow)
                if run is None:return None
                checks[workflow+":"+event]=run
        return checks

    def publish(self,task,base,proposal,evidence,checkpoint,record,*,wait_seconds=1800):
        path=proposal["path"]
        if not safe_document(path) or not evidence.get("local_checks",{}).get("passed"):
            raise ValueError("Documentation-only publication with two passing local checks required")
        if not SHA.fullmatch(base) or not re.fullmatch(r"[a-f0-9]{64}",evidence["proposal_sha256"]):
            raise ValueError("Invalid publication evidence")
        if not task["settings"]["auto_merge"]:raise ValueError("Auto-merge not requested")
        branch="swarm/"+task["run_id"]+"/"+str(task["sprint"])+"-"+evidence["proposal_sha256"][:12]
        if not re.fullmatch(r"swarm/[a-f0-9-]{36}/[0-9]{1,3}-[a-f0-9]{12}",branch):
            raise ValueError("Invalid branch")
        checkpoint()
        if self.main()!=base:raise ValueError("Main changed since candidate generation")
        commit=self.request("GET","/git/commits/"+base)
        tree=get_sha(commit["tree"])
        # Git objects are immutable; the only branch write is a new feature ref.
        checkpoint()
        blob=get_sha(self.request("POST","/git/blobs",json={"content":base64.b64encode(proposal["replacement"].encode()).decode(),"encoding":"base64"}))
        checkpoint()
        new_tree=get_sha(self.request("POST","/git/trees",json={"base_tree":tree,"tree":[{"path":path,"mode":"100644","type":"blob","sha":blob}]}))
        checkpoint()
        head=get_sha(self.request("POST","/git/commits",json={"message":"Swarm documentation candidate "+evidence["proposal_sha256"],"tree":new_tree,"parents":[base]}))
        checkpoint()
        record({"branch":branch,"head_sha":head,"ref_creation_pending":True})
        checkpoint()
        self.request("POST","/git/refs",json={"ref":"refs/heads/"+branch,"sha":head})
        record({"branch":branch,"head_sha":head,"ref_creation_pending":False})
        checkpoint()
        pr=self.request("POST","/pulls",json={"title":"Swarm sprint "+str(task["sprint"])+" – documentation","head":branch,"base":"main",
            "body":"Local candidate evidence SHA-256: "+evidence["proposal_sha256"]+"\nTwo isolated Python regression runs completed. No executable files changed."})
        number=pr["number"]
        if type(number) is not int or number<1:raise ValueError("Invalid pull request number")
        publication={"branch":branch,"head_sha":head,"pr_number":number,"pr_url":"https://github.com/"+REPO+"/pull/"+str(number)}
        record(publication)
        deadline=time.monotonic()+wait_seconds
        while time.monotonic()<deadline:
            checkpoint()
            checks=self.gates(head,branch)
            if checks:break
            time.sleep(20)
        else:raise ValueError("CI deadline expired; PR remains open")
        checkpoint()
        current=self.request("GET","/pulls/"+str(number))
        if current.get("state")!="open" or current.get("draft") or current.get("mergeable") is not True or current["head"]["sha"]!=head or current["head"]["ref"]!=branch or current["base"]["ref"]!="main" or current["base"]["sha"]!=base or self.main()!=base:
            raise ValueError("Pull request or main changed; manual review required")
        changed=self.request("GET","/pulls/"+str(number)+"/files",params={"per_page":100})
        if len(changed)!=1 or changed[0]["filename"]!=path or changed[0]["status"]!="modified":
            raise ValueError("Unexpected PR changes")
        apk=None
        if task["settings"]["pilot_release"]:
            artifacts=self.request("GET","/actions/runs/"+str(checks["android.yml:push"])+"/artifacts")["artifacts"]
            candidates=[a for a in artifacts if not a.get("expired") and re.fullmatch(r"Auto-kasse-[0-9A-Za-z.\-]+-debug",a.get("name",""))]
            if len(candidates)!=1 or type(candidates[0].get("id")) is not int:
                raise ValueError("Verified debug APK artifact missing")
            apk={"artifact_id":candidates[0]["id"],"name":candidates[0]["name"],"run_id":checks["android.yml:push"],
                 "url":"https://github.com/"+REPO+"/actions/runs/"+str(checks["android.yml:push"])+"#artifacts"}
        checkpoint()
        # GitHub rejects a changed PR head. Never direct-push, force-push or modify protection.
        merged=self.request("PUT","/pulls/"+str(number)+"/merge",json={"sha":head,"merge_method":"merge"})
        if merged.get("merged") is not True:raise ValueError("GitHub did not confirm merge")
        result={**publication,"checks":checks,"merge_sha":get_sha(merged),"pilot_apk":apk,"merged":True}
        record(result)
        return result

def client(token):
    if not token or len(token)<20:raise ValueError("Scoped GitHub token required")
    return httpx.Client(timeout=20,trust_env=False,follow_redirects=False,headers={
        "Authorization":"Bearer "+token,"Accept":"application/vnd.github+json","X-GitHub-Api-Version":"2022-11-28"})

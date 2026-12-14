"""Deterministic role objectives and bounded, non-executable project memory."""
import json
import re

PHASES=("Inventory and baseline","Architecture and interfaces","Input validation and failure handling",
    "Feature implementation","Cross-component consistency","Performance and resource bounds",
    "Security and privacy review","Regression coverage","Recovery and operational readiness","Release readiness")
OBJECTIVES={
    "MasterAgent":"Prioritize concrete remaining work against the user's goal; document verifiable acceptance criteria.",
    "Architect":"Improve component boundaries, data contracts and fail-closed behavior.",
    "VisionAI":"Improve local product recognition, uncertainty handling and independent evaluation.",
    "Hardware":"Improve camera and scale reconciliation, diagnostics and error handling.",
    "Android":"Improve mobile usability, lifecycle and accessibility without bypassing local safety controls.",
    "Backend":"Improve scenario calculations, catalog integrity and retail planning.",
    "Payment":"Review test-only payment behavior and document missing provider acceptance; never enable live charges.",
    "Security":"Review privacy, recovery and audit evidence; never claim certified fiscal compliance.",
    "Quality":"Improve independent regression coverage without weakening existing checks.",
    "Release":"Review evidence, reproducibility and remaining pilot release blockers.",
}
MEMORY_LIMIT=12

def objective(number,role):
    if not 1<=number<=100 or role not in OBJECTIVES: raise ValueError("Invalid sprint objective")
    wave=(number-1)//10
    return {"wave":wave+1,"phase":PHASES[wave],"role_objective":OBJECTIVES[role],
        "acceptance":"Actual change and passing local regression evidence; unpublished changes are not integrated."}

def safe_hash(value,length):
    return value if isinstance(value,str) and re.fullmatch(r"[a-f0-9]{"+str(length)+r"}",value) else None

def recall(c,run_id,before,*,limit=MEMORY_LIMIT):
    # Only the fixed CartPulse project DB; never load another repo, source contents,
    # credentials, free-form model instructions, or unverified worker messages.
    limit=max(1,min(MEMORY_LIMIT,limit))
    rows=c.execute("""SELECT s.run_id,s.number,s.role,s.state,s.evidence
        FROM swarm_sprints s JOIN swarm_runs r ON r.id=s.run_id
        WHERE s.state IN ('PROPOSAL_READY','MERGED','BLOCKED')
          AND (s.run_id<>? OR s.number<?)
        ORDER BY r.created_at DESC,s.number DESC LIMIT ?""",(run_id,before,limit)).fetchall()
    result=[]
    for rid,n,role,state,raw in rows:
        try: e=json.loads(raw) if raw else {}
        except (ValueError,TypeError):e={}
        if not isinstance(e,dict):e={}
        paths=e.get("paths")
        if not isinstance(paths,list): paths=[e.get("path")]
        paths=sorted({p for p in paths[:3] if isinstance(p,str) and re.fullmatch(r"[A-Za-z0-9_/-]+\.[A-Za-z0-9]+",p) and len(p)<=200 and ".." not in p})
        pub=e.get("publication") if isinstance(e.get("publication"),dict) else {}
        result.append({"run_id":rid,"sprint":n,"role":role,"state":state,
            "base_commit":safe_hash(e.get("base_commit"),40),
            "proposal_sha256":safe_hash(e.get("proposal_sha256"),64),
            "paths":paths,"merge_sha":safe_hash(pub.get("merge_sha"),40) if state=="MERGED" else None,
            "recorded_integrated":state=="MERGED",
            "source_must_be_rechecked":True})
    return result

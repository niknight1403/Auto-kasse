"""Private candidate bundles. Paths are limited to existing reviewed source context."""
import difflib
from pathlib import PurePosixPath
import re

MAX_FILES=3
MAX_FILE=24000
MAX_TOTAL=60000

def replacements(proposal):
    if not isinstance(proposal,dict): raise ValueError("Invalid candidate")
    if "changes" in proposal:
        if set(proposal)-{"changes","summary"}: raise ValueError("Unexpected bundle fields")
        items=proposal["changes"]
        if not isinstance(items,list) or not 2<=len(items)<=MAX_FILES:
            raise ValueError("Bundle requires two to three files")
    else:
        if set(proposal)-{"path","replacement","summary"} or not {"path","replacement"}<=set(proposal):
            raise ValueError("Invalid single candidate")
        items=[{"path":proposal["path"],"replacement":proposal["replacement"]}]
    seen=set();total=0
    for item in items:
        if not isinstance(item,dict) or set(item)!={"path","replacement"}:
            raise ValueError("Invalid change")
        path=item["path"];source=item["replacement"]
        if not isinstance(path,str) or not re.fullmatch(r"[A-Za-z0-9_./-]{1,200}",path):
            raise ValueError("Invalid source path")
        p=PurePosixPath(path)
        if p.is_absolute() or str(p)!=path or any(x.startswith(".") for x in p.parts) or p.suffix not in (".py",".java",".xml",".md",".txt"):
            raise ValueError("Unsafe source path")
        if path in seen: raise ValueError("Duplicate candidate path")
        if any(s in path.lower() for s in ("swarm","secret","credential","token","keystore","conftest","__init__")):
            raise ValueError("Protected candidate path")
        if not isinstance(source,str) or not source.strip() or "\x00" in source:
            raise ValueError("Invalid source content")
        size=len(source.encode("utf-8"))
        if size>MAX_FILE: raise ValueError("Candidate file exceeds bound")
        total+=size;seen.add(path)
    if total>MAX_TOTAL: raise ValueError("Candidate exceeds aggregate bound")
    return sorted(items,key=lambda x:x["path"])

def validate(data,files):
    if not isinstance(data,dict) or set(data) not in ({"path","replacement","summary"},{"changes","summary"}):
        raise ValueError("Invalid proposal structure")
    summary=data["summary"]
    if not isinstance(summary,str) or not summary.strip() or len(summary)>1000:
        raise ValueError("Invalid proposal summary")
    items=replacements(data)
    for item in items:
        path=item["path"]
        if path not in files: raise ValueError("Candidate outside supplied role context")
        if item["replacement"]==files[path]: raise ValueError("Unchanged candidate file")
    if len(items)==1:
        return {**items[0],"summary":summary}
    return {"changes":items,"summary":summary}

def unified_diff(proposal,files):
    chunks=[]
    for item in replacements(proposal):
        p=item["path"]
        chunks.extend(difflib.unified_diff(files[p].splitlines(keepends=True),
            item["replacement"].splitlines(keepends=True),fromfile="a/"+p,tofile="b/"+p))
    diff="".join(chunks)
    if not diff: raise ValueError("Empty candidate diff")
    return diff

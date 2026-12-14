"""Deterministic independent review for a deliberately narrow code-publication class.

Only an algebraically equivalent integer expression in the scenario-only ROI
calculator may be auto-published. All other executable proposals require review.
No candidate code is imported or executed by this reviewer.
"""
import ast
import hashlib

CODE_PATH="src/cartpulse/economics.py"
POLICY="roi-integer-refactor-v1"
LIMIT=24000
FIELDS={
    "carts":{"s.carts_per_day","s.operating_days_per_month"},
    "staff_seconds":{"carts","s.baseline_staff_seconds_per_cart","s.pilot_staff_seconds_per_cart"},
    "net":{"labor_cents","s.monthly_incremental_cost_cents"},
    "cumulative":{"net","s.horizon_months","s.capex_cents"},
}

def digest(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()

def tree(text):
    if not isinstance(text,str) or not text.isascii() or len(text)>LIMIT or any(ord(ch)<32 and ch not in "\n\t" for ch in text):
        raise ValueError("ASCII source and bounded size required")
    if any("coding" in line and "#" in line for line in text.splitlines()[:2]):
        raise ValueError("Encoding directive forbidden")
    return ast.parse(text,type_comments=True)

def normalized(poly):
    result={k:v for k,v in poly.items() if v}
    if len(result)>32 or any(len(k)>4 or abs(v)>10**12 for k,v in result.items()):
        raise ValueError("Symbolic complexity limit")
    return result

def add(a,b,sign=1):
    out=dict(a)
    for k,v in b.items(): out[k]=out.get(k,0)+sign*v
    return normalized(out)

def mul(a,b):
    out={}
    for ka,va in a.items():
        for kb,vb in b.items():
            key=tuple(sorted(ka+kb))
            out[key]=out.get(key,0)+va*vb
    return normalized(out)

def polynomial(node,allowed):
    if sum(1 for _ in ast.walk(node))>48:
        raise ValueError("Expression complexity limit")
    def visit(n):
        if isinstance(n,ast.Constant) and type(n.value) is int and abs(n.value)<=10000:
            return normalized({():n.value})
        if isinstance(n,ast.Name) and n.id in allowed:
            return {(n.id,):1}
        if isinstance(n,ast.Attribute) and isinstance(n.value,ast.Name) and n.value.id=="s" and "s."+n.attr in allowed:
            return {("s."+n.attr,):1}
        if isinstance(n,ast.UnaryOp) and isinstance(n.op,(ast.UAdd,ast.USub)):
            p=visit(n.operand)
            return p if isinstance(n.op,ast.UAdd) else {k:-v for k,v in p.items()}
        if isinstance(n,ast.BinOp):
            if not isinstance(n.op,(ast.Add,ast.Sub,ast.Mult)):
                raise ValueError("Operator outside integer review policy")
            a,b=visit(n.left),visit(n.right)
            if isinstance(n.op,ast.Mult): return mul(a,b)
            return add(a,b,-1 if isinstance(n.op,ast.Sub) else 1)
        raise ValueError("Expression outside integer review policy")
    return visit(node)

def extract(t):
    matches=[n for n in t.body if isinstance(n,ast.FunctionDef) and n.name=="calculate_roi"]
    if len(matches)!=1: raise ValueError("Expected unique ROI function")
    result={}
    for n in matches[0].body:
        if isinstance(n,ast.Assign) and len(n.targets)==1 and isinstance(n.targets[0],ast.Name) and n.targets[0].id in FIELDS:
            name=n.targets[0].id
            if name in result: raise ValueError("Duplicate reviewed assignment")
            result[name]=n
    if set(result)!=set(FIELDS): raise ValueError("Unexpected ROI source structure")
    return result

def review(path,original,replacement):
    if path!=CODE_PATH: raise ValueError("Executable file outside auto-publication scope")
    before,after=tree(original),tree(replacement)
    a,b=extract(before),extract(after)
    changed=[name for name in FIELDS if ast.dump(a[name].value)!=ast.dump(b[name].value)]
    if len(changed)!=1: raise ValueError("Exactly one reviewed arithmetic assignment must change")
    name=changed[0]
    if polynomial(a[name].value,FIELDS[name])!=polynomial(b[name].value,FIELDS[name]):
        raise ValueError("Arithmetic equivalence not proven")
    # Replace only the reviewed expression, then compare the entire remaining AST.
    a[name].value=ast.Constant(value=0)
    b[name].value=ast.Constant(value=0)
    if ast.dump(before)!=ast.dump(after):
        raise ValueError("Unreviewed source changes")
    return {"policy":POLICY,"approved":True,"path":path,"assignment":name,
        "original_sha256":digest(original),"replacement_sha256":digest(replacement),
        "symbolic_equivalence":True,"human_review":False}

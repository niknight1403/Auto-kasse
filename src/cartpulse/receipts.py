"""Non-fiscal pilot documents from stored transaction snapshots.

No proof of payment, certified TSE, tax export or live receipt.
"""
from contextlib import closing
import hashlib
import json
from fastapi import APIRouter, Header, HTTPException
from fastapi.responses import PlainTextResponse
from .transactions import authorize, schema, get

DISCLAIMER="TESTBELEG - KEIN KASSENBON - KEIN ZAHLUNGSNACHWEIS"

def cents(value):
    if type(value) is not int or value<0:
        raise HTTPException(409,"Invalid stored monetary amount")
    return value

def clean(value):
    if not isinstance(value,str):
        raise HTTPException(409,"Invalid stored text")
    return " ".join(value.split())

def receipt(tx):
    snap=tx["snapshot"]
    lines=[]
    for item in snap["line_items"]:
        qty=item["quantity"]
        if type(qty) is not int or qty<=0:
            raise HTTPException(409,"Invalid stored quantity")
        unit=cents(item["unit_price_cents"])
        subtotal=cents(item["subtotal_cents"])
        discount=cents(item["discount_cents"])
        deposit=cents(item["pfand_total_cents"])
        total=cents(item["line_total_cents"])
        vat=cents(item["vat_amount_cents"])
        rate=item["vat_rate_bps"]
        if rate not in (700,1900) or subtotal!=qty*unit or discount>subtotal or total!=subtotal-discount+deposit or vat>total:
            raise HTTPException(409,"Inconsistent stored item pricing")
        lines.append(dict(sku_id=clean(item["sku_id"]),name=clean(item["name"]),quantity=qty,unit_price_cents=unit,subtotal_cents=subtotal,discount_cents=discount,deposit_cents=deposit,total_cents=total,vat_rate_bps=rate,illustrative_vat_cents=vat))
    totals={key:sum(line[key] for line in lines) for key in ("subtotal_cents","discount_cents","deposit_cents","total_cents")}
    if not lines or totals["total_cents"]!=cents(tx["total_cents"]) or totals["total_cents"]!=cents(snap["grand_total_cents"]):
        raise HTTPException(409,"Inconsistent stored transaction total")
    for key,snapshot_key in (("subtotal_cents","merchandise_subtotal_cents"),("discount_cents","total_discount_cents"),("deposit_cents","total_pfand_cents")):
        if totals[key]!=cents(snap[snapshot_key]):
            raise HTTPException(409,"Inconsistent stored transaction components")
    vat={str(rate):sum(l["illustrative_vat_cents"] for l in lines if l["vat_rate_bps"]==rate) for rate in (700,1900)}
    if vat["700"]!=cents(snap["vat_7_cents"]) or vat["1900"]!=cents(snap["vat_19_cents"]):
        raise HTTPException(409,"Inconsistent stored VAT totals")
    return dict(schema_version=1,document_id="PILOT-"+tx["transaction_id"],transaction_id=tx["transaction_id"],created_at=tx["created_at"],state=tx["state"],source=tx["source"],catalog_sha256=snap["catalog_sha256"],currency="EUR",lines=lines,totals=totals,illustrative_vat_by_rate_bps=vat,disclaimer=DISCLAIMER,pilot_only=True,fiscal_receipt=False,tse_status="NOT_CONFIGURED",payment_authorized=False,gate_open=False)

def fingerprint(document):
    raw=json.dumps(document,sort_keys=True,ensure_ascii=False,separators=(",",":"),allow_nan=False).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()

def money(value):
    return f"{value//100},{value%100:02d} EUR"

def render_text(d):
    out=[DISCLAIMER,"CartPulse AI - lokaler Pilot",d["document_id"],"Erstellt: "+d["created_at"],"Status: "+d["state"],"Quelle: "+d["source"],""]
    for l in d["lines"]:
        out.append(f'{l["quantity"]} x {l["name"]} | {money(l["unit_price_cents"])} | {money(l["total_cents"])}')
        if l["discount_cents"]: out.append("  Rabatt: "+money(l["discount_cents"]))
        if l["deposit_cents"]: out.append("  Pfand: "+money(l["deposit_cents"]))
    out.extend(["","Test-Warenwert: "+money(d["totals"]["total_cents"]),
                "Illustrative MwSt. 7 %: "+money(d["illustrative_vat_by_rate_bps"]["700"]),
                "Illustrative MwSt. 19 %: "+money(d["illustrative_vat_by_rate_bps"]["1900"]),
                "TSE nicht eingerichtet. Keine Zahlung bestaetigt.",
                "Dokument-SHA256: "+d["document_sha256"],DISCLAIMER])
    return "\n".join(out)+"\n"

def build_receipt_router(connection):
    router=APIRouter(prefix="/api/transactions",tags=["pilot documents"])
    @router.get("/{tid}/pilot-receipt")
    def digital(tid:str,x_operator_token:str|None=Header(default=None)):
        authorize(x_operator_token)
        with closing(connection()) as c,c:
            schema(c)
            tx=get(c,tid)
        d=receipt(tx)
        d["document_sha256"]=fingerprint(d)
        return d
    @router.get("/{tid}/pilot-receipt.txt",response_class=PlainTextResponse)
    def printable(tid:str,x_operator_token:str|None=Header(default=None)):
        return render_text(digital(tid,x_operator_token))
    return router

from collections import Counter
import math
import os
import time
from .catalog import CatalogService
from .sensor_integrity import integrity_alerts
from .models import CheckoutStatus, CartType, GatePassInput, PromotionType

STANDARD_CART_TARES_KG = {CartType.STANDARD_METAL_WIRE:21.5, CartType.COMPACT_PLASTIC:12.8, CartType.FAMILY_DEEP_WIRE:26.4}

def classify_cart_zone(pos):
    _,y,z=pos
    if z>.45 and y<-.25: return "CHILD_SEAT_TRAY"
    return ("FRONT" if y>=.16 else "REAR" if y<=-.16 else "CENTER")+"_"+("TOP" if z>=.24 else "BOTTOM")

def round_ratio(n,d):
    return (2*n+d)//(2*d)

class CartPulseGateEngine:
    def __init__(self,catalog=None):
        self.catalog=catalog or CatalogService()
        self.confidence=float(os.getenv("CARTPULSE_CONFIDENCE_THRESHOLD",".82"))
        self.tolerance=float(os.getenv("CARTPULSE_WEIGHT_TOLERANCE_G","65"))
        self.max_latency=float(os.getenv("CARTPULSE_MAX_LATENCY_MS","1500"))
        if not (0<=self.confidence<=1 and 0<=self.tolerance<=500 and 0<self.max_latency<=10000):
            raise ValueError("Invalid pilot configuration")
    def process_gate_pass(self,g:GatePassInput):
        start=time.perf_counter()
        alerts=[]
        def alert(code,zone=None):
            if {"code":code,"zone":zone} not in alerts:
                alerts.append({"code":code,"zone":zone})
        integrity=integrity_alerts(g)
        for code in integrity: alert(code)
        clusters=[]
        privacy=mesh=0
        for d in sorted(g.detections,key=lambda x:(x.timestamp_ms,x.camera_id,x.frame_idx,x.sku_id,x.position_3d)):
            if d.outside_cart_human_region:
                privacy+=1
                continue
            if d.is_cart_mesh_artifact:
                mesh+=1
                continue
            if d.sku_id not in self.catalog.by_sku:
                alert("UNKNOWN_SKU")
                continue
            candidates=[c for c in clusters if c[0].sku_id==d.sku_id and all(abs(x.timestamp_ms-d.timestamp_ms)<=500 and math.dist(x.position_3d,d.position_3d)<=.085 for x in c)]
            if len(candidates)>1:
                alert("AMBIGUOUS_FUSION",classify_cart_zone(d.position_3d))
            c=candidates[0] if len(candidates)==1 else None
            if c is not None and any(x.camera_id==d.camera_id and x.frame_idx==d.frame_idx for x in c):
                alert("SAME_FRAME_COLLISION",classify_cart_zone(d.position_3d))
                c=None
            if c is None:
                clusters.append([d])
            else:
                c.append(d)
        counts=Counter(c[0].sku_id for c in clusters)
        if (g.rfid_epc_skus or (g.sensor_window is not None and g.sensor_window.rfid_complete)) and Counter(g.rfid_epc_skus)!=counts:
            alert("RFID_MISMATCH")
        for c in clusters:
            if min(d.confidence for d in c)<self.confidence: alert("LOW_VISION_CONFIDENCE",classify_cart_zone(c[0].position_3d))
            if len({d.camera_id for d in c})<2: alert("SINGLE_CAMERA",classify_cart_zone(c[0].position_3d))
        w=g.weight_sample
        nominal_tare=STANDARD_CART_TARES_KG[g.cart_type]
        if w.cart_type!=g.cart_type or abs(w.tare_weight_kg-nominal_tare)>.1 or w.gross_weight_kg<w.tare_weight_kg:
            alert("INVALID_TARE")
        if not w.stable: alert("UNSTABLE_SCALE_READING")
        measured=round((w.gross_weight_kg-w.tare_weight_kg)*1000,2)
        subtotal=discount=deposit=vat7=vat19=0
        weight=0.
        tolerance=self.tolerance
        lines=[]
        for sku,qty in sorted(counts.items()):
            i=self.catalog.get(sku)
            gross=qty*i.unit_price_cents
            rebate=0
            if i.promo_type==PromotionType.MULTI_BUY_3_FOR_2: rebate=(qty//3)*i.unit_price_cents
            elif i.promo_type==PromotionType.PERCENT_OFF: rebate=round_ratio(gross*i.promo_value,100)
            pfand=qty*i.pfand_cents
            # Illustrative assumption: deposit taxed at same rate as merchandise.
            total=gross-rebate+pfand
            vat=round_ratio(total*i.vat_rate_bps,10000+i.vat_rate_bps)
            subtotal+=gross
            discount+=rebate
            deposit+=pfand
            if i.vat_rate_bps==700: vat7+=vat
            elif i.vat_rate_bps==1900: vat19+=vat
            weight+=qty*i.nominal_weight_g
            tolerance+=qty*i.weight_tolerance_g*.5
            lines.append(dict(sku_id=sku,name=i.name,gtin_ean=i.gtin_ean,quantity=qty,unit_price_cents=i.unit_price_cents,subtotal_cents=gross,discount_cents=rebate,pfand_total_cents=pfand,vat_rate_bps=i.vat_rate_bps,vat_amount_cents=vat,line_total_cents=total,zones=sorted({classify_cart_zone(d.position_3d) for c in clusters if c[0].sku_id==sku for d in c})))
        delta=round(measured-weight,2)
        if abs(delta)>min(tolerance,500): alert("WEIGHT_MISMATCH")
        if not clusters: alert("EMPTY_CART")
        latency=(time.perf_counter()-start)*1000
        if latency>self.max_latency: alert("LATENCY_LIMIT")
        critical={"INVALID_TARE","UNSTABLE_SCALE_READING","UNKNOWN_SKU","RFID_MISMATCH","EMPTY_CART","AMBIGUOUS_FUSION","SAME_FRAME_COLLISION","LATENCY_LIMIT"}
        if integrity: status=CheckoutStatus.OPERATOR_ASSIST
        elif not alerts: status=CheckoutStatus.INSTANT_APPROVED
        elif len(alerts)<=2 and not any(a["code"] in critical for a in alerts): status=CheckoutStatus.TARGETED_ITEM_CHECK
        else: status=CheckoutStatus.OPERATOR_ASSIST
        return dict(pass_id=g.pass_id,gate_id=g.gate_id,status=status.value,pilot_only=True,sensor_metadata_present=g.sensor_window is not None,sensor_metadata_consistent=g.sensor_window is not None and not integrity,payment_authorized=False,gate_open=False,processing_latency_ms=round(latency,3),privacy_filtered=privacy,cart_mesh_artifacts_filtered=mesh,raw_detections_count=len(g.detections),deduplicated_item_count=len(clusters),line_items=lines,merchandise_subtotal_cents=subtotal,total_discount_cents=discount,total_pfand_cents=deposit,vat_7_cents=vat7,vat_19_cents=vat19,grand_total_cents=subtotal-discount+deposit,measured_net_weight_g=measured,estimated_catalog_weight_g=weight,weight_delta_g=delta,alerts=alerts)

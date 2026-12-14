from uuid import uuid4
from .models import GatePassInput

def sample(scenario="normal"):
    if scenario not in {"normal","weight","confidence","unknown"}: raise ValueError("Unknown scenario")
    detections=[]
    for sku,pos in [("SKU-MILK-01",[-.2,0,.2]),("SKU-BREAD-01",[.2,0,.2])]:
        for camera in ("A","B"):
            detections.append(dict(camera_id=camera,frame_idx=1,timestamp_ms=1000,sku_id=sku,confidence=.60 if scenario=="confidence" else .96,position_3d=pos))
    if scenario=="unknown": detections[0]["sku_id"]="UNKNOWN"
    return GatePassInput(pass_id=str(uuid4()),detections=detections,weight_sample=dict(gross_weight_kg=23.285+(.45 if scenario=="weight" else 0),cart_type="STANDARD_METAL_WIRE",tare_weight_kg=21.5))

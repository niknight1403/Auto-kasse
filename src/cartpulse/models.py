from enum import Enum
from typing import Annotated
from pydantic import BaseModel, ConfigDict, Field

class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
class CheckoutStatus(str, Enum):
    INSTANT_APPROVED = "INSTANT_APPROVED"
    TARGETED_ITEM_CHECK = "TARGETED_ITEM_CHECK"
    OPERATOR_ASSIST = "OPERATOR_ASSIST"
class CartType(str, Enum):
    STANDARD_METAL_WIRE = "STANDARD_METAL_WIRE"
    COMPACT_PLASTIC = "COMPACT_PLASTIC"
    FAMILY_DEEP_WIRE = "FAMILY_DEEP_WIRE"
class PromotionType(str, Enum):
    NONE = "NONE"
    MULTI_BUY_3_FOR_2 = "MULTI_BUY_3_FOR_2"
    PERCENT_OFF = "PERCENT_OFF"
class CatalogItem(Strict):
    sku_id: str
    gtin_ean: str
    name: str
    category: str
    unit_price_cents: int = Field(ge=0, le=1000000)
    vat_rate_bps: int = Field(ge=0, le=10000)
    pfand_cents: int = Field(default=0, ge=0)
    nominal_weight_g: float = Field(gt=0, le=50000)
    weight_tolerance_g: float = Field(default=15, ge=0, le=500)
    promo_type: PromotionType = PromotionType.NONE
    promo_value: int = Field(default=0, ge=0, le=100)
class RawCameraDetection(Strict):
    camera_id: str = Field(min_length=1,max_length=64)
    frame_idx: int = Field(ge=0)
    timestamp_ms: int = Field(ge=0)
    sku_id: str = Field(min_length=1,max_length=80)
    confidence: float = Field(ge=0,le=1)
    position_3d: tuple[Annotated[float,Field(ge=-.3,le=.3)],Annotated[float,Field(ge=-.5,le=.5)],Annotated[float,Field(ge=0,le=.6)]]
    is_cart_mesh_artifact: bool = False
    outside_cart_human_region: bool = False
class WeightTelemetrySample(Strict):
    gross_weight_kg: float = Field(gt=0,le=500)
    cart_type: CartType
    tare_weight_kg: float = Field(gt=0,le=100)
    stable: bool = True
class SensorWindow(Strict):
    # All times in a shared monotonic capture clock, not client/server wall time.
    started_ms: int = Field(ge=0)
    ended_ms: int = Field(ge=0)
    expected_camera_ids: list[Annotated[str,Field(min_length=1,max_length=64)]] = Field(min_length=2,max_length=16)
    observed_camera_ids: list[Annotated[str,Field(min_length=1,max_length=64)]] = Field(max_length=16)
    scale_timestamp_ms: int = Field(ge=0)
    rfid_complete: bool = False

class GatePassInput(Strict):
    pass_id: str = Field(min_length=1,max_length=80)
    gate_id: str = Field(default="GATE-01",min_length=1,max_length=80)
    cart_type: CartType = CartType.STANDARD_METAL_WIRE
    cart_speed_mps: float = Field(default=.85,gt=0,le=3)
    detections: list[RawCameraDetection] = Field(max_length=400)
    weight_sample: WeightTelemetrySample
    rfid_epc_skus: list[Annotated[str,Field(min_length=1,max_length=80)]] = Field(default_factory=list,max_length=200)
    sensor_window: SensorWindow | None = None

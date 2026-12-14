"""Scenario-only economic model, not measured retail outcomes."""
from decimal import Decimal, ROUND_HALF_UP
from pydantic import Field
from .models import Strict

class RoiScenario(Strict):
    carts_per_day: int = Field(ge=0, le=100000)
    operating_days_per_month: int = Field(ge=0, le=31)
    baseline_staff_seconds_per_cart: int = Field(ge=0, le=3600)
    pilot_staff_seconds_per_cart: int = Field(ge=0, le=3600)
    loaded_staff_cost_cents_per_hour: int = Field(ge=0, le=100000)
    realizable_savings_bps: int = Field(ge=0, le=10000)
    capex_cents: int = Field(ge=0, le=1000000000)
    monthly_incremental_cost_cents: int = Field(ge=0, le=1000000000)
    horizon_months: int = Field(default=36, ge=1, le=120)

def calculate_roi(s: RoiScenario):
    carts=s.carts_per_day*s.operating_days_per_month
    staff_seconds=carts*(s.baseline_staff_seconds_per_cart-s.pilot_staff_seconds_per_cart)
    realization=Decimal(s.realizable_savings_bps if staff_seconds>=0 else 10000)/10000
    labor=Decimal(staff_seconds)*s.loaded_staff_cost_cents_per_hour*realization/3600
    labor_cents=int(labor.quantize(Decimal("1"),rounding=ROUND_HALF_UP))
    net=labor_cents-s.monthly_incremental_cost_cents
    cumulative=net*s.horizon_months-s.capex_cents
    payback=(s.capex_cents+net-1)//net if net>0 else None
    return {"scenario_only":True,"monthly_carts":carts,
            "monthly_labor_savings_cents":labor_cents,
            "monthly_net_benefit_cents":net,"payback_months":payback,
            "horizon_months":s.horizon_months,"horizon_net_cashflow_cents":cumulative,
            "actual_roi":None,"actual_revenue":None}

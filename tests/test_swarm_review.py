from pathlib import Path
from fractions import Fraction
import random
import pytest
from cartpulse.swarm_review import CODE_PATH,review
from cartpulse.economics import RoiScenario,calculate_roi

FIXTURE="""from decimal import Decimal
def calculate_roi(s):
    carts=s.carts_per_day*s.operating_days_per_month
    staff_seconds=carts*(s.baseline_staff_seconds_per_cart-s.pilot_staff_seconds_per_cart)
    labor_cents=0
    net=labor_cents-s.monthly_incremental_cost_cents
    cumulative=net*s.horizon_months-s.capex_cents
    return {"scenario_only":True,"monthly_carts":carts,"actual_roi":None}
"""

def test_prove_equivalent_refactor():
    replacement=FIXTURE.replace("carts*(s.baseline_staff_seconds_per_cart-s.pilot_staff_seconds_per_cart)","carts*s.baseline_staff_seconds_per_cart-carts*s.pilot_staff_seconds_per_cart")
    proof=review(CODE_PATH,FIXTURE,replacement)
    assert proof["symbolic_equivalence"] and proof["assignment"]=="staff_seconds"
    assert proof["original_sha256"]!=proof["replacement_sha256"]
    assert not proof["human_review"]

@pytest.mark.parametrize("replacement",[
    FIXTURE.replace("carts_per_day*s.operating_days_per_month","carts_per_day*s.operating_days_per_month+1"),
    FIXTURE.replace("carts_per_day*s.operating_days_per_month","carts_per_day*s.operating_days_per_month+0*__import__('os').system('x')"),
    FIXTURE.replace("carts_per_day*s.operating_days_per_month","carts_per_day**s.operating_days_per_month"),
    FIXTURE.replace("carts_per_day*s.operating_days_per_month","carts_per_day*s.operating_days_per_month+0*s.__dict__"),
    FIXTURE.replace("carts_per_day*s.operating_days_per_month","operating_days_per_month*s.carts_per_day").replace('return {"scenario_only":True','return {"scenario_only":False'),
    "import os\n"+FIXTURE.replace("s.carts_per_day*s.operating_days_per_month","s.operating_days_per_month*s.carts_per_day"),
    FIXTURE.replace("s.carts_per_day*s.operating_days_per_month","s.operating_days_per_month*s.carts_per_day").replace("labor_cents-s.monthly_incremental_cost_cents","-s.monthly_incremental_cost_cents+labor_cents"),
    FIXTURE.replace("s.carts_per_day*s.operating_days_per_month","s.operating_days_per_month*s.carts_per_day").replace("labor_cents=0","labor_cents=100"),
    "# coding: utf-7\n"+FIXTURE,
    FIXTURE,
])
def test_reject_unsafe_or_unproven_change(replacement):
    with pytest.raises(ValueError):
        review(CODE_PATH,FIXTURE,replacement)

def oracle(s):
    carts=s.carts_per_day*s.operating_days_per_month
    seconds=carts*(s.baseline_staff_seconds_per_cart-s.pilot_staff_seconds_per_cart)
    bps=s.realizable_savings_bps if seconds>=0 else 10000
    labor=Fraction(seconds*s.loaded_staff_cost_cents_per_hour*bps,3600*10000)
    magnitude=abs(labor)
    rounded=(2*magnitude.numerator+magnitude.denominator)//(2*magnitude.denominator)
    cents=-rounded if labor<0 else rounded
    net=cents-s.monthly_incremental_cost_cents
    return {"scenario_only":True,"monthly_carts":carts,"monthly_labor_savings_cents":cents,
        "monthly_net_benefit_cents":net,"payback_months":(s.capex_cents+net-1)//net if net>0 else None,
        "horizon_months":s.horizon_months,"horizon_net_cashflow_cents":net*s.horizon_months-s.capex_cents,
        "actual_roi":None,"actual_revenue":None}

def test_roi_independent_integer_fraction_oracle():
    rng=random.Random(301)
    maximum={"carts_per_day":100000,"operating_days_per_month":31,"baseline_staff_seconds_per_cart":3600,
        "pilot_staff_seconds_per_cart":3600,"loaded_staff_cost_cents_per_hour":100000,"realizable_savings_bps":10000,
        "capex_cents":1000000000,"monthly_incremental_cost_cents":1000000000,"horizon_months":120}
    minimum={k:1 if k=="horizon_months" else 0 for k in maximum}
    cases=[minimum,maximum,{**maximum,"pilot_staff_seconds_per_cart":0},{**maximum,"baseline_staff_seconds_per_cart":0}]
    for _ in range(512):
        cases.append({k:rng.randint(minimum[k],v) for k,v in maximum.items()})
    for values in cases:
        s=RoiScenario(**values)
        assert calculate_roi(s)==oracle(s)

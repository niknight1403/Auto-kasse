import pytest
import serial
from cartpulse.models import CartType
from cartpulse.scale import Calibration, ScaleError, parse_frame, read_sample

CART=CartType.STANDARD_METAL_WIRE
CAL=Calibration(10,10010,10000)

def collect(frames,cal=CAL,**kwargs):
    # pyserial loopback exercises actual transport and framing, not physical hardware.
    with serial.serial_for_url("loop://",timeout=.05) as port:
        port.write(b"".join(frames))
        return read_sample(port,cal,CART,21500,**kwargs)

def test_stable_calibrated_serial():
    d=collect([b"ST,23295,g\r\n"]*5)
    assert d["weight_sample"]["gross_weight_kg"]==23.285
    assert d["weight_sample"]["tare_weight_kg"]==21.5
    assert d["weight_sample"]["stable"] is True
    assert d["spread_g"]==0 and d["sample_count"]==5
    assert d["hardware_attested"] is False

def test_unstable_and_drift():
    assert not collect([b"US,23295,g\n"]+[b"ST,23295,g\n"]*4)["weight_sample"]["stable"]
    assert not collect([b"ST,23295,g\n"]*4+[b"ST,23330,g\n"])["weight_sample"]["stable"]

@pytest.mark.parametrize("frame",[b"",b"ST,123,g",b"ST,-1,g\n",b"ST,NaN,g\n",b"ST,123,kg\n",b"x"*40+b"\n"])
def test_invalid_frame(frame):
    with pytest.raises(ScaleError): parse_frame(frame)

def test_timeout_and_out_of_range():
    with pytest.raises(ScaleError,match="timeout"): collect([])
    with pytest.raises(ScaleError,match="below cart tare"): collect([b"ST,10010,g\n"]*5)
    with pytest.raises(ScaleError,match="calibrated range"): collect([b"ST,999999,g\n"]*5)
    with pytest.raises(ValueError): Calibration(0,100,10000)
    with pytest.raises(ValueError): Calibration(10,10,10000)

def test_engine_integration():
    from cartpulse.engine import CartPulseGateEngine
    from cartpulse.models import WeightTelemetrySample
    from cartpulse.simulator import sample
    g=sample()
    g.weight_sample=WeightTelemetrySample.model_validate(collect([b"ST,23295,g\n"]*5)["weight_sample"])
    result=CartPulseGateEngine().process_gate_pass(g)
    assert result["status"]=="INSTANT_APPROVED"
    assert result["gate_open"] is False and result["payment_authorized"] is False
    g.weight_sample=WeightTelemetrySample.model_validate(collect([b"US,23295,g\n"]*5)["weight_sample"])
    assert CartPulseGateEngine().process_gate_pass(g)["status"]=="OPERATOR_ASSIST"

"""Read-only pilot scale adapter for explicit ASCII gram telemetry.
Supported protocol: ST,12345,g or US,12345,g followed by LF (optional CR).
Not a universal commercial scale protocol or certified weighing instrument.
"""
import argparse
import json
import re
import time
from dataclasses import dataclass
from decimal import Decimal
from statistics import median
from typing import Protocol
from .models import CartType, WeightTelemetrySample

LINE=re.compile(rb"(ST|US),([0-9]{1,6}),g\r?\n")
MAX_LINE=32

class ScaleError(RuntimeError):
    pass

class SerialReader(Protocol):
    def read_until(self,expected:bytes=b"\n",size:int|None=None)->bytes: ...

@dataclass(frozen=True)
class Calibration:
    zero_g: int
    span_raw_g: int
    span_reference_g: int
    max_g: int=500000

    def __post_init__(self):
        if not (0<=self.zero_g<=500000 and self.zero_g<self.span_raw_g<=999999 and 1000<=self.span_reference_g<=500000 and 1000<=self.max_g<=500000):
            raise ValueError("Invalid calibration")
        gain=Decimal(self.span_reference_g)/Decimal(self.span_raw_g-self.zero_g)
        if not Decimal(".8")<=gain<=Decimal("1.2"):
            raise ValueError("Calibration gain outside pilot bounds")

    def apply(self,raw:int)->Decimal:
        result=Decimal(raw-self.zero_g)*Decimal(self.span_reference_g)/Decimal(self.span_raw_g-self.zero_g)
        if not 0<=result<=self.max_g:
            raise ScaleError("Weight outside calibrated range")
        return result

def parse_frame(frame:bytes):
    m=LINE.fullmatch(frame)
    if not m:
        raise ScaleError("Invalid or incomplete scale frame")
    return m[1]==b"ST",int(m[2])

def read_sample(reader:SerialReader,calibration:Calibration,cart_type:CartType,tare_g:int,*,count:int=5,max_spread_g:int=20,max_duration_s:float=3):
    if not 0<tare_g<=100000 or not 3<=count<=25 or not 0<=max_spread_g<=100 or not 0<max_duration_s<=10:
        raise ValueError("Invalid sampling configuration")
    start=time.monotonic()
    weights=[]
    stable_flags=[]
    for _ in range(count):
        if time.monotonic()-start>=max_duration_s:
            raise ScaleError("Sampling deadline exceeded")
        frame=reader.read_until(b"\n",MAX_LINE)
        if not frame:
            raise ScaleError("Scale timeout/disconnected")
        stable,raw=parse_frame(frame)
        weights.append(calibration.apply(raw))
        stable_flags.append(stable)
    if time.monotonic()-start>max_duration_s:
        raise ScaleError("Sampling deadline exceeded")
    gross=median(weights)
    if gross< tare_g:
        raise ScaleError("Gross weight below cart tare")
    spread=max(weights)-min(weights)
    return {
        "weight_sample":WeightTelemetrySample(gross_weight_kg=float(gross/1000),cart_type=cart_type,tare_weight_kg=tare_g/1000,stable=all(stable_flags) and spread<=max_spread_g).model_dump(mode="json"),
        "sample_count":count,"spread_g":float(spread),
        "received_monotonic_ms":time.monotonic_ns()//1_000_000,
        "pilot_only":True,"hardware_attested":False
    }

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port",required=True,help="Local serial device, e.g. /dev/ttyUSB0")
    parser.add_argument("--baud",type=int,default=9600,choices=[1200,2400,4800,9600,19200,38400,57600,115200])
    parser.add_argument("--zero-g",type=int,required=True)
    parser.add_argument("--span-raw-g",type=int,required=True)
    parser.add_argument("--span-reference-g",type=int,required=True)
    parser.add_argument("--tare-g",type=int,required=True)
    parser.add_argument("--cart-type",choices=[x.value for x in CartType],required=True)
    a=parser.parse_args()
    # Do not open network URLs or write commands to a device.
    if "://" in a.port:
        parser.error("Only local serial devices supported")
    import serial
    try:
        cal=Calibration(a.zero_g,a.span_raw_g,a.span_reference_g)
        with serial.Serial(a.port,baudrate=a.baud,timeout=.25,write_timeout=.25) as port:
            port.reset_input_buffer()
            result=read_sample(port,cal,CartType(a.cart_type),a.tare_g)
        print(json.dumps(result,indent=2))
    except (ScaleError,ValueError,OSError,serial.SerialException) as exc:
        parser.exit(2,f"Scale unavailable: {exc}\n")

if __name__=="__main__":
    main()

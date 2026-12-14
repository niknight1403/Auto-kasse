# Sprint 05 – Read-only serial scale adapter

The adapter uses pyserial to read a local serial device. It accepts a narrowly defined ASCII streaming protocol: ST,23295,g followed by LF (or CRLF), where ST means stable, US means unstable, and the number is a nonnegative raw gram reading. This is a CartPulse pilot interchange format, not a claim that existing scales implement it. Check the manufacturer's documentation and adapt the parser or use an authorized converter before connecting a real device. No serial commands or hardware actuation are implemented.

## Calibration and sampling

With an unloaded instrument determine the raw zero reading. With a known reference load determine the raw span reading and reference mass. Store and protect those measurements with the device identity; this CLI accepts the values explicitly, not from untrusted network clients. Determine the empty cart tare independently. The calibration rejects invalid spans and gains outside 0.8–1.2. The adapter checks five readings by default, uses their median, and treats unstable flags or spread above 20 g as unstable. Missing, malformed, out-of-range and below-tare data cause errors instead of fabricated measurements. All bounds are engineering defaults for the pilot and must be validated for the instrument.

Example invocation for a compatible local stream (example calibration only; replace with actual measured values):

```sh
PYTHONPATH=src python -m cartpulse.scale --port /dev/ttyUSB0 --baud 9600 --zero-g 10 --span-raw-g 10010 --span-reference-g 10000 --tare-g 21500 --cart-type STANDARD_METAL_WIRE
```

The JSON contains a weight_sample compatible with GatePassInput and a local monotonic receive timestamp. The operator/controller must ensure that capture metadata uses a common clock, validate the device identity, and prevent stale/replayed readings. The existing engine still uses nominal tare tolerances. The CLI does not autonomously submit a gate pass. No serial commands or physical gate releases.

## Verification

CI uses actual pyserial loopback transport with deterministic test frames, parser and calibration tests, and an engine integration regression. This is not hardware-in-the-loop acceptance. Before a retail pilot verify the device protocol, zero/span calibration, repeatability, drift, platform loading, cart variability, time synchronization, disconnects and failover using physical equipment and an independent reference. Check applicable metrology and electrical safety requirements with qualified professionals. No scale has been ordered, connected, calibrated or certified as part of this software change.

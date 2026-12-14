# Static APK audit – 2026-12-14

Input: 261212d29ffb19260a-debug.apk
SHA-256: 3870ee90fa2e53ab0577cbf14fd0d38a5881dd690e5c3304a96ddcc3efab45f7
ZIP integrity: all 439 entries passed CRC; uncompressed size 46,523,571 bytes.
3 DEX files with 17,303 / 7,075 / 2,237 class definitions; 449 classes under ai.oonak.built in the first DEX. This is static metadata/string analysis, not full instruction-level decompilation or a runtime test.

## Manifest
CartPulse Gate; package com.cartpulse.gate; version 1.0 / code 1; min API 26, target/compile API 35. Launcher ai.oonak.built.MainActivity. INTERNET and ACCESS_NETWORK_STATE requested. Four native ABIs with AndroidX path and datastore libraries. No camera permission observed. Original build metadata Gradle 8.11.1, Kotlin 2.0.21, JVM 17.

## Observed app modules
POS checkout, Gate simulation, inspection, ROI dashboard, autopilot; CartPulseViewModel, CartPulseRepository, ApiClient, DemoData, CartMath, AutopilotEngine, OperatorSession. Compose UI 1.7.6, Material3 1.3.1, Activity Compose 1.9.3, DataStore 1.1.1, Navigation Compose 2.8.5, Coroutines 1.9.0. Presence does not establish correct behavior.

## Observed API paths
/api/auth.php (login, register, logout), /api/autopilot.php, /api/catalog.php, /api/gate-events.php, /api/health.php, /api/inspections.php, /api/roi.php?period=, /api/transactions.php. A fixed HTTPS endpoint was found. Server ownership, availability, authentication and payload semantics were not tested.

## Security / release gates
An embedded demo username/password was found in the DEX strings. It is intentionally not reproduced. Rotate or disable that account server-side if it is active; remove credentials from client binaries. Do not equate client-side test-payment state with a payment provider confirmation. Actual gate control requires authenticated hardware, independent safety interlocks, fail-safe design and supervised validation. Original signing certificate compatibility, original backend source, full source parity, live tests and fiscal/legal compliance are not established. Debug APK is not a production release.

## Recovery decisions
Start a separate clean-room implementation with no backend calls, no hardware control and no real payment. The original source and signing materials were not supplied. Domain tests ran locally on Java 17-compatible bytecode; Android build and device validation are separate gates. No original APK or extracted secrets are published.

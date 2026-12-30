# M01.8 codec benchmark

On a shared AMD EPYC 9V74 Linux host, the v2 codec processed the offered
600 detections/s on average. **12 of 150 bursts finished late.** Under a
5,000/s offered load, it sustained **4,281/s** including backlog drain.
Both runs replayed an STM32 detection with a 398-byte payload and an 879-byte
wire envelope. These are single-worker measurements with synthetic data.
The results do not establish a real-time guarantee.

## Reproduce

From the repository root, install the locked environment and run each command
separately. The first benchmark prints a JSON summary. The second uses
cProfile and should only be used to locate expensive operations.

```sh
uv sync --locked --python 3.12
uv run --locked --offline python -m benchmarks.contracts.benchmark --iterations 10000 --seconds 5
uv run --locked --offline python -m benchmarks.contracts.benchmark --profile
```

[Recorded JSON summary](results.json) · [Runner](benchmark.py) ·
[Input fixtures](../../core/contracts/examples/contract_inspector/scenario.py)

### Reference environment and inputs

All tables and profile comparisons below use this configuration.

- Debian 13, Linux 6.18.64 x86-64, glibc 2.41. AMD EPYC 9V74 80-Core
  Processor reported by the guest, five logical CPUs visible, container CPU
  quota equivalent to four cores. One process and one worker. CPU affinity,
  host contention, frequency and power mode were uncontrolled.
- CPython 3.12.14, uv 0.13.9, Pydantic 2.14.4, pydantic-core 2.50.5,
  annotated-types 0.9.0, typing-extensions 4.16.0 and typing-inspection 0.4.5.
- Schema 2.0.0, compact UTF-8 JSON. The mixed cycle models one virtual
  observation, five detections, two tracks, one mock place request and one
  hazard. The detection-only runs replay the same 640 × 480 image-space
  STM32 box. Images stay behind references. IDs, strings and timestamps repeat.

| Fixture | Count per mixed cycle | Payload bytes | Full message bytes |
| --- | ---: | ---: | ---: |
| Observation | 1 | 539 | 980 |
| DetectedObject | 5 | 398 | 879 |
| TrackedObject | 2 | 443 | 922 |
| RobotAction (place) | 1 | 706 | 1,192 |
| HazardEvent | 1 | 668 | 1,152 |

## Timing and throughput

Warm up with 1,000 mixed round trips before measurement. For each workload,
time 10,000 messages with `perf_counter_ns` and calculate nearest-rank
percentiles. Construction calls `validate_message` on prepared native Python
fields, including nested data. Encoding includes fresh model validation and
the size check. Decoding includes size, syntax, duplicate-key, version,
discriminator and payload checks. Total is measured from construction start
through decode completion. Timer overhead remains in the measurements.

| Workload and operation | p50 µs | p95 µs | p99 µs |
| --- | ---: | ---: | ---: |
| Mix · construct | 15.5 | 93.8 | 552.6 |
| Mix · encode | 27.1 | 180.6 | 762.6 |
| Mix · decode | 32.3 | 226.4 | 1,123.8 |
| Mix · total | 80.4 | 599.9 | 1,787.5 |
| Detection · construct | 10.7 | 41.0 | 406.0 |
| Detection · encode | 20.7 | 123.5 | 667.8 |
| Detection · decode | 24.7 | 182.8 | 845.5 |
| Detection · total | 57.0 | 485.7 | 1,346.1 |

Both decode p95s were below the preliminary 1 ms target. All 20,000 timed
round trips matched their input models. Equality checks ran outside the timed
interval. The preflight also checked all nine valid inspector messages and
rejected all four defined wire faults. See the [test suite](../../tests/contracts/)
for additional negative cases.

Three separate unpaced passes each processed 10,000 complete round trips per
workload without per-message timers or equality checks.

| Workload | Run 1 msg/s | Run 2 msg/s | Run 3 msg/s | Median msg/s |
| --- | ---: | ---: | ---: | ---: |
| Mix | 6,325 | 5,685 | 5,759 | 5,759 |
| Detection | 7,684 | 8,596 | 6,651 | 7,684 |

### Paced replay

Each scenario schedules five seconds of bursts against a fixed start time.
The worker sleeps until the next scheduled arrival when ahead and drains all
remaining work when behind. Rate uses the longer of the scheduled interval
and elapsed time through final completion. Burst latency includes scheduler
delay, previous backlog and processing from scheduled arrival to final decode.
A burst is late if unfinished at the next scheduled interval.

| Offered load | Messages | Delivered msg/s | Late bursts | p50 ms | p95 ms | p99 ms |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 30 Hz × 20 detections | 3,000 | 600 | 12/150 | 7.71 | 73.76 | 176.57 |
| 100 Hz × 50 detections | 25,000 | 4,281 | 364/500 | 52.73 | 661.84 | 766.62 |

The stress target was missed despite higher unpaced rates. Host variability
was substantial. An earlier optimized run of the same unpaced detection loop
measured 3,606, 5,048 and 4,568 messages/s. A consumer needs bounded queues
and explicit handling of stale evidence and overload. Measure again on the
intended device before choosing a service budget.

## Profile and decisions

Before editing the codec, cProfile recorded 2,662,003 calls over 10,000
warmed mixed round trips. The regex wrappers performed 91,000 lookups.
The JSON syntax pass built a decoder per message and tracked keys with a
Python loop. The revised code compiles the UUID and timestamp patterns once,
reuses a configured standard-library decoder and detects duplicate keys by
comparing unescaped pair and dictionary counts at each object.

The same profile after the change recorded 2,135,003 calls. Cumulative time
in `read_json_header` went from 0.896 to 0.697 seconds. In the paired
unprofiled runs, mixed decode p50 went from 58.1 to 33.6 µs and p95 from
670.6 to 427.0 µs. These are individual observations. The tables above use
the subsequent full run that added the paced stress case. Shared-host
variability prevents attributing the timing differences solely to this change.

The v1 and v2 adapters already persist across messages. Keep encode-time
revalidation to detect damaged nested values. The preliminary scan catches
ambiguous JSON keys and checks the version before dispatch. It discards
nested values and leaves numeric conversion to direct Pydantic validation
of the original bytes. There is no intermediate JSON re-encoding. Schema
generation stays outside this path.

## Memory and scope

A separate `tracemalloc` pass warms 1,000 mixed operations under tracing,
collects garbage and resets the peak. Across another 10,000 mixed round
trips with no results retained, the traced baseline was 2,600 bytes.
After collection, live allocations were 3,582 bytes above baseline halfway
through and 4,814 bytes above at the end. Peak growth was 22,268 bytes.
This measures Python-traced allocations only. Native allocations, resident
memory and long-duration leak behavior remain unverified.

Fixture setup, ID generation, cold startup, transport, real queues, consumers,
inference, hardware and authorization are outside the timing boundary.
Worst-case 64 KiB messages and sustained multi-worker contention need separate
measurements. CI checks workload accounting with a simulated clock and applies
no wall-clock performance thresholds.

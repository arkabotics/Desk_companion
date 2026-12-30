"""Measure the public M01 v2 boundary with deterministic mock inputs."""

import argparse
import cProfile
import gc
import json
import os
import platform
import pstats
import tracemalloc
from collections.abc import Sequence
from dataclasses import dataclass
from importlib.metadata import version
from pathlib import Path
from time import perf_counter_ns, sleep

from core.contracts import (
    ContractMessageV2,
    MessageType,
    ProtocolError,
    decode_message,
    encode_message,
    validate_message,
)
from core.contracts.examples.contract_inspector.scenario import produce_packets

NS = 1_000_000_000
WARMUP = 1_000
REPEATS = 3


@dataclass(frozen=True)
class Sample:
    fields: dict[str, object]
    message: ContractMessageV2
    wire: bytes


def workload() -> list[Sample]:
    """Reuse the inspector's STM32 fixtures. Fail before timing on any semantic drift."""
    samples = {}
    for packet in produce_packets():
        if packet.fault:
            try:
                decode_message(packet.wire)
            except ProtocolError:
                continue
            raise ValueError(f"Unexpected acceptance of {packet.title}")
        message = decode_message(packet.wire)
        fields = message.model_dump(mode="python")
        if (
            validate_message(fields) != message
            or decode_message(encode_message(message)) != message
        ):
            raise ValueError(f"Round trip changed {packet.title}")
        # Use the larger place action for the mix.
        samples[message.message_type] = Sample(fields, message, packet.wire)

    return (
        [samples[MessageType.OBSERVATION]]
        + [samples[MessageType.DETECTED_OBJECT]] * 5
        + [samples[MessageType.TRACKED_OBJECT]] * 2
        + [samples[MessageType.ROBOT_ACTION], samples[MessageType.HAZARD_EVENT]]
    )


def round_trip(sample: Sample) -> ContractMessageV2:
    return decode_message(encode_message(validate_message(sample.fields)))


def process(mix: Sequence[Sample], count: int) -> None:
    for i in range(count):
        round_trip(mix[i % len(mix)])


def percentiles_ns(samples: list[int]) -> dict[str, int]:
    """Nearest rank, including for short smoke runs."""
    ordered = sorted(samples)
    return {f"p{p}": ordered[(p * len(ordered) - 1) // 100] for p in (50, 95, 99)}


def latency(mix: Sequence[Sample], count: int) -> dict[str, dict[str, int]]:
    measurements: dict[str, list[int]] = {k: [] for k in ("construct", "encode", "decode", "total")}
    for i in range(count):
        sample = mix[i % len(mix)]
        start = perf_counter_ns()
        message = validate_message(sample.fields)
        constructed = perf_counter_ns()
        wire = encode_message(message)
        encoded = perf_counter_ns()
        result = decode_message(wire)
        end = perf_counter_ns()
        if result != sample.message:
            raise ValueError("Round trip changed the message")
        measurements["construct"].append(constructed - start)
        measurements["encode"].append(encoded - constructed)
        measurements["decode"].append(end - encoded)
        measurements["total"].append(end - start)
    return {name: percentiles_ns(times) for name, times in measurements.items()}


def throughput(mix: Sequence[Sample], count: int) -> list[float]:
    rates = []
    for _ in range(REPEATS):
        start = perf_counter_ns()
        process(mix, count)
        rates.append(count * NS / (perf_counter_ns() - start))
    return rates


def perception(detection: Sample, seconds: int, *, fps: int, batch: int) -> dict[str, object]:
    """Replay frame bursts against fixed arrival times. Never skip a late burst."""
    frames = fps * seconds
    completions = []
    late = 0
    start = perf_counter_ns()
    for frame in range(frames):
        arrival = start + frame * NS // fps
        remaining = arrival - perf_counter_ns()
        if remaining > 0:
            sleep(remaining / NS)
        process((detection,), batch)
        end = perf_counter_ns()
        completions.append(end - arrival)
        if end > start + (frame + 1) * NS // fps:
            late += 1
    # Include the final frame interval in the offered-load denominator.
    elapsed = max(frames * NS // fps, perf_counter_ns() - start)
    count = frames * batch
    return {
        "frames": frames,
        "fps": fps,
        "messages_per_frame": batch,
        "messages": count,
        "messages_per_second": count * NS / elapsed,
        "late_frames": late,
        "burst_completion_ns": percentiles_ns(completions),
    }


def memory(mix: Sequence[Sample], count: int) -> dict[str, int]:
    """Measure traced Python allocations in a separate pass, retaining no results."""
    tracemalloc.start()
    try:
        process(mix, WARMUP)
        gc.collect()
        baseline = tracemalloc.get_traced_memory()[0]
        tracemalloc.reset_peak()
        process(mix, count // 2)
        gc.collect()
        middle = tracemalloc.get_traced_memory()[0]
        process(mix, count - count // 2)
        gc.collect()
        final, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    return {
        "baseline": baseline,
        "midpoint_delta": middle - baseline,
        "final_delta": final - baseline,
        "peak_delta": peak - baseline,
    }


def environment() -> dict[str, object]:
    cpu = platform.processor() or platform.machine()
    info = Path("/proc/cpuinfo")
    if info.is_file():
        for line in info.read_text().splitlines():
            if line.startswith("model name"):
                cpu = line.partition(":")[2].strip()
                break
    return {
        "os": platform.platform(),
        "cpu": cpu,
        "logical_cpus_visible": os.cpu_count(),
        "python": platform.python_implementation() + " " + platform.python_version(),
        "versions": {
            name: version(name)
            for name in (
                "pydantic",
                "pydantic-core",
                "annotated-types",
                "typing-extensions",
                "typing-inspection",
            )
        },
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--iterations", type=int, default=10_000, help="multiple of 10 per pass")
    parser.add_argument("--seconds", type=int, default=5, help="duration of paced detection input")
    parser.add_argument("--profile", action="store_true", help="profile the mixed loop only")
    args = parser.parse_args()
    if tracemalloc.is_tracing():
        parser.error("disable external allocation tracing before measuring latency")
    mix = workload()
    if args.iterations <= 0 or args.iterations % len(mix) or args.seconds <= 0:
        parser.error("use a positive multiple of 10 iterations and a positive number of seconds")
    process(mix, WARMUP)
    if args.profile:
        with cProfile.Profile() as profile:
            process(mix, args.iterations)
        pstats.Stats(profile).strip_dirs().sort_stats("cumulative").print_stats(40)
        return

    detection = next(s for s in mix if s.message.message_type is MessageType.DETECTED_OBJECT)
    report = {
        "environment": environment(),
        "iterations": args.iterations,
        "warmup": WARMUP,
        "mix": [s.message.message_type for s in mix],
        "sizes_bytes": {
            s.message.message_type: {
                "payload": len(s.message.payload.model_dump_json().encode()),
                "envelope_with_payload": len(s.wire),
            }
            for s in mix
        },
        "mixed_latency_ns": latency(mix, args.iterations),
        "mixed_messages_per_second": throughput(mix, args.iterations),
        "detection_latency_ns": latency([detection], args.iterations),
        "detection_messages_per_second": throughput([detection], args.iterations),
        "perception": perception(detection, args.seconds, fps=30, batch=20),
        "stress": perception(detection, args.seconds, fps=100, batch=50),
        "mixed_tracemalloc_bytes": memory(mix, args.iterations),
    }
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()

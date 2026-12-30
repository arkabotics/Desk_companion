"""Check workload and accounting independently of machine speed."""

from collections import Counter

import pytest

from benchmarks.contracts import benchmark
from core.contracts import MessageType, encode_message


def test_benchmark_replays_the_declared_mix_through_the_public_boundary():
    mix = benchmark.workload()
    assert Counter(sample.message.message_type for sample in mix) == {
        MessageType.OBSERVATION: 1,
        MessageType.DETECTED_OBJECT: 5,
        MessageType.TRACKED_OBJECT: 2,
        MessageType.ROBOT_ACTION: 1,
        MessageType.HAZARD_EVENT: 1,
    }
    for sample in mix:
        assert benchmark.round_trip(sample) == sample.message
        assert encode_message(sample.message) == sample.wire


def test_latency_uses_nearest_rank_and_measures_complete_round_trips(monkeypatch):
    assert benchmark.percentiles_ns(list(range(100, 0, -1))) == {"p50": 50, "p95": 95, "p99": 99}
    ticks = iter([0, 10, 30, 60])
    monkeypatch.setattr(benchmark, "perf_counter_ns", lambda: next(ticks))
    result = benchmark.latency(benchmark.workload(), 1)
    assert {name: values["p50"] for name, values in result.items()} == {
        "construct": 10,
        "encode": 20,
        "decode": 30,
        "total": 60,
    }


@pytest.mark.parametrize("duration_ms, expected_rate, late", [(1, 600, 0), (40, 500, 30)])
def test_pacing_counts_backlog_without_dropping_frames(
    monkeypatch, duration_ms, expected_rate, late
):
    now = 0
    processed = []

    def wait(seconds):
        nonlocal now
        now += round(seconds * benchmark.NS)

    def burst(samples, count):
        processed.append(count)
        wait(duration_ms / 1000)

    monkeypatch.setattr(benchmark, "perf_counter_ns", lambda: now)
    monkeypatch.setattr(benchmark, "sleep", wait)
    monkeypatch.setattr(benchmark, "process", burst)
    result = benchmark.perception(benchmark.workload()[1], 1, fps=30, batch=20)
    assert processed == [20] * 30
    assert result["messages"] == 600
    assert result["messages_per_second"] == expected_rate
    assert result["late_frames"] == late
    assert result["burst_completion_ns"]["p99"] == (1_000_000 if not late else 233_333_334)

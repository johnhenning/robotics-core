"""Evaluate synchronization policies for delayed position samples on a shared clock."""

from bisect import bisect_right
from functools import partial
from math import sin, sqrt
from random import Random
from typing import Any

from robolab_methods import Method, serve

from .timing import Stamp


def synchronize(mode: str, target_ns: int, samples: list[tuple[Stamp, float]]) -> float | None:
    """Query a sorted, already available sample window at a requested timestamp."""
    if mode not in ("hold", "nearest", "linear"):
        raise ValueError("Unknown synchronization method")
    i = bisect_right(samples, target_ns, key=lambda s: s[0].acquired_ns)
    if not i:
        return None
    left, value = samples[i - 1]
    if left.acquired_ns == target_ns or mode == "hold":
        return value
    if i == len(samples):
        return None if mode == "linear" else value
    right, next_value = samples[i]
    weight = (target_ns - left.acquired_ns) / (right.acquired_ns - left.acquired_ns)
    if mode == "nearest":
        return value if weight <= 0.5 else next_value
    return value + weight * (next_value - value)


def _trial(mode: str, seed: int, config: dict[str, Any]) -> dict[str, Any]:
    if config.keys() - {"lag_ms", "jitter_ms"}:
        raise ValueError("Expected lag_ms and jitter_ms")
    lag = config.get("lag_ms", 45)
    jitter = config.get("jitter_ms", 20)
    if any(type(v) is not int or not 0 <= v <= 100 for v in (lag, jitter)):
        raise ValueError("Expected integer lag_ms and jitter_ms in [0,100]")
    rng = Random(seed)

    def position(t: int) -> float:
        return sin(2.6 * t / 1e9)

    observations = []
    for t in range(0, 10_150_000_000, 50_000_000):
        stamp = Stamp("world", "sim", t, t + rng.randint(0, jitter) * 1_000_000)
        observations.append((stamp, position(t) + rng.gauss(0, 0.003)))
    errors = []
    for frame in range(300):
        target = round(frame * 1e9 / 30)
        now = target + lag * 1_000_000
        available = [s for s in observations if s[0].usable(now, "sim", 200_000_000)]
        estimate = synchronize(mode, target, available)
        if estimate is not None:
            errors.append(estimate - position(target))
    if not errors:
        raise ValueError("No estimates at this lag. Increase lag_ms for bracketed targets.")
    return {
        "metrics": {
            "coverage": len(errors) / 300,
            "rmse_m": sqrt(sum(x * x for x in errors) / len(errors)),
            "missing": 300 - len(errors),
            "lag_ms": lag,
        },
        "jitter_ms": jitter,
    }


def methods() -> list[Method]:
    return [
        Method("hold", "Use the last sample at or before the target", partial(_trial, "hold")),
        Method(
            "nearest", "Closest available neighbor with a past sample", partial(_trial, "nearest")
        ),
        Method("linear", "Interpolate only between available samples", partial(_trial, "linear")),
    ]


def main() -> None:
    serve("robotics-core", methods())

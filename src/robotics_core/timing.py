"""Observation time and freshness within a single clock domain."""

from dataclasses import dataclass


def _validate_domain(frame: str, clock: str) -> None:
    if not frame.strip() or not clock.strip():
        raise ValueError("Missing frame or clock")


@dataclass(frozen=True, slots=True)
class Stamp:
    frame: str
    clock: str
    acquired_ns: int
    available_ns: int

    def __post_init__(self) -> None:
        _validate_domain(self.frame, self.clock)
        if (
            type(self.acquired_ns) is not int
            or type(self.available_ns) is not int
            or not 0 <= self.acquired_ns <= self.available_ns
        ):
            raise ValueError("Invalid acquisition or availability time")

    def usable(self, now_ns: int, clock: str, max_age_ns: int) -> bool:
        return (
            self.clock == clock
            and self.available_ns <= now_ns
            and now_ns - self.acquired_ns <= max_age_ns
        )

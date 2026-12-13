"""Shared observation metadata."""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Stamp:
    frame: str
    clock: str
    acquired_ns: int
    available_ns: int

    def __post_init__(self) -> None:
        if not self.frame.strip() or not self.clock.strip():
            raise ValueError("Missing frame or clock")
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

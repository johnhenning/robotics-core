"""Optional native, in-process transport for one ordered frame and clock domain."""

from dataclasses import dataclass, field
from importlib import import_module
from typing import Literal, Protocol

from .timing import Stamp, _validate_domain


class _Mailbox(Protocol):
    def send(self, sequence: int, acquired_ns: int, available_ns: int, payload: bytes) -> bool: ...
    def receive(self, now_ns: int) -> tuple[int, int, int, bytes] | None: ...
    def stats(self) -> dict[str, int]: ...
    def timing(self) -> dict[str, int]: ...
    def close(self) -> None: ...


@dataclass(frozen=True, slots=True)
class Message:
    sequence: int
    stamp: Stamp
    payload: bytes


def _unsigned(value: int) -> int:
    if type(value) is not int or not 0 <= value < 2**64:
        raise ValueError("Expected unsigned 64-bit integer")
    return value


@dataclass(frozen=True, slots=True, eq=False, kw_only=True)
class Channel:
    """Bounded channel. Latest mode uses one slot. Closing permits draining."""

    frame: str
    clock: str
    capacity: int
    policy: Literal["fifo", "latest"]
    max_age_ns: int
    max_payload_bytes: int
    _inner: _Mailbox = field(init=False, repr=False)

    def __post_init__(self) -> None:
        _validate_domain(self.frame, self.clock)
        native = import_module("robotics_transport")
        object.__setattr__(
            self,
            "_inner",
            native.Mailbox(
                self.policy,
                _unsigned(self.capacity),
                _unsigned(self.max_payload_bytes),
                _unsigned(self.max_age_ns),
            ),
        )

    def send(self, sequence: int, stamp: Stamp, payload: bytes) -> bool:
        """Return False on FIFO saturation. Sequence advances on acceptance only."""
        if stamp.frame != self.frame or stamp.clock != self.clock:
            raise ValueError("Wrong frame or clock")
        if not isinstance(payload, bytes):
            raise TypeError("Payload must be bytes")
        return self._inner.send(
            _unsigned(sequence),
            _unsigned(stamp.acquired_ns),
            _unsigned(stamp.available_ns),
            payload,
        )

    def receive(self, now_ns: int, clock: str) -> Message | None:
        """Consume the first available fresh message. Expire by acquisition age."""
        if clock != self.clock:
            raise ValueError("Wrong clock")
        item = self._inner.receive(_unsigned(now_ns))
        if item is None:
            return None
        sequence, acquired, available, payload = item
        return Message(sequence, Stamp(self.frame, self.clock, acquired, available), payload)

    def stats(self) -> dict[str, int]:
        return self._inner.stats()

    def timing(self) -> dict[str, int]:
        """Atomic delivered count and last/peak age and wait in channel-clock ns."""
        if not hasattr(self._inner, "timing"):
            raise RuntimeError("Rebuild the robotics_transport wheel to enable timing")
        return self._inner.timing()

    def close(self) -> None:
        self._inner.close()

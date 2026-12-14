from importlib.util import find_spec

import pytest

from robotics_core import Stamp
from robotics_core.transport import Channel, Message

pytestmark = pytest.mark.skipif(
    find_spec("robotics_transport") is None, reason="Optional native wheel absent"
)


def fifo() -> Channel:
    return Channel(
        frame="cam", clock="sim", capacity=2, policy="fifo", max_age_ns=5, max_payload_bytes=64
    )


def test_fifo() -> None:
    q = fifo()
    stamp = Stamp("cam", "sim", 0, 3)
    assert q.send(0, stamp, b"a")
    assert q.send(1, stamp, b"b")
    assert not q.send(2, stamp, b"c")
    assert q.receive(2, "sim") is None
    assert q.receive(5, "sim") == Message(0, stamp, b"a")
    assert q.send(2, stamp, b"c")
    q.close()
    q.close()
    assert q.receive(5, "sim") == Message(1, stamp, b"b")
    assert q.receive(6, "sim") is None
    with pytest.raises(RuntimeError):
        q.send(3, stamp, b"d")
    assert q.stats() == dict(
        accepted=3,
        full=1,
        gaps=0,
        peak=2,
        overwritten=0,
        expired=1,
        queued=0,
        delivered=2,
        closed=1,
    )


def test_latest() -> None:
    q = Channel(
        frame="cam", clock="sim", capacity=1, policy="latest", max_age_ns=1, max_payload_bytes=8
    )
    assert q.send(1, Stamp("cam", "sim", 1, 1), b"old")
    stamp = Stamp("cam", "sim", 2, 2)
    assert q.send(4, stamp, b"new")
    assert q.stats()["overwritten"] == 1
    assert q.stats()["gaps"] == 2
    assert q.receive(2, "sim") == Message(4, stamp, b"new")


def test_guardrails() -> None:
    q = fifo()
    stamp = Stamp("cam", "sim", 1, 2)
    assert q.send(0, stamp, b"ok")
    for invalid in [
        Stamp("cam", "wall", 1, 2),
        Stamp("lidar", "sim", 1, 2),
        Stamp("cam", "sim", 0, 1),
    ]:
        with pytest.raises(ValueError):
            q.send(1, invalid, b"")
    for seq in [-1, 0, 2**64]:
        with pytest.raises(ValueError):
            q.send(seq, stamp, b"")
    with pytest.raises(ValueError):
        q.send(1, stamp, b"x" * 65)
    with pytest.raises(ValueError):
        q.receive(3, "wall")
    assert q.receive(2, "sim") == Message(0, stamp, b"ok")
    with pytest.raises(ValueError):
        q.receive(1, "sim")
    with pytest.raises(ValueError):
        Channel(
            frame="cam", clock="sim", capacity=2, policy="latest", max_age_ns=1, max_payload_bytes=1
        )


def test_delivery_timing() -> None:
    q = fifo()
    assert q.timing()["delivered"] == 0
    assert q.send(0, Stamp("cam", "sim", 1, 5), b"slow")
    assert q.send(1, Stamp("cam", "sim", 6, 6), b"fast")
    assert q.receive(4, "sim") is None
    assert q.timing()["delivered"] == 0
    assert q.receive(6, "sim") is not None
    assert q.receive(9, "sim") is not None
    assert q.timing() == dict(
        delivered=2, last_age_ns=3, peak_age_ns=5, last_wait_ns=3, peak_wait_ns=3
    )

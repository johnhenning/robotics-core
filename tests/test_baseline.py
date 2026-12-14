import pytest

from robotics_core import Stamp


def test_freshness() -> None:
    s = Stamp("base", "sim", 10, 12)
    assert s.usable(15, "sim", 5)
    assert not any([s.usable(11, "sim", 5), s.usable(16, "sim", 5), s.usable(12, "wall", 5)])
    with pytest.raises(ValueError):
        Stamp("base", "sim", 13, 12)


def test_public_stamp_identity() -> None:
    from robotics_core.timing import Stamp as TimingStamp

    assert Stamp is TimingStamp


@pytest.mark.parametrize(("frame", "clock"), [(" ", "sim"), ("base", "")])
def test_missing_domain_before_native_import(frame: str, clock: str) -> None:
    from robotics_core.transport import Channel

    with pytest.raises(ValueError, match="Missing frame or clock"):
        Stamp(frame, clock, 0, 0)
    with pytest.raises(ValueError, match="Missing frame or clock"):
        Channel(
            frame=frame,
            clock=clock,
            capacity=1,
            policy="fifo",
            max_age_ns=1,
            max_payload_bytes=1,
        )

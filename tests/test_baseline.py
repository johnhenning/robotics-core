import pytest

from robotics_core import Stamp


def test_freshness() -> None:
    s = Stamp("base", "sim", 10, 12)
    assert s.usable(15, "sim", 5)
    assert not any([s.usable(11, "sim", 5), s.usable(16, "sim", 5), s.usable(12, "wall", 5)])
    with pytest.raises(ValueError):
        Stamp("base", "sim", 13, 12)

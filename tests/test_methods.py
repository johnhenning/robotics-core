import pytest

from robotics_core.methods import methods, synchronize
from robotics_core.timing import Stamp


def test_brackets() -> None:
    window = [(Stamp("world", "sim", 10, 10), 1.0), (Stamp("world", "sim", 30, 35), 3.0)]
    assert synchronize("linear", 5, window) is None
    assert synchronize("hold", 25, window) == 1
    assert synchronize("nearest", 25, window) == 3
    assert synchronize("linear", 25, window) == 2.5
    assert synchronize("linear", 30, window) == 3
    assert synchronize("linear", 31, window) is None


def test_comparison() -> None:
    stats = {m.name: m.run(9, {"lag_ms": 60, "jitter_ms": 0})["metrics"] for m in methods()}
    assert stats["linear"]["coverage"] == 1
    assert stats["linear"]["rmse_m"] < stats["nearest"]["rmse_m"] < stats["hold"]["rmse_m"]
    linear = methods()[2]
    assert linear.run(9, {"lag_ms": 0})["metrics"]["missing"] >= 200
    with pytest.raises(ValueError):
        linear.run(12, {"lag_ms": True})


def test_no_observations() -> None:
    for seed in range(10):
        try:
            methods()[2].run(seed, {"lag_ms": 0, "jitter_ms": 100})
        except ValueError as error:
            assert "No estimates" in str(error)
            return
    pytest.fail("Expected an empty bracketed sample set")

import json
from pathlib import Path
from typing import Any

import pytest
from robolab_methods import Method, execute, registry, serve


def provide() -> Method:
    def run(seed: int, options: dict[str, Any]) -> dict[str, Any]:
        return {"metrics": {"answer": seed + options.pop("offset", 0)}}

    return Method("add", "Add offset to seed", run)


def test_trial(tmp_path: Path) -> None:
    config = tmp_path / "config.json"
    config.write_text('{"offset":2}')
    output = tmp_path / "result.json"
    args = [
        "benchmark",
        "--plugin",
        f"{__name__}:provide",
        "--output",
        str(output),
        "--config",
        str(config),
    ]
    serve("example", [], args)
    report = json.loads(output.read_text())
    assert report["config"] == {"offset": 2}
    assert [r["metrics"]["answer"] for r in report["runs"]] == [43] * 3
    with pytest.raises(SystemExit):
        serve("example", [], args)


def test_invalid() -> None:
    with pytest.raises(ValueError, match="Duplicate"):
        registry([provide(), provide()])
    with pytest.raises(ValueError):
        execute("demo", [Method("bad", "invalid", lambda *_: {"metrics": {"x": float("nan")}})])
    with pytest.raises(SystemExit):
        serve("demo", [provide()], ["compare", "--methods", "one"])

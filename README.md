# robotics-core

Shared timing, coordinate frames and data contracts for robotics.

## Initial scope

Use Stamp to keep acquisition and availability times separate. Times are integer nanoseconds in one clock domain. Reject stale data before fusing streams. Frame transforms are planned.

## Development

```sh
uv sync --locked
uv run --no-sync ruff check .
uv run --no-sync ruff format --check .
uv run --no-sync pyrefly check
uv run --no-sync pytest -q
uv build --wheel
```

Import `robotics_core` from Python 3.12. See [the executable examples](tests/test_baseline.py).
The [integration project](https://github.com/johnhenning/robotics-lab) coordinates
the stack. Keep the package usable without sibling checkouts. Research use only.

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

Import `robotics_core` from Python 3.14. See [the executable examples](tests/test_baseline.py).
The [integration project](https://github.com/johnhenning/robotics-lab) coordinates
the stack. Keep the package usable without sibling checkouts. Research use only.

## Optional in-process Rust transport

The core package still works without Rust. For native channels, use current
stable Rust (minimum 1.90), Cargo and Python 3.14. Build the wheel on each
target platform. A subsequent exact uv sync removes the optional wheel,
so install it after syncing or use a uv --with overlay.

```sh
uv sync --locked
cargo test --locked --manifest-path native/Cargo.toml
uv build --python 3.14 --wheel native --out-dir dist
uv pip install --python .venv/bin/python --no-deps dist/robotics_transport-*.whl
uv run --no-sync pytest -q
```

```python
from robotics_core import Stamp
from robotics_core.transport import Channel

queue = Channel(
    frame="camera",
    clock="simulation",
    policy="latest",
    capacity=1,
    max_age_ns=50_000_000,
    max_payload_bytes=4096,
)
assert queue.send(0, Stamp("camera", "simulation", 0, 100), b"observation")
message = queue.receive(200, "simulation")
assert message and message.payload == b"observation"
queue.close()
```

- Use one logical producer and one clock domain per channel. Sequences
  strictly increase and both timestamps are nondecreasing. Values are
  unsigned 64-bit integers. Start a new channel after a clock reset.
- FIFO rejects a full send with False and counts the attempt in full.
  Retrying that sequence is allowed. The consumer must drain stale items
  to recover capacity. Latest requires one slot and replaces a pending
  sample immediately, even if the new availability is in the future.
- Receive times must not decrease. Receive removes expired samples, then
  consumes the next available one, returning None when none is ready.
  The acquisition age limit is inclusive. Closing rejects new sends
  while allowing remaining observations to drain.
- stats() includes accepted, full, overwritten, expired, delivered, queued,
  peak, closed and gaps. Gaps count sequence IDs skipped between accepted
  sends. Intentional overwrites are counted separately. Check counters
  and sequence continuity before fusing loss-sensitive inputs.
- Rust callers can use the crate under native with default features and
  share a Channel via Arc. The caller owns the fixed frame and clock
  metadata in Rust. The Python adapter validates both. Queue slots and
  payload size are bounded. A mutex serializes access and the bridge
  copies accepted bytes on send and receive. Allocation, the GIL and lock
  contention preclude hard real-time guarantees. No cross-process IPC,
  persistence or automatic retry is provided.

### Delivery timing

Call `queue.timing()` for an atomic snapshot of successful receives.
`delivered` counts samples. `last_age_ns` and `peak_age_ns` measure receive
time minus acquisition time. `last_wait_ns` and `peak_wait_ns` measure
receive time minus declared availability. The peaks are independent over
the channel lifetime. All fields are zero before the first delivery.
Expired, overwritten and pending samples do not contribute.

These intervals use caller-supplied clock values. A simulation can report
zero age even if wall-clock processing takes time. Measure wall time
separately for scheduling or throughput studies. Rebuild the optional
native wheel to use this method. Existing `stats()` fields are unchanged.

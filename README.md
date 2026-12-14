# robotics-core

Shared timing, coordinate frames and data contracts for robotics.

## Initial scope

Use Stamp to keep acquisition and availability times separate. Times are integer nanoseconds in one clock domain. Reject stale data before fusing streams. Frame transforms are planned.

## Source layout

- [Timing](src/robotics_core/timing.py) defines `Stamp` and its freshness check.
  Existing callers can import `Stamp` directly from `robotics_core`.
- [Transport](src/robotics_core/transport.py) validates the frame, clock and payload
  and loads the Rust extension only when constructing a channel.
- The [Rust crate root](native/src/lib.rs) exports the [message and telemetry types](native/src/types.rs)
  and the [bounded channel](native/src/channel.rs). The optional [Python bindings](native/src/bindings.rs)
  expose the same queue as `robotics_transport.Mailbox`.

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
wheels=$(mktemp -d)
uv build --python 3.14 --wheel native --out-dir "$wheels"
uv pip install --python .venv/bin/python --no-deps --reinstall "$wheels"/robotics_transport-*.whl
uv run --no-sync examples/guide/channel.py
uv run --no-sync pytest -q
```

The fresh output directory keeps wheels from other Python versions out of
the install. Rebuild and reinstall a manually installed wheel after edits.
For local path dependencies, uv checks the package metadata, Cargo manifest,
lockfile and Rust sources. To verify automatic rebuilds, run the following
check. It edits a disposable copy under `reports/` and checks the compiled
extension from a separate Python process after each build.

```sh
uv run --no-sync python scripts/check_transport_cache.py
```

[View the example](examples/guide/channel.py)

```sh
uv run --locked --with ./native examples/guide/channel.py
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

## Shared method runner

The independent [robolab-methods](methods/) package contains the registry, JSON trial format and console parser. It has no runtime dependencies. Pin a reviewed commit of this subproject when distributing a standalone research package. Method providers implement a seeded workload and return finite numeric metrics, plus optional JSON details. See [the small provider test](methods/tests/test_runner.py). Only load trusted Python providers. All repeats receive the same seed and a fresh copy of the options. Elapsed time includes scenario generation and evaluation.

## Sensor synchronization experiment

```sh
uv run robotics-core methods
uv run robotics-core compare --methods hold nearest linear --seed 41
```

Resample a simulated 20 Hz noisy position sensor at 30 Hz with a 45 ms output lag. Only samples available in the 200 ms freshness window enter the estimator. Compare coverage alongside RMSE. Linear interpolation omits targets without a bracket or exact sample. Pass a JSON file via `--config` to set integer `lag_ms` and `jitter_ms` between 0 and 100.

"""Portable method contract shared by standalone packages and Studio."""

import argparse
import hashlib
import json
import math
import re
import time
import uuid
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from importlib import import_module
from pathlib import Path
from typing import Any

type Options = dict[str, Any]
type Runner = Callable[[int, Options], Options]


@dataclass(frozen=True)
class Method:
    """One named method. Construct fresh per-run state inside run."""

    name: str
    description: str
    run: Runner
    revision: str = "1"

    def __post_init__(self) -> None:
        if not re.fullmatch(r"[a-z][a-z0-9_-]*", self.name):
            raise ValueError("Invalid method name")
        if not self.description.strip() or not self.revision.strip() or not callable(self.run):
            raise ValueError("Method requires description, runner and revision")

    def describe(self) -> Options:
        return dict(name=self.name, description=self.description, revision=self.revision)


def registry(methods: Iterable[Method], plugins: Sequence[str] = ()) -> dict[str, Method]:
    """Load only explicitly selected, trusted Python providers."""
    items = list(methods)
    for source in plugins:
        module, _, symbol = source.partition(":")
        if not symbol.isidentifier() or not all(p.isidentifier() for p in module.split(".")):
            raise ValueError("Expected module:provider")
        items.append(getattr(import_module(module), symbol)())
    result = {}
    for item in items:
        if not isinstance(item, Method):
            raise TypeError("Providers must return a Method")
        if item.name in result:
            raise ValueError(f"Duplicate method: {item.name}")
        result[item.name] = item
    if not result:
        raise ValueError("Empty method registry")
    return result


def execute(
    package: str,
    methods: Iterable[Method],
    *,
    seed: int = 41,
    config: Options | None = None,
    repeats: int = 1,
    experiment_id: str | None = None,
) -> Options:
    """Run a paired trial. Timing covers the whole method including fixture creation."""
    if type(seed) is not int or not 0 <= seed < 2**32:
        raise ValueError("Expected an unsigned 32-bit seed")
    if type(repeats) is not int or not 1 <= repeats <= 100:
        raise ValueError("Expected 1 to 100 repeats")
    if config is not None and not isinstance(config, dict):
        raise ValueError("Config must be a JSON object")
    raw = json.dumps(config or {}, sort_keys=True, allow_nan=False)
    settings = json.loads(raw)
    rows = []
    for method in registry(methods).values():
        for trial in range(repeats):
            options = json.loads(raw)
            start = time.perf_counter_ns()
            result = method.run(seed, options)
            elapsed = time.perf_counter_ns() - start
            metrics = result.get("metrics") if isinstance(result, dict) else None
            if (
                not isinstance(metrics, dict)
                or not metrics
                or any(
                    not isinstance(key, str)
                    or not key
                    or type(value) not in (float, int)
                    or not math.isfinite(value)
                    for key, value in metrics.items()
                )
            ):
                raise ValueError(f"{method.name} must return finite numeric metrics")
            rows.append(
                dict(
                    method=method.name,
                    revision=method.revision,
                    trial=trial,
                    elapsed_ns=elapsed,
                    metrics=metrics,
                    details={k: v for k, v in result.items() if k != "metrics"},
                )
            )
    report = dict(
        schema="robolab.trial.v1",
        experiment_id=experiment_id or uuid.uuid4().hex,
        package=package,
        seed=seed,
        config=settings,
        config_sha256=hashlib.sha256(raw.encode()).hexdigest(),
        runs=rows,
    )
    return json.loads(json.dumps(report, allow_nan=False))


def publish(result: Options, output: Path | None) -> None:
    """Write a fresh, portable JSON artifact or print the result."""
    text = json.dumps(result, indent=2, allow_nan=False)
    if output is None:
        print(text)
    else:
        output.parent.mkdir(parents=True, exist_ok=True)
        with output.open("x", encoding="utf8") as stream:
            stream.write(text + "\n")
        print(json.dumps(dict(output=str(output), experiment_id=result.get("experiment_id"))))


def serve(package: str, methods: Iterable[Method], argv: Sequence[str] | None = None) -> None:
    """Console entry point for a single package."""
    parser = argparse.ArgumentParser(prog=package, description="Local, offline RoboLab experiments")
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("methods", "run", "benchmark", "compare"):
        sub = commands.add_parser(name)
        sub.add_argument(
            "--plugin",
            action="append",
            default=[],
            metavar="MODULE:PROVIDER",
            help="Import trusted local Python code",
        )
        sub.add_argument("--output", type=Path, help="New JSON file (default stdout)")
        if name == "methods":
            continue
        sub.add_argument("--seed", type=int, default=41)
        sub.add_argument("--config", type=Path, help="Method options in a JSON file")
        if name == "run":
            sub.add_argument("--method", required=True)
        else:
            sub.add_argument("--methods", nargs="+", required=name == "compare")
            sub.add_argument("--repeats", type=int, default=3 if name == "benchmark" else 1)
    args = parser.parse_args(argv)
    try:
        catalog = registry(methods, args.plugin)
        if args.command == "methods":
            report = dict(package=package, methods=[m.describe() for m in catalog.values()])
        else:
            keys = [args.method] if args.command == "run" else args.methods or list(catalog)
            if args.command == "compare" and len(keys) < 2:
                raise ValueError("Compare requires at least two methods")
            if set(keys) - catalog.keys():
                raise ValueError(f"Unknown method. Available: {', '.join(catalog)}")
            config = json.loads(args.config.read_text()) if args.config else {}
            if not isinstance(config, dict):
                raise ValueError("Expected a JSON object")
            report = execute(
                package,
                [catalog[key] for key in keys],
                seed=args.seed,
                config=config,
                repeats=getattr(args, "repeats", 1),
            )
        publish(report, args.output)
    except (ValueError, TypeError, OSError, ImportError, AttributeError, OverflowError) as error:
        parser.error(str(error))

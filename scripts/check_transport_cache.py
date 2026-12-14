"""Exercise uv's local path dependency cache using a disposable copy of the Rust package."""

import os
import shutil
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]


def probe(project: Path) -> str:
    # Use a separate interpreter each time so the extension cannot be cached in sys.modules.
    env = os.environ.copy()
    env.pop("VIRTUAL_ENV", None)
    env["UV_PROJECT_ENVIRONMENT"] = str(project / ".venv")
    return subprocess.check_output(
        ["uv", "run", "--python", sys.executable, "python", "-I", __file__, "--probe"],
        cwd=project,
        env=env,
        text=True,
    ).strip()


def check() -> None:
    reports = ROOT / "reports"
    reports.mkdir(exist_ok=True)
    with TemporaryDirectory(dir=reports) as directory:
        project = Path(directory)
        native = project / "native"
        shutil.copytree(ROOT / "native", native, ignore=shutil.ignore_patterns("target", ".venv"))
        (project / "pyproject.toml").write_text(
            """[project]
name = "transport-cache-check"
version = "0.0.0"
requires-python = ">=3.14,<3.15"
dependencies = ["robotics-transport"]

[tool.uv.sources]
robotics-transport = { path = "native" }
"""
        )
        if probe(project) != "original":
            raise RuntimeError("Unexpected initial transport build")

        # Change only the copied Rust implementation. Keep the manifest and version fixed.
        source = native / "src" / "bindings.rs"
        text = source.read_text()
        anchor = "module.add_class::<Mailbox>()"
        if text.count(anchor) != 1:
            raise RuntimeError("Update the build probe for the current Rust module initializer")
        source.write_text(
            text.replace(anchor, 'module.add("build_probe", "rebuilt")?;\n    ' + anchor)
        )
        if probe(project) != "rebuilt":
            raise RuntimeError("uv reused a stale wheel after a Rust source edit")
        print("Verified transport rebuild after a Rust-only edit")


if __name__ == "__main__":
    if sys.argv[1:] == ["--probe"]:
        import robotics_transport

        print(getattr(robotics_transport, "build_probe", "original"))
    else:
        check()

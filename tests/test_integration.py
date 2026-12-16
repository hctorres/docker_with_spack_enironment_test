"""End to end, with the real container engine and the built Phase 1 images.

Not run by default: `uv run pytest -m integration` runs them, once the images
are built. They run ./stack in a subprocess, so the in-process fakes do not apply.
"""

import shutil
import subprocess
import sys

import pytest

from tests.support import PHASE1, REPO

pytestmark = pytest.mark.integration


def engine() -> str:
    for name in ("podman", "docker"):
        if shutil.which(name):
            return name
    pytest.skip("no container engine found")


def require_images(*layers: str) -> None:
    for layer in layers:
        image = f"localhost/spack-stacks/{PHASE1}:{layer}"
        if subprocess.run([engine(), "image", "inspect", image], capture_output=True).returncode != 0:
            pytest.skip(f"{image} is not built (./stack build {PHASE1})")


def run_stack(*args: str, timeout: int = 600) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(REPO / "stack"), *args], cwd=REPO, capture_output=True, text=True, timeout=timeout
    )


def test_dry_run_with_the_real_engine():
    engine()
    result = run_stack("build", PHASE1, "--dry-run")
    assert result.returncode == 0, result.stderr
    builds = [line for line in result.stdout.splitlines() if line.startswith("+ ") and " build " in line]
    assert len(builds) == 4


def test_stack_test_passes():
    require_images("dev", "app")
    result = run_stack("test", PHASE1)
    assert result.returncode == 0, result.stdout[-4000:] + result.stderr[-2000:]
    assert "all checks passed" in result.stdout
